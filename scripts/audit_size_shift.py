#!/usr/bin/env python
"""Final audit (2026-11-27), EXPLORATORY: is the test failure explained by assembly size / source shift?

Frozen GNN-Surv checkpoints (5 seeds), no training. For every queried part of every scored state: predicted p, the
logged main-configuration outcome, whether its straight pull was free, and the assembly's part count and source.
Reports, per split (train in-sample, val, test) and part-count bin: the observed success rate among confident
predictions (p >= 0.9) for parts whose straight pull is BLOCKED (where a wrong p costs a CMG-RRT timeout), the mean
predicted p there, and the ECE of p over all parts. Test numbers are post-hoc exploratory.
"""
import json, os, sys
import numpy as np, torch
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src")); sys.path.insert(0, os.path.join(ROOT, "scripts"))
from eval_v2 import model_scores

def pbin(n):
    return "3-4" if n <= 4 else "5-6" if n <= 6 else "7-8" if n <= 8 else "9-10" if n <= 10 else "11-12"

def main():
    out = os.path.join(ROOT, "experiments/2026-11-27_audit_size_shift")
    cks = json.load(open(os.path.join(ROOT, "configs/final_methods.json")))["gnn_survival"]
    P = os.path.join(ROOT, "data/processed/run05")
    res = {}
    for sp, f in (("train", "graphs_train_val.pt"), ("val", "graphs_train_val.pt"), ("test", "graphs_test.pt")):
        G = [g for g in torch.load(os.path.join(P, f), weights_only=False) if g["split"] == sp and g["succ"].any()]
        S = model_scores("gnn_survival", cks, G, None, "cpu")
        rows = []
        for gi, g in enumerate(G):
            p = np.mean([S[k][gi][1] for k in range(len(S))], 0)
            for i in range(len(p)):
                rows.append((pbin(g["n_parts"]), g["source"], float(p[i]), bool(g["succ"][i]), bool(g["pre_free"][i])))
        r = {}
        for b in ("3-4", "5-6", "7-8", "9-10", "11-12", "all"):
            sub = [x for x in rows if b == "all" or x[0] == b]
            if not sub:
                continue
            conf = [x for x in sub if x[2] >= 0.9 and not x[4]]
            pp = np.array([x[2] for x in sub]); yy = np.array([x[3] for x in sub], float)
            edges = np.linspace(0, 1, 11); ece = 0.0
            for lo, hi in zip(edges[:-1], edges[1:]):
                m = (pp >= lo) & (pp < hi if hi < 1 else pp <= hi)
                if m.any():
                    ece += m.mean() * abs(pp[m].mean() - yy[m].mean())
            blocked = [x for x in sub if not x[4]]
            r[b] = {"n_parts_queried": len(sub), "n_blocked": len(blocked),
                    "n_confident_blocked": len(conf),
                    "frac_blocked_predicted_confident": len(conf) / max(1, len(blocked)),
                    "observed_success_confident_blocked": float(np.mean([x[3] for x in conf])) if conf else None,
                    "mean_p_confident_blocked": float(np.mean([x[2] for x in conf])) if conf else None,
                    "observed_success_blocked": float(np.mean([x[3] for x in blocked])) if blocked else None,
                    "mean_p_blocked": float(np.mean([x[2] for x in blocked])) if blocked else None,
                    "ece_all_parts": float(ece)}
        res[sp] = r
    json.dump(res, open(os.path.join(out, "results.json"), "w"), indent=1)
    for sp, r in res.items():
        for b, v in r.items():
            print(sp, b, v["n_blocked"], v["n_confident_blocked"], round(v["frac_blocked_predicted_confident"], 3),
                  v["observed_success_confident_blocked"] and round(v["observed_success_confident_blocked"], 3),
                  v["mean_p_blocked"] and round(v["mean_p_blocked"], 3), v["observed_success_blocked"] and round(v["observed_success_blocked"], 3),
                  round(v["ece_all_parts"], 3))

if __name__ == "__main__":
    main()
