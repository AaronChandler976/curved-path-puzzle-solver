#!/usr/bin/env python
"""EXPLORATORY (2026-12-07), train+val only: can cheap directional-blocking features give the ranker the signal
that the positive control shows is missing? The test split is never loaded (graphs_train_val.pt is asserted).

Stages (run in order; each is resumable and writes into --outdir):
  features  ray-cast DBG features (src/disasm/data/blocking.py) for every train+val assembly. Per-assembly build
            time and per-state ray time are logged next to the same assembly's logged pre-check time, so "cheaper
            than the pull check" is measured, not assumed. -> dbg_features.pt, timing.jsonl
  analyze   no training: (a) how well each feature separates free from blocked pulls (ROC AUC; precision/recall of
            "some direction fully free"); (b) non-learned orderings replayed on the logged labels under the
            registered per-query dispatch and under pull-first (scripts/audit_policies.py cost model): random,
            fewest contacts, DBG-global (fewest blocked rays first), DBG-local, the label-leak order (pre_free
            first, a positive control), hindsight optimum. -> analyze.json
  cv        the 5-fold group CV of scripts/audit_cv_extra.py (same folds, inner-fold early stopping, val-chosen
            configs, seeds 100-102), held-out folds replayed with the per-query cost (= the registered metric):
              gbdt_pc            baseline trees (re-run here so every variant shares seeds and folds)
              gbdt_pc_dbg        + 17 DBG node features
              gbdt_pc_dbglocal   + only the local (contact-level) half: what contact-normal cones alone give
              gnn_survival       baseline GNN-Surv (re-run, same seeds)
              gnn_survival_dbg   + 17 DBG node features
              gnn_survival_dbge  + DBG node features + 12 DBG edge features + blocking edges between parts that
                                 block each other without touching
            -> results.json, summary.json (pooled ratio vs fewest contacts, mean +- sd over seeds)
Decision rule (fixed before the cv stage ran; see reports/explore_dbg/REPORT.md): DBG features "recover most of the
positive-control gap" if gnn_survival_dbg's pooled ratio is <= 0.50 (midpoint of 0.874 and 0.130); they "help" if
the variant beats its own baseline in all 3 seeds.
"""
import argparse
import json
import multiprocessing as mp
import os
import sys
from collections import defaultdict

import numpy as np
import torch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RAW = os.path.join(ROOT, "data/raw/multi_assembly/multi_assembly")
P = os.path.join(ROOT, "data/processed/run05")


def load_graphs():
    G = torch.load(os.path.join(P, "graphs_train_val.pt"), weights_only=False)
    assert all(g["split"] in ("train", "val") for g in G), "test graphs must never be loaded here"
    return G


# ----------------------------------------------------------------------------------------------- features
def _feat_job(args):
    aid, states = args                      # states: list of (skey, present, src, dst)
    from disasm.oracle.cmgrrt import load_assembly, contact_graph
    from disasm.data.blocking import AssemblyDBG
    try:
        asm = load_assembly(os.path.join(RAW, aid))
        pairs = contact_graph(asm)["pairs"]          # cached per assembly (contacts_v2)
        dbg = AssemblyDBG(asm)
        out = {}
        for skey, present, src, dst in states:
            xd = dbg.node_features(present, pairs)
            ead = dbg.edge_features(present, src, dst)
            bp = dbg.blocking_pairs(present)
            bpf = dbg.edge_features(present, [i for i, _ in bp], [j for _, j in bp])
            out[skey] = {"xd": xd, "ead": ead, "bpairs": bp, "bpair_feats": bpf}
        return aid, out, {"assembly_id": aid, "n_parts": len(asm.part_ids), "engine": dbg.engine,
                          "build_s": dbg.build_s, "state_ray_s": dbg.state_s, "n_states": len(states)}, None
    except Exception as e:  # noqa: BLE001
        import traceback
        return aid, None, None, traceback.format_exc()


