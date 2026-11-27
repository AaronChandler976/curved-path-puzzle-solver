#!/usr/bin/env python
"""Final audit (2026-11-27), EXPLORATORY: test-retest of CMG-RRT outcomes (is a "confident timeout" label noise?).

The test failure analysis found that GNN-Surv loses to fewest contacts mainly in states where it first queried a part
with predicted p >= 0.9 that then ran unsolved for the full budget. A sampling planner's outcome is random, so such a
label may be bad luck rather than a wrong prediction. This script re-runs logged oracle-v2 queries whose straight
pull is blocked (so CMG-RRT decides them) with K NEW planner seeds and the same oracle, under the idle guard.

Groups (straight pull blocked, chosen from the frozen GNN-Surv seed-101 predictions; NO training, no selection):
  hi_p_unsolved   logged CMG-RRT unsolved, predicted p >= 0.9      (all of them, up to --max-per-group)
  lo_p_unsolved   logged CMG-RRT unsolved, predicted p < 0.5       (seeded random sample)
  solved          logged CMG-RRT success                           (seeded random sample)
--prepare writes jobs.json + selection.json; --run executes them (resumable); --report summarises.
With --split test this reruns the planner on test queries; it is a post-hoc diagnostic only (nothing is trained or
selected on it, the registered result is unchanged).
"""
import argparse
import hashlib
import json
import os
import sys
from collections import defaultdict

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RAW = os.path.join(ROOT, "data/raw/multi_assembly/multi_assembly")


def new_seed(aid, skey, part, k):
    return int(hashlib.sha1(f"audit-retest|{aid}|{skey}|{part}|{k}".encode()).hexdigest()[:8], 16)


def prepare(a):
    import torch
    from eval_v2 import model_scores
    P = os.path.join(ROOT, "data/processed/run05")
    gpath = os.path.join(P, "graphs_test.pt" if a.split == "test" else "graphs_train_val.pt")
    G = [g for g in torch.load(gpath, weights_only=False) if g["split"] == a.split]
    ck = json.load(open(os.path.join(ROOT, "configs/final_methods.json")))["gnn_survival"]
    ck = [c for c in ck if "seed101" in c]
    sc = model_scores("gnn_survival", ck, G, None, "cpu")[0]
    aids = {g["aid"] for g in G}
    lab = {}
    for line in open(os.path.join(ROOT, "data/labels/pilot_v2/labels.jsonl")):
        d = json.loads(line)
        if d["assembly_id"] in aids:
            lab[(d["assembly_id"], d["state_key"], d["part_id"])] = d
    groups = defaultdict(list)
    for gi, g in enumerate(G):
        _, p, c = sc[gi]
        for i, part in enumerate(g["present"]):
            d = lab[(g["aid"], g["skey"], part)]
            if d["precheck_free"]:
                continue
            rec = {"assembly_id": g["aid"], "state_key": g["skey"], "part_id": part, "removed": d["removed"],
                   "p": float(p[i]), "c": float(c[i]), "logged_cmgrrt": d["cmgrrt_outcome"],
                   "logged_cmgrrt_time_s": d["cmgrrt_time_s"], "n_parts": g["n_parts"], "source": g["source"],
                   "allowance": d.get("allowance")}
            if d["cmgrrt_outcome"] == "success":
                groups["solved"].append(rec)
            elif p[i] >= 0.9:
                groups["hi_p_unsolved"].append(rec)
            elif p[i] < 0.5:
                groups["lo_p_unsolved"].append(rec)
    rng = np.random.default_rng(0)
    sel = {}
    for k, v in groups.items():
        n = min(len(v), a.max_per_group if k == "hi_p_unsolved" else a.sample)
        idx = sorted(rng.choice(len(v), n, replace=False)) if n < len(v) else range(len(v))
        sel[k] = {"available": len(v), "chosen": [v[i] for i in idx]}
    jobs = []
    for k, v in sel.items():
        for r in v["chosen"]:
            for s in range(a.k):
                seed = new_seed(r["assembly_id"], r["state_key"], r["part_id"], s)
                jobs.append({"key": f"{r['assembly_id']}|{r['state_key']}|{r['part_id']}|{s}", "group": k,
                             "asm_dir": os.path.join(RAW, r["assembly_id"]), "assembly_id": r["assembly_id"],
                             "state_key": r["state_key"], "removed": r["removed"], "part_id": r["part_id"],
                             "seed": seed, "T": 30.0, "allowance": r["allowance"],
                             "workdir": os.path.join(a.outdir, "work")})
    os.makedirs(a.outdir, exist_ok=True)
    json.dump(sel, open(os.path.join(a.outdir, "selection.json"), "w"), indent=1)
    json.dump(jobs, open(os.path.join(a.outdir, "jobs.json"), "w"))
    print({k: (v["available"], len(v["chosen"])) for k, v in sel.items()}, "jobs:", len(jobs))


