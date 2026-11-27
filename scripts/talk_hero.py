#!/usr/bin/env python
"""Talk hero image: the curved removal of part 7 from test assembly 01310 (last state, parts 5 and 7), drawn from the
logged CMG-RRT path of the demo re-run (experiments/2026-11-26_demo_01310, GNN-Surv seed 101). Full-resolution meshes
with simple Lambert shading; the moving part is drawn at a few poses along the logged path (the final straight edge to
the far goal is left out). Writes talk/figures/hero.pdf (mesh layer rasterized at 220 dpi to keep the PDF small)."""
import json
import os
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
RUN = os.path.join(ROOT, "experiments/2026-11-26_demo_01310")


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    from taucgl_rrt.cspace import SE3
    from disasm.oracle.cmgrrt import load_assembly
    r = [json.loads(l) for l in open(os.path.join(RUN, "results.jsonl"))]
    r = [x for x in r if x["assembly_id"] == "01310" and x["method"] == "gnn_survival#s101"][0]
    st = r["states"][-1]
    q = st["queries"][0]
    path = json.load(open(os.path.join(ROOT, q["path_file"])))["path"]
    tree = [np.asarray(p) for p in path[:-1]]
    rot = []
    for p in tree:
        w = abs(p[3]); rot.append(np.degrees(2 * np.arccos(min(1.0, w))))
    rot = np.array(rot)
    k_max = int(np.argmax(rot))
    idx = sorted(set([0, k_max // 2, k_max, (k_max + len(tree) - 1) // 2, len(tree) - 1]))
    asm = load_assembly(os.path.join(ROOT, "data/raw/multi_assembly/multi_assembly/01310"))
    light = np.array([0.4, -0.5, 0.75]); light /= np.linalg.norm(light)

    def shade(V, F, base, alpha):
        n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
        lam = 0.45 + 0.55 * np.abs(n @ light)
        c = np.clip(np.outer(lam, base), 0, 1)
        return np.concatenate([c, np.full((len(F), 1), alpha)], 1)

    def render(ax, parts, elev=24, azim=-58, pad=0.52):
        """parts: list of (V, F, rgb). One collection, so faces of all parts are depth-sorted together."""
        polys, cols, allV = [], [], []
        for V, F, base in parts:
            polys.append(V[F]); cols.append(shade(V, F, np.asarray(base), 1.0)); allV.append(V)
        ax.add_collection3d(Poly3DCollection(np.concatenate(polys), facecolors=np.concatenate(cols), edgecolor="none",
                                             rasterized=True))
        P = np.concatenate(allV)
        c0, span = (P.min(0) + P.max(0)) / 2, (P.max(0) - P.min(0)).max()
        rr = span * pad
        ax.set_xlim(c0[0] - rr, c0[0] + rr); ax.set_ylim(c0[1] - rr, c0[1] + rr); ax.set_zlim(c0[2] - rr, c0[2] + rr)
        ax.set_axis_off(); ax.view_init(elev=elev, azim=azim); ax.set_box_aspect((1, 1, 1))

    BLUE, GRAYS = (0.165, 0.471, 0.839), [(0.80, 0.79, 0.76), (0.66, 0.65, 0.62), (0.74, 0.73, 0.70), (0.58, 0.57, 0.55)]
    # hero: the assembled product, part 7 (the one that needs the curved planner) in blue
    fig = plt.figure(figsize=(6.0, 5.2))
    ax = fig.add_subplot(111, projection="3d")
    parts = []
    for i, pid in enumerate(asm.part_ids):
        m = asm.meshes[pid]
        parts.append((np.asarray(m.vertices), np.asarray(m.faces), BLUE if pid == 7 else GRAYS[i % len(GRAYS)]))
    render(ax, parts, pad=0.5)
    fig.subplots_adjust(0, 0, 1, 1)
    fig.savefig(os.path.join(ROOT, "talk/figures/hero.pdf"), dpi=220, transparent=True)
    fig.savefig(os.path.join(ROOT, "talk/figures/hero.png"), dpi=80, facecolor="white")
    plt.close(fig)
    # demo strip: last state (parts 5 and 7), part 7 at three poses along its logged CMG-RRT path
    sel = [0, k_max // 2, k_max]
    fig = plt.figure(figsize=(9.6, 3.3))
    m5 = asm.meshes[5]
    for j, k in enumerate(sel):
        ax = fig.add_subplot(1, 3, j + 1, projection="3d")
        M = SE3(*tree[k]).to_matrix()
        V7 = np.asarray(asm.meshes[7].vertices) @ M[:3, :3].T + M[:3, 3]
        render(ax, [(np.asarray(m5.vertices), np.asarray(m5.faces), GRAYS[1]), (V7, np.asarray(asm.meshes[7].faces), BLUE)],
               pad=0.40)
        ax.set_title(f"rotation {rot[k]:.0f}°", fontsize=13, color="#1d1d1b", y=0.98)
    fig.subplots_adjust(0, 0, 1, 0.93, wspace=0.0)
    fig.savefig(os.path.join(ROOT, "talk/figures/demo_strip.pdf"), dpi=200, transparent=True)
    fig.savefig(os.path.join(ROOT, "talk/figures/demo_strip.png"), dpi=70, facecolor="white")
    print({"poses": sel, "n_tree": len(tree), "max_rot_deg": float(rot.max()), "rot_at_poses": [float(rot[k]) for k in sel]})


def battery():
    """Procedural battery module bm05 (scripts/make_battery_modules.py): assembled and exploded views."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    from disasm.oracle.cmgrrt import load_assembly
    aid = "bm05"
    asm = load_assembly(os.path.join(ROOT, "data/raw/battery_modules", aid))
    names = json.load(open(os.path.join(ROOT, "data/raw/battery_modules/manifest.json")))["assemblies"][aid]["names"]
    col = {"tray": (0.62, 0.61, 0.58), "holder": (0.80, 0.79, 0.76), "cell": (0.165, 0.471, 0.839),
           "busbar": (0.92, 0.41, 0.20), "cover": (0.86, 0.86, 0.84), "bolt": (0.32, 0.32, 0.30)}
    light = np.array([0.4, -0.5, 0.75]); light /= np.linalg.norm(light)
    lift = {"tray": -0.9, "holder_lo": -0.45, "cell": 0.0, "holder_up": 0.6, "busbar": 1.0, "cover": 1.55, "bolt": 2.2}
    fig = plt.figure(figsize=(9.6, 4.2))
    for j, explode in enumerate((False, True)):
        ax = fig.add_subplot(1, 2, j + 1, projection="3d")
        polys, cols, allV = [], [], []
        for pid, nm in zip(asm.part_ids, names):
            m = asm.meshes[pid]
            if not explode and nm == "cover":
                continue          # left view: lid hidden to show the cells
            kind = nm.split("_")[0]
            V = np.asarray(m.vertices).copy()
            if explode:
                V[:, 2] += lift.get(nm, lift.get(kind, 0.0))
            F = np.asarray(m.faces)
            n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
            n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
            lam = 0.5 + 0.5 * np.abs(n @ light)
            c = np.clip(np.outer(lam, col[kind]), 0, 1)
            polys.append(V[F]); cols.append(np.concatenate([c, np.ones((len(F), 1))], 1)); allV.append(V)
        ax.add_collection3d(Poly3DCollection(np.concatenate(polys), facecolors=np.concatenate(cols), edgecolor="none",
                                             rasterized=True))
        P = np.concatenate(allV)
        c0, span = (P.min(0) + P.max(0)) / 2, (P.max(0) - P.min(0)).max()
        rr = span * 0.5
        ax.set_xlim(c0[0] - rr, c0[0] + rr); ax.set_ylim(c0[1] - rr, c0[1] + rr); ax.set_zlim(c0[2] - rr, c0[2] + rr)
        ax.set_axis_off(); ax.view_init(elev=22, azim=-60); ax.set_box_aspect((1, 1, 1))
        ax.set_title("lid hidden" if not explode else "exploded: tray, holders, cells, bus bars, lid, bolts",
                     fontsize=11, color="#52514e", y=0.95)
    fig.subplots_adjust(0, 0, 1, 1, wspace=0)
    fig.savefig(os.path.join(ROOT, "talk/figures/battery.pdf"), dpi=200, transparent=True)
    fig.savefig(os.path.join(ROOT, "talk/figures/battery.png"), dpi=70, facecolor="white")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "battery":
        battery()
    else:
        main()
