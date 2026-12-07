"""Throwaway diagnostic (2026-12-07, train+val only, no training): split the pull-first totals of the orderings in
stage_analyze into states with at least one free straight pull vs states with none. Same data, orderings and
cost model (audit_policies.policies) as scripts/explore_dbg.py stage_analyze."""
import json, os, sys
from collections import defaultdict
import numpy as np, torch
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src")); sys.path.insert(0, os.path.join(ROOT, "scripts"))
from explore_dbg import load_graphs
from disasm.data.blocking import DBG_NAMES
from disasm.eval.replay3 import heuristic_orders
from audit_policies import policies
out = os.path.dirname(os.path.abspath(__file__))
G = load_graphs()
feats = torch.load(os.path.join(out, "dbg_features.pt"), weights_only=False)
col = {n: i for i, n in enumerate(DBG_NAMES)}
tot, cnt = defaultdict(float), defaultdict(int)
for g in G:
    if g["aid"] not in feats: continue
    s = g["succ"].numpy().astype(bool)
    if not s.any(): continue
    t, tc_all = g["time_s"].numpy().astype(float), g["time_cm"].numpy().astype(float)
    fr = g["pre_free"].numpy().astype(bool)
    q = {"t": t, "s": s, "tp": np.where(fr, t, t - tc_all), "fr": fr, "tc": np.where(fr, 0.0, tc_all), "sc": s & ~fr}
    xd = feats[g["aid"]][g["skey"]]["xd"]
    fc = heuristic_orders(g)["fewest_contacts"]
    rk = np.empty(len(fc)); rk[fc] = np.arange(len(fc))
    orders = {"fewest_contacts": fc, "dbg_global": list(np.lexsort((rk, xd[:, col["any_min"]]))),
              "leak_pre_free_first": list(np.lexsort((rk, ~fr)))}
    grp = "free_pull" if fr.any() else "no_free_pull"
    cnt[grp] += 1
    for name, o in orders.items():
        for pol in ("pullfirst", "perquery"):
            tot[f"{name}/{pol}/{grp}"] += policies(o, q)[pol]
res = {"n_states": dict(cnt), "totals_s": {k: round(v, 1) for k, v in sorted(tot.items())}}
json.dump(res, open(os.path.join(out, "diag_pullfirst_split.json"), "w"), indent=1)
print(json.dumps(res, indent=1))
