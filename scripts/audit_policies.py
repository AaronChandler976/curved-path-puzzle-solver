#!/usr/bin/env python
"""Final audit (2026-11-27), EXPLORATORY: query-dispatch policies replayed from the logged pilot_v2 labels.

Question (reports/final_audit/): is there a strong non-learned baseline the registered comparison left out?
Oracle v2 runs a cheap straight-pull pre-check and then CMG-RRT on the SAME part before moving to the next part. A
"pull-first" dispatcher instead runs the pre-check on every part (in the ordering's order, stopping at the first free
pull) and only then CMG-RRT queries, again in the ordering's order. Nothing is re-planned: every cost comes from the
logged label of that (assembly, state, part) query (precheck_time_s, precheck_free, cmgrrt_outcome, cmgrrt_time_s).

Policies (cost per state, main-configuration scored states only, i.e. states with >= 1 success):
  perquery      the registered replay (pre-check -> CMG-RRT per part). Must reproduce results.json (sanity check).
  perquery_b3   the registered exploratory two-pass policy, T' = 3 s (scripts/explore_orderings.py trunc_cost).
  pullfirst     pass A: pre-checks in order until a free pull; else pass B: CMG-RRT in order until a success.
  pullfirst_b3  pullfirst, with pass B itself two-pass (CMG-RRT at T' = 3 s first, then at the full budget).
Random = exact expectation over uniformly random orders (each pass independently, same closed form as replay3).
Hindsight optimum = cheapest possible cost under the policy (lower bound).

NO TRAINING, NO SELECTION. With --split test this reads saved test labels and frozen checkpoints only; every test
number it produces is post-hoc exploratory (the registered §7 result in reports/final_eval/ is unchanged).
"""
import argparse
import json
import os
import sys
from collections import defaultdict

import numpy as np
import torch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def cost_seq(order, t, s):
    tot = 0.0
    for i in order:
        tot += float(t[i])
        if s[i]:
            return tot, True
    return tot, False


def rand_exp(t, s):
    k = int(s.sum())
    return float(sum(t[i] / (k + 1) for i in range(len(t)) if not s[i]) + sum(t[i] / k for i in range(len(t)) if s[i]))


def trunc_seq(order, t, s, Tp):
    """two-pass on one stage: pass 1 at budget Tp, then everything again at full budget."""
    tot = 0.0
    for i in order:
        if s[i] and t[i] <= Tp:
            return tot + t[i]
        tot += min(t[i], Tp)
    c, _ = cost_seq(order, t, s)
    return tot + c


def policies(order, q):
    """q: dict of per-part arrays (main t/s, pre-check tp/fr, CMG-RRT tc/sc for blocked parts)."""
    t, s, tp, fr, tc, sc = q["t"], q["s"], q["tp"], q["fr"], q["tc"], q["sc"]
    out = {"perquery": cost_seq(order, t, s)[0], "perquery_b3": trunc_seq(order, t, s, 3.0)}
    if fr.any():
        a, _ = cost_seq(order, tp, fr)
        out["pullfirst"] = out["pullfirst_b3"] = a
    else:
        out["pullfirst"] = float(tp.sum()) + cost_seq(order, tc, sc)[0]
        out["pullfirst_b3"] = float(tp.sum()) + trunc_seq(order, tc, sc, 3.0)
    return out


def random_policies(q, rng, n_mc=2000):
    t, s, tp, fr, tc, sc = q["t"], q["s"], q["tp"], q["fr"], q["tc"], q["sc"]
    out = {"perquery": rand_exp(t, s)}
    # truncated two-pass has no simple closed form: Monte Carlo over random orders (seeded)
    n = len(t)
    perms = [rng.permutation(n) for _ in range(n_mc)] if n > 1 else [np.arange(n)]
    out["perquery_b3"] = float(np.mean([trunc_seq(p, t, s, 3.0) for p in perms]))
    if fr.any():
        out["pullfirst"] = out["pullfirst_b3"] = rand_exp(tp, fr)
    else:
        out["pullfirst"] = float(tp.sum()) + rand_exp(tc, sc)
        out["pullfirst_b3"] = float(tp.sum()) + float(np.mean([trunc_seq(p, tc, sc, 3.0) for p in perms]))
    return out


