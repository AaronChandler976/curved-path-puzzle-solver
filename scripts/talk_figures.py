#!/usr/bin/env python
"""Slide figures (vector PDF, large type) for talk/main.tex, read from saved outputs only (nothing is recomputed on
test except where the source run is itself a labelled exploratory analysis).

  query_times.pdf     distribution of logged query costs (train+val labels, main configuration)
  shift.pdf           part-count mix of train / val / test (data/splits/v2_split.json)
  survival_curve.pdf  GNN-Surv (seed 101) predicted survival curves for two parts of one val state
  totals.pdf          test totals, replay and live, key orderings (reports/final_eval)
  forest.pdf          registered test-replay contrasts as ratio of totals with 95% CI
  failure.pdf         test states where GNN-Surv paid more than fewest contacts (failure_analysis.json)
  dispatch.pdf        EXPLORATORY: dispatch policies x orderings, test replay (experiments/2026-11-27_audit_policies_test)
  retest.pdf          EXPLORATORY: CMG-RRT re-run success rates (experiments/2026-11-27_audit_retest_*), if present
Colors: ours blue, ASAP orange, untrained gray (reference palette, validated pair); identity is also in the labels.
"""
import json
import os
import sys
from collections import defaultdict

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
OUT = os.path.join(ROOT, "talk/figures")
BLUE, ORANGE, GRAY, LGRAY, INK, INK2, GRID = "#2a78d6", "#eb6834", "#9a9893", "#cfcdc8", "#1d1d1b", "#52514e", "#e6e5e1"
AQUA = "#1baf7a"
NAMES = {"random": "random", "outside_in": "outside-in", "fewest_contacts": "fewest contacts", "asap_zs": "ASAP zero-shot",
         "asap_retrained": "ASAP retrained", "mlp_bce": "MLP-BCE", "mlp_survival": "MLP-Surv", "gnn_bce": "GNN-BCE",
         "gnn_survival": "GNN-Surv (ours)", "gnn_survival_tail": "GNN-Surv-Tail", "pn_gnn_survival": "PN-GNN-Surv"}


def color(m):
    return ORANGE if m.startswith("asap") else GRAY if m in ("random", "outside_in", "fewest_contacts") else BLUE


def setup():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 12, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                         "ytick.color": INK2, "pdf.fonttype": 42, "font.family": "DejaVu Sans",
                         "axes.spines.top": False, "axes.spines.right": False, "axes.titlesize": 12,
                         "axes.titleweight": "bold", "axes.titlecolor": INK})
    return plt


def save(fig, name):
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, name), transparent=True)
    print("wrote", name)


def query_times(plt):
    split = json.load(open(os.path.join(ROOT, "data/splits/v2_split.json")))
    keep = set(split["train"]) | set(split["val"])
    free, cm, uns = [], [], []
    for line in open(os.path.join(ROOT, "data/labels/pilot_v2/labels.jsonl")):
        d = json.loads(line)
        if d["assembly_id"] not in keep:
            continue
        if d["precheck_free"]:
            free.append(d["precheck_time_s"])
        elif d["cmgrrt_outcome"] == "success":
            cm.append(d["precheck_time_s"] + d["cmgrrt_time_s"])
        else:
            uns.append(d["precheck_time_s"] + d["cmgrrt_time_s"])
    bins = np.logspace(-3, 2.1, 52)
    fig, ax = plt.subplots(figsize=(5.8, 3.2))
    n = len(free) + len(cm) + len(uns)
    ax.hist([free, cm, uns], bins=bins, stacked=True, color=[AQUA, BLUE, ORANGE], edgecolor="white", linewidth=0.4,
            label=[f"straight pull frees it ({len(free) / n:.0%})", f"CMG-RRT finds a path ({len(cm) / n:.0%})",
                   f"timeout, unsolved ({len(uns) / n:.0%})"])
    ax.set_xscale("log")
    ax.axvline(30, color=INK2, lw=1, ls=(0, (3, 3)))
    ax.text(30, ax.get_ylim()[1] * 0.92, " T = 30 s", color=INK2, fontsize=11, va="top")
    ax.set_xlabel("query cost (s, log scale)")
    ax.set_ylabel("queries")
    ax.legend(frameon=False, fontsize=11, loc="upper left")
    ax.grid(axis="y", color=GRID, lw=0.6); ax.set_axisbelow(True)
    save(fig, "query_times.pdf"); plt.close(fig)
    return {"n": n, "free": len(free), "cmgrrt": len(cm), "unsolved": len(uns),
            "median_free_s": float(np.median(free)), "median_unsolved_s": float(np.median(uns))}