def stage_features(a):
    G = load_graphs()
    by = defaultdict(list)
    pre_t = defaultdict(float)
    for g in G:
        ei = g["ei"].numpy()
        by[g["aid"]].append((g["skey"], list(g["present"]), ei[0], ei[1]))
        fr = g["pre_free"].numpy().astype(bool)
        t, tc = g["time_s"].numpy().astype(float), g["time_cm"].numpy().astype(float)
        pre_t[g["aid"]] += float(np.where(fr, t, t - tc).sum())     # logged pre-check seconds, all states
    fpath, tpath = os.path.join(a.outdir, "dbg_features.pt"), os.path.join(a.outdir, "timing.jsonl")
    feats = torch.load(fpath, weights_only=False) if os.path.exists(fpath) else {}
    jobs = [(aid, st) for aid, st in sorted(by.items()) if aid not in feats]
    if a.limit:
        jobs = jobs[:a.limit]
    print(f"{len(by)} assemblies, {len(jobs)} to do, procs {a.procs}", flush=True)
    errs = 0
    with mp.get_context("spawn").Pool(a.procs) as pool, open(tpath, "a") as tf:
        for k, (aid, out, tim, err) in enumerate(pool.imap_unordered(_feat_job, jobs)):
            if err:
                errs += 1
                print(f"ERROR {aid}: {err}", flush=True)
                continue
            feats[aid] = out
            tim["precheck_logged_s"] = pre_t[aid]
            tf.write(json.dumps(tim) + "\n"); tf.flush()
            if (k + 1) % 100 == 0:
                torch.save(feats, fpath)
                print(f"{k + 1}/{len(jobs)}", flush=True)
    torch.save(feats, fpath)
    print(f"done, {len(feats)} assemblies, {errs} errors", flush=True)


# ----------------------------------------------------------------------------------------------- helpers
def attach(G, feats, mode):
    """mode: none | dbg | dbglocal | dbge. Returns new graph dicts (originals untouched)."""
    from disasm.data.blocking import LOCAL_COLS
    out = []
    for g in G:
        if mode == "none":
            out.append(g); continue
        f = feats[g["aid"]][g["skey"]]
        xd = torch.tensor(f["xd"], dtype=g["x"].dtype)
        if mode == "dbglocal":
            xd = xd[:, LOCAL_COLS]
        h = dict(g)
        h["x"] = torch.cat([g["x"], xd], 1)
        if mode == "dbge":
            ead = torch.tensor(f["ead"], dtype=g["ea"].dtype).reshape(-1, 12)
            ea = torch.cat([g["ea"], ead], 1)
            ei = g["ei"]
            have = {(int(s), int(d)) for s, d in zip(ei[0].tolist(), ei[1].tolist())}
            new = [(i, j) for i, j in f["bpairs"] if (i, j) not in have]
            if new:
                # a non-contact blocking edge: contact features 0, DBG features from the per-assembly ray counts
                pos = {e: n for n, e in enumerate(f["bpairs"])}
                fn = torch.tensor(np.asarray(f["bpair_feats"])[[pos[e] for e in new]], dtype=g["ea"].dtype)
                e5 = torch.zeros((len(new), g["ea"].shape[1]), dtype=g["ea"].dtype)
                ei = torch.cat([ei, torch.tensor(new, dtype=ei.dtype).T], 1)
                ea = torch.cat([ea, torch.cat([e5, fn], 1)], 0)
            h["ei"], h["ea"] = ei, ea
        out.append(h)
    return out


def fewest_cost(g, t, s):
    from disasm.eval.replay3 import heuristic_orders
    c = 0.0
    for i in heuristic_orders(g)["fewest_contacts"]:
        c += float(t[i])
        if s[i]:
            break
    return c


def cost_of(score, t, s):
    from disasm.eval.replay3 import score_order
    c = 0.0
    for i in score_order(score):
        c += float(t[i])
        if s[i]:
            break
    return c