def optimal_policies(q):
    t, s, tp, fr, tc, sc = q["t"], q["s"], q["tp"], q["fr"], q["tc"], q["sc"]
    opt = float(t[s].min())
    out = {"perquery": opt, "perquery_b3": opt}
    out["pullfirst"] = out["pullfirst_b3"] = float(tp[fr].min()) if fr.any() else float(tp.sum()) + float(tc[sc].min())
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", required=True, choices=["val", "test"])
    ap.add_argument("--methods", default=os.path.join(ROOT, "configs/final_methods.json"))
    ap.add_argument("--redmax", default=os.path.join(ROOT, "experiments/2026-11-24_run05_redmax/asap_graphs.jsonl"))
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--boot", type=int, default=10000)
    ap.add_argument("--procs", type=int, default=10)
    ap.add_argument("--check", default="", help="results.json of the registered replay to reproduce (perquery)")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    from disasm.util.runlog import log_load
    log_load(a.outdir, "start")
    P = os.path.join(ROOT, "data/processed/run05")
    gpath = os.path.join(P, "graphs_test.pt" if a.split == "test" else "graphs_train_val.pt")
    cpath = os.path.join(P, "clouds_test.pt" if a.split == "test" else "clouds_train_val.pt")
    G = [g for g in torch.load(gpath, weights_only=False) if g["split"] == a.split]
    aids = {g["aid"] for g in G}
    lab = {}
    with open(os.path.join(ROOT, "data/labels/pilot_v2/labels.jsonl")) as f:
        for line in f:
            d = json.loads(line)
            if d["assembly_id"] in aids:
                lab[(d["assembly_id"], d["state_key"], d["part_id"])] = d
    methods = json.load(open(a.methods))
    clouds = torch.load(cpath, weights_only=False) if "pn_gnn_survival" in methods else None
    from eval_v2 import model_scores, asap_model_scores
    from train_asap_v2 import load_inputs
    C = load_inputs(aids, a.redmax, os.path.join(P, f"asap_inputs_{a.split}.pt"), a.procs)
    S = {}
    from disasm.search.asap_baseline import load_asap_model
    zs, _ = load_asap_model()
    S["asap_zs"] = asap_model_scores([zs], G, C, "cpu")
    for var, cks in methods.items():
        if var == "asap_retrained":
            from disasm.models.asap_train import new_asap_model
            ms = []
            for ck in cks:
                m = new_asap_model(0)
                m.load_state_dict(torch.load(os.path.join(ROOT, ck), weights_only=False, map_location="cpu")["model_state_dict"])
                ms.append(m)
            S[var] = asap_model_scores(ms, G, C, "cpu")
        else:
            S[var] = model_scores(var, cks, G, clouds, "cpu")
    from disasm.eval.replay3 import heuristic_orders, score_order
    rng = np.random.default_rng(0)
    rows, mismatch = [], 0
    for gi, g in enumerate(G):
        s = g["succ"].numpy().astype(bool)
        if not s.any():
            continue
        t = g["time_s"].numpy().astype(float)
        L = [lab[(g["aid"], g["skey"], p)] for p in g["present"]]
        tp = np.array([d["precheck_time_s"] for d in L], float)
        fr = np.array([bool(d["precheck_free"]) for d in L])
        tc = np.array([d["cmgrrt_time_s"] if d["cmgrrt_time_s"] is not None else 0.0 for d in L], float)
        sc = np.array([d["cmgrrt_outcome"] == "success" for d in L]) & ~fr
        # consistency with the graph's main-config labels
        t_chk = np.where(fr, tp, tp + tc)
        if not (np.allclose(t_chk, t, atol=1e-6) and np.array_equal(fr | sc, s)):
            mismatch += 1
        q = {"t": t, "s": s, "tp": tp, "fr": fr, "tc": tc, "sc": sc}
        r = {"assembly_id": g["aid"], "state_key": g["skey"], "n": len(t), "n_parts": g["n_parts"], "source": g["source"],
             "hard": not bool(fr.any())}
        for k, v in random_policies(q, rng).items():
            r[f"random/{k}"] = v
        for k, v in optimal_policies(q).items():
            r[f"optimal/{k}"] = v
        for hk, o in heuristic_orders(g).items():
            for k, v in policies(o, q).items():
                r[f"{hk}/{k}"] = v
        for m in S:
            per = [policies(score_order(S[m][sd][gi][0]), q) for sd in range(len(S[m]))]
            for k in per[0]:
                r[f"{m}/{k}"] = float(np.mean([p[k] for p in per]))
        rows.append(r)
    with open(os.path.join(a.outdir, "per_state.jsonl"), "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    from disasm.eval.stats import paired, boot_stat_by_asm
    meths = ["random", "outside_in", "fewest_contacts", "asap_zs"] + list(methods) + ["optimal"]
    pols = ["perquery", "perquery_b3", "pullfirst", "pullfirst_b3"]

    def per_asm(sub, key):
        by = defaultdict(float)
        for r in sub:
            by[r["assembly_id"]] += r[key]
        return by

    res = {"split": a.split, "n_scored_states": len(rows), "label_mismatch_states": mismatch,
           "n_hard_states": sum(r["hard"] for r in rows), "totals": {}, "paired": {}}
    for subname, sub in (("all", rows), ("hard", [r for r in rows if r["hard"]])):
        ids = sorted({r["assembly_id"] for r in sub})
        res["totals"][subname] = {}
        for m in meths:
            for p in pols:
                by = defaultdict(list)
                for r in sub:
                    by[r["assembly_id"]].append(r[f"{m}/{p}"])
                res["totals"][subname][f"{m}/{p}"] = boot_stat_by_asm([np.array(by[x]) for x in ids], np.sum, a.boot)
        pr = {}
        for p in pols:
            for b in ("fewest_contacts", "random", "asap_zs", "asap_retrained", "gnn_bce"):
                ax, ay = per_asm(sub, f"gnn_survival/{p}"), per_asm(sub, f"{b}/{p}")
                pr[f"gnn_survival_vs_{b}/{p}"] = paired([ax[i] for i in ids], [ay[i] for i in ids], a.boot)
        for m in ("fewest_contacts", "gnn_survival"):
            for p in ("pullfirst", "pullfirst_b3", "perquery_b3"):
                ax, ay = per_asm(sub, f"{m}/{p}"), per_asm(sub, f"{m}/perquery")
                pr[f"{m}/{p}_vs_perquery"] = paired([ax[i] for i in ids], [ay[i] for i in ids], a.boot)
        res["paired"][subname] = pr
        res[f"n_assemblies_{subname}"] = len(ids)
    if a.check:
        ref = json.load(open(a.check))["configs"]["main"]["all"]
        res["reproduces_registered"] = {m: [res["totals"]["all"][f"{m}/perquery"][0], ref[m]["total"][0]]
                                        for m in meths if m in ref}
    json.dump(res, open(os.path.join(a.outdir, "results.json"), "w"), indent=1)
    log_load(a.outdir, "end")
    print(json.dumps({k: res[k] for k in ("split", "n_scored_states", "n_hard_states", "label_mismatch_states")}))
    for m in meths:
        print(m, " ".join(f"{p}={res['totals']['all'][f'{m}/{p}'][0]:.0f}" for p in pols),
              "| hard:", " ".join(f"{p}={res['totals']['hard'][f'{m}/{p}'][0]:.0f}" for p in pols))
    if a.check:
        print("reproduce:", res["reproduces_registered"])


if __name__ == "__main__":
    main()