def shift(plt):
    s = json.load(open(os.path.join(ROOT, "data/splits/v2_split.json")))
    bins = [(3, 4), (5, 6), (7, 8), (9, 10), (11, 12)]
    fig, ax = plt.subplots(figsize=(5.6, 2.5))
    cols = ["#d6e6f8", "#9cc3ee", "#5d9be0", "#2a78d6", "#1a4f93"]
    for j, sp in enumerate(["train", "val", "test"]):
        ids = s[sp]
        left = 0.0
        for (lo, hi), c in zip(bins, cols):
            f = sum(lo <= s["n_parts"][a] <= hi for a in ids) / len(ids)
            ax.barh(j, f, left=left, color=c, edgecolor="white", linewidth=2, height=0.62)
            if f > 0.06:
                ax.text(left + f / 2, j, f"{f:.0%}", ha="center", va="center", fontsize=11,
                        color="white" if lo >= 9 else INK)
            left += f
    ax.set_yticks(range(3)); ax.set_yticklabels([f"train ({len(s['train'])})", f"val ({len(s['val'])})",
                                                 f"test ({len(s['test'])})"])
    ax.invert_yaxis(); ax.set_xlim(0, 1); ax.set_xticks([])
    ax.spines[["bottom", "left"]].set_visible(False)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=c, label=f"{lo}-{hi} parts") for (lo, hi), c in zip(bins, cols)], ncol=5,
              frameon=False, fontsize=10.5, loc="lower center", bbox_to_anchor=(0.45, 1.0), handlelength=1,
              columnspacing=1.0)
    save(fig, "shift.pdf"); plt.close(fig)


def survival_curve(plt):
    import torch
    from eval_v2 import model_scores
    ck = [c for c in json.load(open(os.path.join(ROOT, "configs/final_methods.json")))["gnn_survival"] if "seed101" in c]
    G = [g for g in torch.load(os.path.join(ROOT, "data/processed/run05/graphs_train_val.pt"), weights_only=False)
         if g["split"] == "val"]
    # deterministic pick: the first val state (file order) with one free pull and one CMG-RRT timeout
    from train_v2 import Batcher, build_model
    d = torch.load(os.path.join(ROOT, ck[0]), weights_only=False, map_location="cpu")
    m = build_model("gnn_survival", d["cfg"], 30.0); m.load_state_dict(d["state_dict"]); m.eval()
    b = Batcher([t for t in d["norm"]], "cpu")
    for g in G:
        pf, s = g["pre_free"].numpy().astype(bool), g["succ"].numpy().astype(bool)
        if len(s) >= 4 and pf.any() and (~s).any():
            break
    bb = b([g])
    with torch.no_grad():
        out = m(bb["x"], bb["ei"], bb["ea"])
        h = torch.sigmoid(out).numpy()
    S = np.cumprod(1 - h, 1)
    edges = m.edges.numpy()
    p, c = m.predict(out)
    p, c = p.numpy(), c.numpy()
    i_easy = int(np.argmax(np.where(pf, p / c, -1)))
    i_hard = int(np.argmax(np.where(~s, p, -1)))
    fig, ax = plt.subplots(figsize=(5.2, 3.4))
    tt = np.concatenate([[0.0], edges])
    for i, col, lab in ((i_easy, BLUE, "part A"), (i_hard, ORANGE, "part B")):
        ax.step(tt, np.concatenate([[1.0], S[i]]), where="post", color=col, lw=2.4,
                label=f"{lab}: p = {p[i]:.2f}, c = {c[i]:.1f} s,  logged: "
                      + ("pull frees it" if pf[i] else ("CMG-RRT success" if s[i] else "timeout")))
    ax.set_xscale("symlog", linthresh=0.1); ax.set_xlim(0, 32)
    ax.axvline(30, color=INK2, lw=1, ls=(0, (3, 3)))
    ax.set_ylim(0, 1.04)
    ax.set_xlabel("planner time t (s)"); ax.set_ylabel("P(not yet solved by t)")
    ax.legend(frameon=False, fontsize=10.5, loc="lower left", bbox_to_anchor=(0.0, 1.0))
    ax.grid(color=GRID, lw=0.6); ax.set_axisbelow(True)
    save(fig, "survival_curve.pdf"); plt.close(fig)
    return {"assembly": g["aid"], "state": g["skey"], "easy_part": g["present"][i_easy], "hard_part": g["present"][i_hard],
            "p": [float(p[i_easy]), float(p[i_hard])], "c": [float(c[i_easy]), float(c[i_hard])]}