# ----------------------------------------------------------------------------------------------- analyze
def auc(score, y):
    from sklearn.metrics import roc_auc_score
    return float(roc_auc_score(y, score)) if 0 < y.sum() < len(y) else None


def stage_analyze(a):
    from disasm.data.blocking import DBG_NAMES
    from disasm.eval.replay3 import heuristic_orders
    from audit_policies import policies, random_policies, optimal_policies
    G = load_graphs()
    feats = torch.load(os.path.join(a.outdir, "dbg_features.pt"), weights_only=False)
    G = [g for g in G if g["aid"] in feats]
    col = {n: i for i, n in enumerate(DBG_NAMES)}
    X = np.concatenate([feats[g["aid"]][g["skey"]]["xd"] for g in G])
    y = np.concatenate([g["pre_free"].numpy() for g in G]).astype(int)
    res = {"n_graphs": len(G), "n_queries": int(len(y)), "free_rate": float(y.mean()), "auc": {}}
    for n in ["any_min", "near_min", "any_cn", "near_cn", "any_+z", "n_free_dirs"]:
        sc = X[:, col[n]] if n == "n_free_dirs" else -X[:, col[n]]
        res["auc"][n] = auc(sc, y)
    # hand features already in the model, for reference: fewest contacts (col 9) and contact fraction (col 10)
    H = np.concatenate([g["x"].numpy() for g in G])
    res["auc"]["hand_ncont (fewest first)"] = auc(-H[:, 9], y)
    res["auc"]["hand_contact_frac"] = auc(-H[:, 10], y)
    for tau in (0.0, 0.01, 0.05):
        pred = X[:, col["any_min"]] <= tau
        tp = int((pred & (y == 1)).sum())
        res[f"any_min<={tau}"] = {"predicted_free": int(pred.sum()), "precision": tp / max(int(pred.sum()), 1),
                                  "recall": tp / max(int(y.sum()), 1)}
    # orderings
    rng = np.random.default_rng(0)
    tot = defaultdict(float)
    n_states = 0
    for g in G:
        s = g["succ"].numpy().astype(bool)
        if not s.any():
            continue
        n_states += 1
        t, tc_all = g["time_s"].numpy().astype(float), g["time_cm"].numpy().astype(float)
        fr = g["pre_free"].numpy().astype(bool)
        tp = np.where(fr, t, t - tc_all)
        tc = np.where(fr, 0.0, tc_all)
        sc = s & ~fr
        q = {"t": t, "s": s, "tp": tp, "fr": fr, "tc": tc, "sc": sc}
        xd = feats[g["aid"]][g["skey"]]["xd"]
        fc = heuristic_orders(g)["fewest_contacts"]
        rank_fc = np.empty(len(fc)); rank_fc[fc] = np.arange(len(fc))
        orders = {
            "fewest_contacts": fc,
            "dbg_global": list(np.lexsort((rank_fc, xd[:, col["any_min"]]))),
            "dbg_local": list(np.lexsort((rank_fc, xd[:, col["near_min"]]))),
            "leak_pre_free_first": list(np.lexsort((rank_fc, ~fr))),
        }
        for k, v in random_policies(q, rng, n_mc=200).items():
            tot[f"random/{k}"] += v
        for k, v in optimal_policies(q).items():
            tot[f"optimal/{k}"] += v
        for name, o in orders.items():
            for k, v in policies(o, q).items():
                tot[f"{name}/{k}"] += v
    res["n_scored_states"] = n_states
    res["totals_s"] = {k: round(v, 1) for k, v in sorted(tot.items())}
    for pol in ("perquery", "pullfirst"):
        f = tot[f"fewest_contacts/{pol}"]
        res[f"ratio_vs_fewest/{pol}"] = {k.split("/")[0]: round(v / f, 3) for k, v in tot.items() if k.endswith("/" + pol)}
    tim = [json.loads(l) for l in open(os.path.join(a.outdir, "timing.jsonl"))]
    tim = [r for r in tim if r["assembly_id"] in feats]
    res["timing"] = {"engine": sorted({r["engine"] for r in tim}),
                     "assemblies": len(tim),
                     "dbg_build_s_total": round(sum(r["build_s"] for r in tim), 1),
                     "dbg_build_s_median": float(np.median([r["build_s"] for r in tim])),
                     "dbg_state_ray_s_total": round(sum(r["state_ray_s"] for r in tim), 1),
                     "logged_precheck_s_total": round(sum(r["precheck_logged_s"] for r in tim), 1),
                     "note": "feature times were measured in a pool of --procs workers; pre-check times are the "
                             "logged label times (10 planner workers, idle-guarded)"}
    json.dump(res, open(os.path.join(a.outdir, "analyze.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))


# ----------------------------------------------------------------------------------------------- cv
def stage_cv(a):
    import train_v2
    from cv_v2 import folds
    from train_v2 import Batcher, norm_stats, train_one, predict, order_score
    from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
    from audit_cv_extra import part_features
    from disasm.models.ranker3 import Ranker3
    from disasm.data.graph import NODE_DIM, EDGE_DIM_V3
    from disasm.data.blocking import DBG_DIM, LOCAL_COLS, EDGE_DBG_DIM
    from disasm.util.runlog import log_load
    log_load(a.outdir, "cv_start")
    split = json.load(open(os.path.join(ROOT, "data/splits/v2_split.json")))
    fold_of = folds(split)
    feats = torch.load(os.path.join(a.outdir, "dbg_features.pt"), weights_only=False)
    Gall = load_graphs()
    missing = {g["aid"] for g in Gall} - set(feats)
    assert not missing, f"{len(missing)} assemblies lack DBG features (features stage errors?)"
    G = [g for g in Gall if g["succ"].any()]
    views = {m: attach(G, feats, m) for m in ("none", "dbg", "dbglocal", "dbge")}
    seeds = [int(x) for x in a.seeds.split(",")]
    variants = a.variants.split(",")
    res_p = os.path.join(a.outdir, "results.json")
    res = json.load(open(res_p)) if os.path.exists(res_p) else []
    done = {(r["fold"], r["variant"], r.get("seed")) for r in res}
    logf = open(os.path.join(a.outdir, "cv_log.txt"), "a")

    def log(s):
        print(s, flush=True); logf.write(s + "\n"); logf.flush()

    def add(r):
        res.append(r); json.dump(res, open(res_p, "w"), indent=1)
        log(f"fold {r['fold']} {r['variant']} s{r.get('seed')}: total {r['total']:.0f} vs fewest {r['fewest']:.0f} "
            f"(ratio {r['ratio_vs_fewest']:.3f})")

    def chosen(var):
        sel = json.load(open(os.path.join(ROOT, "experiments/2026-11-24_run05_train", var, "selection.json")))
        return {"wd": 1e-4, "dropout": 0.1, "batch": 32, "max_epochs": 150, "patience": 25, "smooth": 5,
                "min_epochs": 10, "tau": 0.1, **sel["chosen"]}

    dims = {"none": (0, 0), "dbg": (DBG_DIM, 0), "dbglocal": (len(LOCAL_COLS), 0), "dbge": (DBG_DIM, EDGE_DBG_DIM)}
    for k in range(5):
        kin = (k + 1) % 5
        sel = lambda V, ks: [g for g in V if fold_of[g["aid"]] in ks]  # noqa: E731
        others = [f for f in range(5) if f not in (k, kin)]
        va0 = sel(views["none"], [k])
        fw = sum(fewest_cost(g, g["time_s"].numpy(), g["succ"].numpy()) for g in va0)
        for name in variants:
            mode = {"gbdt_pc": "none", "gbdt_pc_dbg": "dbg", "gbdt_pc_dbglocal": "dbglocal", "gnn_survival": "none",
                    "gnn_survival_dbg": "dbg", "gnn_survival_dbge": "dbge"}[name]
            V = views[mode]
            tr, inner, va = sel(V, others), sel(V, [kin]), sel(V, [k])
            for sd in seeds:
                if (k, name, sd) in done:
                    continue
                if name.startswith("gbdt"):
                    # trees train on the training folds only, as in audit_cv_extra
                    trf = tr
                    X = np.concatenate([part_features(g) for g in trf])
                    ys = np.concatenate([g["succ"].numpy() for g in trf]).astype(int)
                    yc = np.concatenate([np.minimum(g["time_s"].numpy(), g["T"]) for g in trf])
                    clf = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, random_state=sd).fit(X, ys)
                    reg = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, random_state=sd).fit(
                        X, np.log(yc + 1e-3))
                    tot = 0.0
                    for g in va:
                        F = part_features(g)
                        p = clf.predict_proba(F)[:, 1]
                        c = np.exp(reg.predict(F)) - 1e-3
                        tot += cost_of(p / np.maximum(c, 1e-3), g["time_s"].numpy(), g["succ"].numpy())
                else:
                    var = "gnn_survival"
                    dx, de = dims[mode]
                    enc, head = train_v2.VARIANTS[var][0], train_v2.VARIANTS[var][1]
                    orig = train_v2.build_model
                    train_v2.build_model = lambda v, cfg, T: Ranker3(enc, NODE_DIM + dx, EDGE_DIM_V3 + de, head,
                                                                     h=cfg["hidden"], layers=cfg["layers"],
                                                                     dropout=cfg["dropout"], K=8, T=T)
                    try:
                        b = Batcher(norm_stats(tr), a.device)
                        od = os.path.join(a.outdir, "ckpt", name, f"fold{k}_s{sd}")
                        train_one(var, {**chosen(var), "seed": sd}, tr, inner, b, od, a.device, log)
                        d = torch.load(os.path.join(od, "best.pt"), weights_only=False)
                        m = train_v2.build_model(var, d["cfg"], va[0]["T"]); m.load_state_dict(d["state_dict"])
                        m.to(a.device)
                        tot = sum(cost_of(order_score(p, c, "p_over_c"), g["time_s"].numpy(), g["succ"].numpy())
                                  for (p, c), g in zip(predict(m, va, b), va))
                    finally:
                        train_v2.build_model = orig
                add({"fold": k, "variant": name, "seed": sd, "total": tot, "fewest": fw, "ratio_vs_fewest": tot / fw,
                     "n_states": len(va)})
    summ = {}
    for v in sorted({r["variant"] for r in res}):
        by = defaultdict(lambda: [0.0, 0.0, 0])
        for r in res:
            if r["variant"] == v:
                by[r["seed"]][0] += r["total"]; by[r["seed"]][1] += r["fewest"]; by[r["seed"]][2] += 1
        full = {sd: tf for sd, tf in by.items() if tf[2] == 5}
        rat = {sd: tf[0] / tf[1] for sd, tf in full.items()}
        summ[v] = {"per_seed": rat, "pooled_ratio_mean": float(np.mean(list(rat.values()))) if rat else None,
                   "pooled_ratio_sd": float(np.std(list(rat.values()), ddof=1)) if len(rat) > 1 else None,
                   "n_seeds_complete": len(rat)}
    json.dump(summ, open(os.path.join(a.outdir, "summary.json"), "w"), indent=1)
    log(json.dumps(summ, indent=1))
    log_load(a.outdir, "cv_end")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=["features", "analyze", "cv"])
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--procs", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0, help="features: only the first N assemblies (smoke test)")
    ap.add_argument("--seeds", default="100,101,102")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--variants", default="gbdt_pc,gbdt_pc_dbg,gbdt_pc_dbglocal,gnn_survival,gnn_survival_dbg,"
                                          "gnn_survival_dbge")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    {"features": stage_features, "analyze": stage_analyze, "cv": stage_cv}[a.stage](a)


if __name__ == "__main__":
    main()
