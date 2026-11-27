#!/usr/bin/env python
"""Final audit (2026-11-27), EXPLORATORY, train+val only (the test split is never loaded).

Same 5-fold group CV as scripts/cv_v2.py (same folds, inner-fold early stopping, held-out fold replayed). Adds:
  1. gbdt_bce / gbdt_pc  — the strongest non-deep baseline the registered comparison left out: gradient-boosted trees
     (sklearn HistGradientBoosting, fixed default-ish settings, NO tuning) on the same per-part features
     (18 node features + mean/max of the 5 incoming edge features). p from a classifier of success; c from a
     regressor of min(t, T) (fully observed, so no censoring issue for c). Order by p (bce) or p/c (pc).
  2. Positive controls (should become much cheaper if the training + replay pipeline can use a strong signal):
     gbdt_pc_leak and gnn_survival_leak get one extra node feature = the logged straight-pull outcome (pre_free).
     That feature is a label leak by design; it is never a valid model input.
  3. CMG-RRT-only labels (cm_*): gnn_survival and gnn_bce trained and replayed on the secondary configuration, where
     every query runs CMG-RRT and costs vary much more, to ask whether cost modelling matters when costs really
     differ. Compared with fewest contacts replayed on the same configuration.
GNN configs = the val-chosen ones (experiments/2026-11-24_run05_train/<variant>/selection.json), seeds 100-102.
Output: <outdir>/results.json (per fold, variant, seed: held-out total, fewest-contacts total, ratio).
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
TRAIN_DIR = os.path.join(ROOT, "experiments/2026-11-24_run05_train")


def part_features(g, leak=False):
    x = g["x"].numpy().astype(float)
    n = x.shape[0]
    ea, ei = g["ea"].numpy().astype(float), g["ei"].numpy()
    mean_in, max_in = np.zeros((n, ea.shape[1] if ea.size else 5)), np.zeros((n, ea.shape[1] if ea.size else 5))
    for j in range(n):
        m = ei[1] == j
        if m.any():
            mean_in[j], max_in[j] = ea[m].mean(0), ea[m].max(0)
    f = [x, mean_in, max_in]
    if leak:
        f.append(g["pre_free"].numpy().astype(float)[:, None])
    return np.concatenate(f, 1)


def cost_of(score, t, s):
    from disasm.eval.replay3 import score_order
    c = 0.0
    for i in score_order(score):
        c += float(t[i])
        if s[i]:
            break
    return c


def fewest(g, t, s):
    from disasm.eval.replay3 import heuristic_orders
    c = 0.0
    for i in heuristic_orders(g)["fewest_contacts"]:
        c += float(t[i])
        if s[i]:
            break
    return c


def cm_view(g):
    """graph with the CMG-RRT-only configuration as its labels."""
    h = dict(g)
    t = g["time_cm"].double()
    h["succ"], h["time_s"], h["cens_t"] = g["succ_cm"].bool(), t, torch.minimum(t, torch.tensor(g["T"], dtype=t.dtype))
    return h


def leak_view(g):
    h = dict(g)
    h["x"] = torch.cat([g["x"], g["pre_free"].float()[:, None].to(g["x"].dtype)], 1)
    return h


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--parts", default="gbdt,leak,cm")
    ap.add_argument("--seeds", default="100,101,102")
    ap.add_argument("--device", default="cuda")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    from disasm.util.runlog import log_load
    log_load(a.outdir, "start")
    import train_v2
    from cv_v2 import folds
    from train_v2 import Batcher, norm_stats, train_one, predict, order_score
    from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
    split = json.load(open(os.path.join(ROOT, "data/splits/v2_split.json")))
    fold_of = folds(split)
    P = os.path.join(ROOT, "data/processed/run05")
    Gall = torch.load(os.path.join(P, "graphs_train_val.pt"), weights_only=False)
    assert all(g["split"] in ("train", "val") for g in Gall)
    G = [g for g in Gall if g["succ"].any()]
    Gcm = [cm_view(g) for g in Gall if g["succ_cm"].any()]
    parts = a.parts.split(",")
    seeds = [int(x) for x in a.seeds.split(",")]
    res_p = os.path.join(a.outdir, "results.json")
    res = json.load(open(res_p)) if os.path.exists(res_p) else []
    done = {(r["fold"], r["variant"], r.get("seed")) for r in res}
    logf = open(os.path.join(a.outdir, "log.txt"), "a")

    def log(s):
        print(s, flush=True); logf.write(s + "\n"); logf.flush()

    def add(r):
        res.append(r); json.dump(res, open(res_p, "w"), indent=1)
        log(f"fold {r['fold']} {r['variant']} s{r.get('seed')}: total {r['total']:.0f} vs fewest {r['fewest']:.0f} "
            f"(ratio {r['ratio_vs_fewest']:.3f})")

    def chosen(var):
        sel = json.load(open(os.path.join(TRAIN_DIR, var, "selection.json")))
        return {"wd": 1e-4, "dropout": 0.1, "batch": 32, "max_epochs": 150, "patience": 25, "smooth": 5,
                "min_epochs": 10, "tau": 0.1, **sel["chosen"]}

    def gnn_run(var, tr, inner, va, k, name, d_extra=0):
        from disasm.data.graph import NODE_DIM, EDGE_DIM_V3
        from disasm.models.ranker3 import Ranker3
        enc, head = train_v2.VARIANTS[var][0], train_v2.VARIANTS[var][1]
        orig = train_v2.build_model
        if d_extra:
            train_v2.build_model = lambda v, cfg, T: Ranker3(enc, NODE_DIM + d_extra, EDGE_DIM_V3, head, h=cfg["hidden"],
                                                             layers=cfg["layers"], dropout=cfg["dropout"], K=8, T=T)
        try:
            st = norm_stats(tr)
            b = Batcher(st, a.device)
            rule = "p" if head == "bce" else "p_over_c"
            fw = sum(fewest(g, g["time_s"].numpy(), g["succ"].numpy()) for g in va)
            for sd in seeds:
                if (k, name, sd) in done:
                    continue
                train_one(var, {**chosen(var), "seed": sd}, tr, inner, b, os.path.join(a.outdir, name, f"fold{k}_s{sd}"),
                          a.device, log)
                d = torch.load(os.path.join(a.outdir, name, f"fold{k}_s{sd}", "best.pt"), weights_only=False)
                m = train_v2.build_model(var, d["cfg"], va[0]["T"]); m.load_state_dict(d["state_dict"]); m.to(a.device)
                tot = sum(cost_of(order_score(p, c, rule), g["time_s"].numpy(), g["succ"].numpy())
                          for (p, c), g in zip(predict(m, va, b), va))
                add({"fold": k, "variant": name, "seed": sd, "total": tot, "fewest": fw, "ratio_vs_fewest": tot / fw,
                     "n_states": len(va)})
        finally:
            train_v2.build_model = orig

    for k in range(5):
        kin = (k + 1) % 5
        tr = [g for g in G if fold_of[g["aid"]] not in (k, kin)]
        inner = [g for g in G if fold_of[g["aid"]] == kin]
        va = [g for g in G if fold_of[g["aid"]] == k]
        fw = sum(fewest(g, g["time_s"].numpy(), g["succ"].numpy()) for g in va)
        if "gbdt" in parts or "leak" in parts:
            for leak in ([False] if "leak" not in parts else ([False, True] if "gbdt" in parts else [True])):
                X = np.concatenate([part_features(g, leak) for g in tr])
                ys = np.concatenate([g["succ"].numpy() for g in tr]).astype(int)
                yc = np.concatenate([np.minimum(g["time_s"].numpy(), g["T"]) for g in tr])
                for sd in seeds:
                    names = ["gbdt_pc_leak"] if leak else ["gbdt_bce", "gbdt_pc"]
                    if all((k, n, sd) in done for n in names):
                        continue
                    clf = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, random_state=sd).fit(X, ys)
                    reg = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, random_state=sd).fit(X, np.log(yc + 1e-3))
                    tot = defaultdict(float)
                    for g in va:
                        F = part_features(g, leak)
                        p = clf.predict_proba(F)[:, 1]
                        c = np.exp(reg.predict(F)) - 1e-3
                        t, s = g["time_s"].numpy(), g["succ"].numpy()
                        if leak:
                            tot["gbdt_pc_leak"] += cost_of(p / np.maximum(c, 1e-3), t, s)
                        else:
                            tot["gbdt_bce"] += cost_of(p, t, s)
                            tot["gbdt_pc"] += cost_of(p / np.maximum(c, 1e-3), t, s)
                    for n in names:
                        add({"fold": k, "variant": n, "seed": sd, "total": tot[n], "fewest": fw,
                             "ratio_vs_fewest": tot[n] / fw, "n_states": len(va)})
        if "leak" in parts:
            gnn_run("gnn_survival", [leak_view(g) for g in tr], [leak_view(g) for g in inner], [leak_view(g) for g in va],
                    k, "gnn_survival_leak", d_extra=1)
        if "cm" in parts:
            trc = [g for g in Gcm if fold_of[g["aid"]] not in (k, kin)]
            inc = [g for g in Gcm if fold_of[g["aid"]] == kin]
            vac = [g for g in Gcm if fold_of[g["aid"]] == k]
            for var in ("gnn_survival", "gnn_bce"):
                gnn_run(var, trc, inc, vac, k, f"cm_{var}")
            if (k, "cm_random", None) not in done:
                from disasm.eval.replay3 import random_expectation
                fwc = sum(fewest(g, g["time_s"].numpy(), g["succ"].numpy()) for g in vac)
                rnd = sum(random_expectation(g["time_s"].numpy(), g["succ"].numpy().astype(bool))[0] for g in vac)
                opt = sum(float(g["time_s"][g["succ"]].min()) for g in vac)
                add({"fold": k, "variant": "cm_random", "seed": None, "total": rnd, "fewest": fwc, "ratio_vs_fewest": rnd / fwc,
                     "n_states": len(vac)})
                add({"fold": k, "variant": "cm_optimal", "seed": None, "total": opt, "fewest": fwc, "ratio_vs_fewest": opt / fwc,
                     "n_states": len(vac)})
    # pooled summary: sum over folds of totals / sum of fewest (per seed), mean ± std over seeds
    summ = {}
    for v in sorted({r["variant"] for r in res}):
        rs = [r for r in res if r["variant"] == v]
        by = defaultdict(lambda: [0.0, 0.0])
        for r in rs:
            by[r.get("seed")][0] += r["total"]; by[r.get("seed")][1] += r["fewest"]
        rat = [t / f for t, f in by.values()]
        summ[v] = {"pooled_ratio_mean": float(np.mean(rat)), "pooled_ratio_sd": float(np.std(rat, ddof=1)) if len(rat) > 1 else 0.0,
                   "pooled_total_mean": float(np.mean([t for t, _ in by.values()])), "fewest_total": float(list(by.values())[0][1]),
                   "n_seeds": len(rat), "n_folds": len({r["fold"] for r in rs})}
    json.dump(summ, open(os.path.join(a.outdir, "summary.json"), "w"), indent=1)
    log(json.dumps(summ, indent=1))
    log_load(a.outdir, "end")


if __name__ == "__main__":
    main()