def live_totals():
    att = {}
    for l in open(os.path.join(ROOT, "experiments/2026-11-24_final_eval_live/results.jsonl")):
        r = json.loads(l)
        k = (r["assembly_id"], r["method"])
        if k not in att or (att[k].get("confounded") and not r.get("confounded")):
            att[k] = r
    per = defaultdict(lambda: defaultdict(list))
    for (aid, m), r in att.items():
        pol = ("@b" + m.split("@b")[1]) if "@b" in m else ""
        per[m.split("@b")[0].split("#s")[0] + pol][aid].append(float(r["planner_s"]))

    def tot_ci(m):
        v = np.array([np.mean(x) for x in per[m].values()])
        idx = np.random.default_rng(0).integers(0, len(v), (10000, len(v)))
        bs = v[idx].sum(1)
        return v.sum(), np.percentile(bs, 2.5), np.percentile(bs, 97.5)
    return tot_ci


def totals(plt):
    R = json.load(open(os.path.join(ROOT, "experiments/2026-11-25_final_eval_replay/results.json")))["configs"]["main"]["all"]
    tot_ci = live_totals()
    order = ["random", "asap_zs", "asap_retrained", "fewest_contacts", "gnn_bce", "gnn_survival"]
    fig, axes = plt.subplots(1, 2, figsize=(8.2, 3.3), sharey=True)
    for ax, src, title in ((axes[0], {m: tuple(R[m]["total"]) for m in order}, "Replay (logged queries)"),
                           (axes[1], {m: tot_ci(m) for m in order}, "Live (fresh CMG-RRT queries)")):
        y = np.arange(len(order))
        v = np.array([src[m][0] for m in order]) / 1000
        lo = v - np.array([src[m][1] for m in order]) / 1000
        hi = np.array([src[m][2] for m in order]) / 1000 - v
        ax.barh(y, v, height=0.66, color=[color(m) for m in order], edgecolor="white", linewidth=2)
        ax.errorbar(v, y, xerr=[lo, hi], fmt="none", ecolor=INK2, elinewidth=1, capsize=2.5)
        ax.axvline(src["fewest_contacts"][0] / 1000, color=INK2, lw=1, ls=(0, (3, 3)))
        for yi, vi in zip(y, v):
            ax.text(0.15, yi, f"{vi * 1000:,.0f} s", va="center", ha="left", fontsize=10,
                    color="white")
        ax.set_yticks(y); ax.set_yticklabels([NAMES[m] for m in order])
        ax.invert_yaxis(); ax.set_xlabel("total planner time on test (1000 s)")
        ax.set_title(title)
        ax.grid(axis="x", color=GRID, lw=0.6); ax.set_axisbelow(True)
    save(fig, "totals.pdf"); plt.close(fig)


