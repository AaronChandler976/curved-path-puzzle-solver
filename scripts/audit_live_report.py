#!/usr/bin/env python
"""Final audit: summarise an audit live run (results.jsonl of scripts/live_abd.py): per-method total planner time with
a bootstrap 95% CI over assemblies, complete/stuck counts, planner calls, and paired ratios (with Wilcoxon p, uncorrected)
for the requested pairs. Seed variants "<m>#sNNN" are averaged per assembly into "<m>" (and also kept per seed).
Usage: audit_live_report.py <run_dir> [A:B ...]"""
import json, os, sys
from collections import defaultdict
import numpy as np
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
from disasm.eval.stats import paired


def main():
    d = sys.argv[1]
    att = {}
    for l in open(os.path.join(d, "results.jsonl")):
        r = json.loads(l)
        k = (r["assembly_id"], r["method"])
        if k not in att or (att[k].get("confounded") and not r.get("confounded")):
            att[k] = r
    per = defaultdict(dict)
    meta = defaultdict(lambda: {"complete": 0, "stuck": 0, "calls": 0, "error": 0, "confounded": 0})
    for (aid, m), r in att.items():
        base = m.split("#s")[0]
        if m.endswith("@pf") and not base.endswith("@pf"):
            base += "@pf"
        for key in {m, base}:
            per[key].setdefault(aid, []).append(float(r.get("planner_s") or 0.0))
            if key == m:
                mm = meta[m]
                mm["complete" if r.get("status") == "complete" else "stuck"] += 1
                mm["calls"] += r.get("calls") or 0
                mm["error"] += bool(r.get("error"))
                mm["confounded"] += bool(r.get("confounded"))
    out = {"methods": {}, "pairs": {}}
    for m in sorted(per):
        aids = sorted(per[m])
        v = np.array([np.mean(per[m][a]) for a in aids])
        idx = np.random.default_rng(0).integers(0, len(v), (10000, len(v)))
        bs = v[idx].sum(1)
        out["methods"][m] = {"n_assemblies": len(aids), "total_s": float(v.sum()),
                             "ci95": [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))], **meta.get(m, {})}
        print(f"{m:28s} n={len(aids):3d} total {v.sum():9.1f} s [{np.percentile(bs, 2.5):.0f}, {np.percentile(bs, 97.5):.0f}] {dict(meta.get(m, {}))}")
    for pr in sys.argv[2:]:
        a, b = pr.split(":")
        aids = sorted(set(per[a]) & set(per[b]))
        x = [np.mean(per[a][i]) for i in aids]; y = [np.mean(per[b][i]) for i in aids]
        p = paired(x, y, 10000)
        out["pairs"][pr] = p
        print(f"{a} / {b}: ratio {p['ratio']:.3f} [{p['ratio_ci'][0]:.3f}, {p['ratio_ci'][1]:.3f}] HL {p['hl']:+.2f} W/T/L {p['wins']}/{p['ties']}/{p['losses']} p {p['p']:.2g}")
    json.dump(out, open(os.path.join(d, "summary.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