def run(a):
    from disasm.util.guarded_pool import run_guarded
    from disasm.util.runlog import log_load
    log_load(a.outdir, "start")
    jobs = json.load(open(os.path.join(a.outdir, "jobs.json")))
    # hardest first is not needed; interleave groups so a partial run is still balanced
    jobs.sort(key=lambda j: (int(j["key"].rsplit("|", 1)[1]), j["group"], j["key"]))
    run_guarded("disasm.oracle.retest:retest_job", jobs, a.outdir, workers=10, idle_wait=a.idle_wait, max_reruns=2,
                slot_tag="audit_retest")
    log_load(a.outdir, "end")


def report(a):
    from disasm.util.guarded_pool import first_clean
    sel = json.load(open(os.path.join(a.outdir, "selection.json")))
    att = defaultdict(list)
    for line in open(os.path.join(a.outdir, "results.jsonl")):
        r = json.loads(line)
        att[r["key"]].append(r)
    fc = first_clean(att)
    out = {}
    for g, v in sel.items():
        per_q, times, errs, conf = [], [], 0, 0
        for r in v["chosen"]:
            ks = [k for k in fc if k.startswith(f"{r['assembly_id']}|{r['state_key']}|{r['part_id']}|")]
            res = [fc[k] for k in ks]
            errs += sum(1 for x in res if x.get("error"))
            conf += sum(1 for x in res if x.get("still_confounded"))
            ok = [x for x in res if not x.get("error")]
            if not ok:
                continue
            per_q.append(np.mean([x["cmgrrt_outcome"] == "success" for x in ok]))
            times += [x["cmgrrt_time_s"] for x in ok if x["cmgrrt_outcome"] == "success"]
        pq = np.array(per_q)
        rng = np.random.default_rng(0)
        boot = [rng.choice(pq, len(pq)).mean() for _ in range(2000)] if len(pq) else [np.nan]
        out[g] = {"n_queries": int(len(pq)), "rerun_success_rate": float(pq.mean()) if len(pq) else None,
                  "ci95": [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))],
                  "frac_queries_any_success": float((pq > 0).mean()) if len(pq) else None,
                  "frac_queries_all_success": float((pq == 1).mean()) if len(pq) else None,
                  "median_success_time_s": float(np.median(times)) if times else None,
                  "errors": errs, "still_confounded": conf, "available": v["available"]}
    json.dump(out, open(os.path.join(a.outdir, "summary.json"), "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["prepare", "run", "report"])
    ap.add_argument("--split", default="val", choices=["val", "test"])
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--k", type=int, default=3, help="new seeds per query")
    ap.add_argument("--sample", type=int, default=120, help="queries sampled per control group")
    ap.add_argument("--max-per-group", type=int, default=250, help="cap for hi_p_unsolved")
    ap.add_argument("--idle-wait", type=float, default=300.0)
    a = ap.parse_args()
    {"prepare": prepare, "run": run, "report": report}[a.mode](a)