def forest(plt):
    P = {(p["a"], p["b"]): p for p in json.load(open(os.path.join(
        ROOT, "experiments/2026-11-25_final_eval_replay/results.json")))["configs"]["main"]["paired"]}
    rows = [(("gnn_survival", "random"), "vs random"),
            (("gnn_survival", "asap_zs"), "vs ASAP zero-shot"),
            (("gnn_survival", "asap_retrained"), "vs ASAP retrained"),
            (("gnn_survival", "gnn_bce"), "vs same GNN, BCE head (cost-blind)"),
            (("gnn_survival", "mlp_survival"), "vs MLP (no message passing)"),
            (("gnn_survival", "pn_gnn_survival"), "vs + PointNet features"),
            (("gnn_survival", "gnn_survival_tail"), "vs + tail-aware loss"),
            (("gnn_survival", "fewest_contacts"), "vs fewest contacts (registered)")]
    fig, ax = plt.subplots(figsize=(6.6, 3.9))
    for i, (k, lab) in enumerate(rows):
        p = P[k]
        lo, hi = p["ratio_ci"]
        sig = hi < 1 and p["p_holm"] < 0.05
        col = BLUE if sig else GRAY
        ax.plot([lo, hi], [i, i], color=col, lw=3, solid_capstyle="round")
        ax.plot(p["ratio"], i, "o", color=col, ms=9, mec="white", mew=1.5)
        ax.text(1.6, i, f"{p['ratio']:.2f}  [{lo:.2f}, {hi:.2f}]", va="center", fontsize=11, color=INK)
    ax.axvline(1, color=INK2, lw=1, ls=(0, (3, 3)))
    ax.set_yticks(range(len(rows))); ax.set_yticklabels([r[1] for r in rows])
    ax.invert_yaxis(); ax.set_xlim(0.25, 2.5); ax.set_xticks([0.5, 1, 1.5])
    ax.set_xlabel("ratio of totals (< 1: GNN-Surv cheaper)")
    ax.grid(axis="x", color=GRID, lw=0.6); ax.set_axisbelow(True)
    save(fig, "forest.pdf"); plt.close(fig)


def failure(plt):
    F = json.load(open(os.path.join(ROOT, "experiments/2026-11-25_final_failure_analysis/failure_analysis.json")))
    W = F["worse"]
    tf = [r for r in W if r["cause"].startswith("timeout")]
    sl = [r for r in W if not r["cause"].startswith("timeout")]
    fig, ax = plt.subplots(figsize=(4.4, 3.8))
    ax.scatter([r["fewest"] for r in sl], [r["gnn"] for r in sl], s=22, color=LGRAY, edgecolor="white", lw=0.6,
               label=f"slower first success ({len(sl)} states)")
    ax.scatter([r["fewest"] for r in tf], [r["gnn"] for r in tf], s=34, color=BLUE, edgecolor="white", lw=0.6,
               label=f"timeout queried first ({len(tf)} states)")
    mx = max(max(r["gnn"] for r in W), max(r["fewest"] for r in W)) * 1.05
    ax.plot([0.01, mx], [0.01, mx], color=INK2, lw=1, ls=(0, (3, 3)))
    ax.set_xscale("symlog", linthresh=0.1); ax.set_yscale("symlog", linthresh=0.1)
    ax.set_xlabel("fewest contacts: state cost (s)"); ax.set_ylabel("GNN-Surv: state cost (s)")
    ax.legend(frameon=False, fontsize=10.5, loc="lower right")
    save(fig, "failure.pdf"); plt.close(fig)


