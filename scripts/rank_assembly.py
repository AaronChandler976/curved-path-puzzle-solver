#!/usr/bin/env python
"""Inference: rank the parts of one assembly state with a trained ranker (no planner is run).

Input: an assembly folder of part meshes (0.obj, 1.obj, ... in their assembled poses, as in the Assemble Them All
data) and a checkpoint from the release (configs/final_frozen.yaml lists them). Output: for every present part, the
predicted P(success within T) p, expected query cost c (survival heads) and the query order (descending p/c, or p for
BCE heads). With --plan it also runs the oracle (straight-pull pre-check, then CMG-RRT) on the parts in that order
until the first success, i.e. one step of the live disassembly.

Example:
  python scripts/rank_assembly.py data/raw/multi_assembly/multi_assembly/01310 \
      --ckpt experiments/2026-11-24_run05_train/gnn_survival/seed101/best.pt --removed 0,1,2,3,4,6
"""
import argparse
import json
import os
import sys

import numpy as np
import torch

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("assembly_dir")
    ap.add_argument("--ckpt", required=True, help="a run 05 checkpoint (best.pt) of an MLP/GNN variant")
    ap.add_argument("--removed", default="", help="comma list of part ids already removed (default: none)")
    ap.add_argument("--plan", action="store_true", help="also query the oracle in this order until the first success")
    ap.add_argument("--T", type=float, default=30.0)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    from disasm.oracle.cmgrrt import load_assembly
    from disasm.data.graph import state_graph_v3
    from train_v2 import Batcher, VARIANTS, build_model, forward, order_score
    asm = load_assembly(a.assembly_dir)
    removed = [int(x) for x in a.removed.split(",") if x != ""]
    present = sorted(set(asm.part_ids) - set(removed))
    d = torch.load(a.ckpt, weights_only=False, map_location="cpu")
    var = d["variant"]
    if VARIANTS[var][3]:
        raise SystemExit("PointNet variants need point clouds; use a non-PointNet checkpoint here")
    m = build_model(var, d["cfg"], a.T); m.load_state_dict(d["state_dict"]); m.eval()
    pres, X, ei, ea = state_graph_v3(asm, present)
    g = {"aid": asm.id, "present": pres, "x": torch.tensor(X), "ei": torch.tensor(ei), "ea": torch.tensor(ea),
         "succ": torch.zeros(len(pres), dtype=torch.bool), "cens_t": torch.zeros(len(pres)), "time_s": torch.zeros(len(pres))}
    with torch.no_grad():
        p, c = m.predict(forward(m, Batcher(d["norm"], "cpu")([g])))
    p = p.numpy(); c = None if c is None else c.numpy()
    rule = "p" if VARIANTS[var][1] == "bce" else "p_over_c"
    s = order_score(p, c, rule)
    order = [pres[i] for i in np.lexsort((np.arange(len(pres)), -s))]
    rows = [{"part": pres[i], "p": round(float(p[i]), 3), "c_s": None if c is None else round(float(c[i]), 2),
             "rank": order.index(pres[i]) + 1} for i in range(len(pres))]
    print(json.dumps({"assembly": asm.id, "variant": var, "present": pres, "order": order,
                      "parts": sorted(rows, key=lambda r: r["rank"])}, indent=1))
    if a.plan:
        from disasm.oracle.oracle_v2 import query_v2
        import tempfile
        wd = tempfile.mkdtemp(prefix="rank_assembly_")
        for part in order:
            r = query_v2(asm, set(removed), part, a.T, a.seed, wd, always_cmgrrt=False, save_path=False)
            print(f"part {part}: {r['outcome']} in {r['time_s']:.2f} s (stage {r.get('stage')})")
            if r["outcome"] == "success":
                break


if __name__ == "__main__":
    main()