def dispatch(plt):
    p = os.path.join(ROOT, "experiments/2026-11-27_audit_policies_test/results.json")
    if not os.path.exists(p):
        return
    T = json.load(open(p))["totals"]["all"]
    meths = [("random", "random"), ("fewest_contacts", "fewest contacts"), ("gnn_survival", "GNN-Surv (ours)")]
    pols = [("perquery", "per query (registered)", LGRAY),
            ("perquery_b3", "3 s first pass", "#9cc3ee"), ("pullfirst", "pull-check all first", BLUE)]
    fig, ax = plt.subplots(figsize=(6.0, 4.0))
    w = 0.26
    for j, (pk, plab, col) in enumerate(pols):
        xs = np.arange(len(meths)) + (j - 1) * w
        vals = [T[f"{m}/{pk}"] for m, _ in meths]
        v = np.array([x[0] for x in vals]) / 1000
        ax.bar(xs, v, width=w - 0.02, color=col, label=plab, edgecolor="white", linewidth=1.5)
        ax.errorbar(xs, v, yerr=[v - np.array([x[1] for x in vals]) / 1000, np.array([x[2] for x in vals]) / 1000 - v],
                    fmt="none", ecolor=INK2, elinewidth=1, capsize=2.5)
        top = np.array([x[2] for x in vals]) / 1000
        for x, vi, tp in zip(xs, v, top):
            ax.text(x, tp + 0.4, f"{vi * 1000:,.0f}", ha="center", va="bottom", fontsize=10, color=INK, rotation=90)
    ax.set_xticks(range(len(meths))); ax.set_xticklabels([m[1] for m in meths])
    ax.set_ylabel("test replay total (1000 s)"); ax.set_ylim(0, 31)
    ax.legend(frameon=False, fontsize=11, loc="upper right", handlelength=1)
    ax.grid(axis="y", color=GRID, lw=0.6); ax.set_axisbelow(True)
    save(fig, "dispatch.pdf"); plt.close(fig)


def retest(plt):
    rows = []
    for sp in ("val", "test"):
        p = os.path.join(ROOT, f"experiments/2026-11-27_audit_retest_{sp}/summary.json")
        if os.path.exists(p):
            rows.append((sp, json.load(open(p))))
    if not rows:
        return
    groups = [("hi_p_unsolved", "logged timeout,\nmodel p ≥ 0.9"), ("lo_p_unsolved", "logged timeout,\nmodel p < 0.5"),
              ("solved", "logged CMG-RRT\nsuccess")]
    fig, ax = plt.subplots(figsize=(5.8, 3.8))
    w = 0.36
    for j, (sp, S) in enumerate(rows):
        xs = np.arange(len(groups)) + (j - (len(rows) - 1) / 2) * w
        v = np.array([S[g]["rerun_success_rate"] for g, _ in groups])
        lo = v - np.array([S[g]["ci95"][0] for g, _ in groups])
        hi = np.array([S[g]["ci95"][1] for g, _ in groups]) - v
        ax.bar(xs, v, width=w - 0.03, color=BLUE if sp == "test" else "#9cc3ee", edgecolor="white", linewidth=1.5,
               label=f"{sp} ({', '.join(str(S[g]['n_queries']) for g, _ in groups)} queries)")
        ax.errorbar(xs, v, yerr=[lo, hi], fmt="none", ecolor=INK2, elinewidth=1, capsize=2.5)
        for x, vi in zip(xs, v):
            ax.text(x, vi + 0.03, f"{vi:.0%}", ha="center", fontsize=10.5, color=INK)
    ax.set_xticks(range(len(groups))); ax.set_xticklabels([g[1] for g in groups], fontsize=11)
    ax.set_ylim(0, 1.12); ax.set_ylabel("success rate with new seeds")
    ax.legend(frameon=False, fontsize=10.5, loc="upper left")
    ax.grid(axis="y", color=GRID, lw=0.6); ax.set_axisbelow(True)
    save(fig, "retest.pdf"); plt.close(fig)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    plt = setup()
    info = {"query_times": query_times(plt)}
    shift(plt)
    info["survival_curve"] = survival_curve(plt)
    totals(plt); forest(plt); failure(plt); dispatch(plt); retest(plt)
    json.dump(info, open(os.path.join(OUT, "talk_figures_info.json"), "w"), indent=1)
    print(json.dumps(info, indent=1))
