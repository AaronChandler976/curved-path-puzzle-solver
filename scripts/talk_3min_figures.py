#!/usr/bin/env python
"""Illustrations for the 3-minute talk (talk/main_3min.tex). Pure illustrations, no results.

Builds one procedural battery module with build() from scripts/make_battery_modules.py (3 x 2 cells, 2 bolts; not
real product CAD) and renders it with matplotlib, in the shading style of scripts/talk_hero.py:
  talk/figures/partial.png  title slide: semi-exploded, partly disassembled module (removed parts float above
                            their removal paths, the rest stays in place)
  talk/figures/steps_{1,2,3}.png disassembly one part at a time, each by a straight pull: bolts, lid, a bus bar
  talk/figures/blocked.png  a cell whose straight pull is blocked by a bus bar (blocker in orange)
Needs trimesh + manifold3d + matplotlib (e.g. the `battgen` env). Run: python scripts/talk_3min_figures.py
"""
import os
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

BLUE = (0.165, 0.471, 0.839)
ORG = (0.92, 0.41, 0.20)
GRN = "#1BAF7A"
COL = {"tray": (0.62, 0.61, 0.58), "holder": (0.80, 0.79, 0.76), "cell": (0.55, 0.68, 0.84),
       "busbar": (0.70, 0.55, 0.40), "cover": (0.86, 0.86, 0.84), "bolt": (0.32, 0.32, 0.30)}
LIGHT = np.array([0.4, -0.5, 0.75]) / np.linalg.norm([0.4, -0.5, 0.75])


def module():
    from make_battery_modules import build
    parts, names, _ = build(3, 2, 2, np.random.default_rng(3))
    out = []
    for m, nm in zip(parts, names):
        m = m.subdivide_to_size(0.35)   # small faces, so matplotlib's painter sort draws large faces correctly
        out.append((np.asarray(m.vertices, float), np.asarray(m.faces), nm))
    return out


def draw(ax, items, lim, elev=22, azim=-60):
    """items: (V, F, rgb, alpha). One collection so all faces are depth-sorted together."""
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    polys, cols = [], []
    for V, F, rgb, a in items:
        n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
        lam = 0.5 + 0.5 * np.abs(n @ LIGHT)
        c = np.clip(np.outer(lam, rgb), 0, 1)
        polys.append(V[F]); cols.append(np.concatenate([c, np.full((len(F), 1), a)], 1))
    ax.add_collection3d(Poly3DCollection(np.concatenate(polys), facecolors=np.concatenate(cols), edgecolor="none",
                                         antialiased=False, rasterized=True))
    c0, rr = lim
    ax.set_xlim(c0[0] - rr, c0[0] + rr); ax.set_ylim(c0[1] - rr, c0[1] + rr); ax.set_zlim(c0[2] - rr, c0[2] + rr)
    ax.set_axis_off(); ax.view_init(elev=elev, azim=azim); ax.set_box_aspect((1, 1, 1))


def shifted(V, dz=0.0, dx=0.0):
    W = V.copy(); W[:, 2] += dz; W[:, 0] += dx
    return W


def save_cropped(figs, names, out):
    """Render each figure to a transparent PNG and crop all of them to the union of their non-empty areas
    (matplotlib's 3D axes keep a lot of empty margin that bbox_inches cannot remove)."""
    import io
    from PIL import Image
    ims = []
    for f in figs:
        buf = io.BytesIO(); f.savefig(buf, format="png", dpi=260, transparent=True); buf.seek(0)
        ims.append(Image.open(buf).convert("RGBA"))
    boxes = [im.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox() for im in ims]
    box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
    pad = 10
    box = (max(box[0] - pad, 0), max(box[1] - pad, 0), box[2] + pad, box[3] + pad)
    for im, nm in zip(ims, names):
        im.crop(box).save(os.path.join(out, nm))


def kind(nm):
    return nm.split("_")[0]


def arrow(ax, x, y, z0, z1, color, lw=2.5):
    ax.plot([x, x], [y, y], [z0, z1], color=color, lw=lw, zorder=10)
    ax.scatter([x], [y], [z1], marker="^", s=90, color=color, zorder=11, depthshade=False)


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    out = os.path.join(ROOT, "talk/figures")
    parts = module()
    allV = np.concatenate([V for V, _, _ in parts])
    lo, hi = allV.min(0), allV.max(0)
    H = hi[2] - lo[2]
    cells = [i for i, (_, _, nm) in enumerate(parts) if kind(nm) == "cell"]
    buses = [i for i, (_, _, nm) in enumerate(parts) if kind(nm) == "busbar"]

    # ---------------------------------------------------------------- title: partly disassembled, semi-exploded
    W = hi[0] - lo[0]
    lift = {"bolt": 1.75 * H, "cover": 1.2 * H}
    removed_bus = buses[0]
    pulled_cell = cells[0]
    fig = plt.figure(figsize=(6.4, 6.4))
    ax = fig.add_subplot(111, projection="3d")
    items = []
    for i, (V, F, nm) in enumerate(parts):
        k = kind(nm)
        dz = lift.get(k, 0.0)
        dx = -1.15 * W if k in lift else 0.0
        rgb = COL[k]
        if i == removed_bus:
            dz, rgb = 0.85 * H, ORG
        if i == pulled_cell:
            dz, rgb = 0.5 * H, BLUE
        items.append((shifted(V, dz, dx), F, rgb, 1.0))
    c0 = (lo + hi) / 2; c0[0] -= 0.55 * W; c0[2] = lo[2] + 1.2 * H
    draw(ax, items, (c0, 1.35 * H))
    for i in (removed_bus, pulled_cell):
        V = parts[i][0]
        x, y = V[:, 0].mean(), V[:, 1].mean()
        ztop = V[:, 2].max()
        ax.plot([x, x], [y, y], [ztop, ztop + (0.85 if i == removed_bus else 0.5) * H - 0.05 * H],
                ls=(0, (3, 3)), color="#8A8985", lw=1.2)
    fig.subplots_adjust(0, 0, 1, 1)
    save_cropped([fig], ["partial.png"], out)
    plt.close(fig)

    # ---------------------------------------------------------------- steps: one part (or group) at a time
    c0 = (lo + hi) / 2; c0[2] = lo[2] + 1.0 * H
    figs = []
    for s_ in range(3):
        fig = plt.figure(figsize=(4, 4))
        ax = fig.add_subplot(111, projection="3d")
        items = []
        for i, (V, F, nm) in enumerate(parts):
            k = kind(nm)
            if (s_ >= 1 and k == "bolt") or (s_ >= 2 and k == "cover"):
                continue
            moving = (s_ == 0 and k == "bolt") or (s_ == 1 and k == "cover") or (s_ == 2 and i == buses[0])
            items.append((shifted(V, 0.8 * H if moving else 0.0), F, BLUE if moving else COL[k], 1.0))
        draw(ax, items, (c0, 1.1 * H))
        fig.subplots_adjust(0, 0, 1, 1)
        figs.append(fig)
    save_cropped(figs, [f"steps_{j + 1}.png" for j in range(3)], out)
    for f in figs:
        plt.close(f)

    # ---------------------------------------------------------------- blocked: a cell under its bus bar
    fig = plt.figure(figsize=(4.6, 4.6))
    ax = fig.add_subplot(111, projection="3d")
    cell = cells[0]
    Vc = parts[cell][0]
    xc, yc = Vc[:, 0].mean(), Vc[:, 1].mean()
    # bus bar over the cell's row
    bus = min(buses, key=lambda b: abs(parts[b][0][:, 1].mean() - yc))
    items = []
    for i, (V, F, nm) in enumerate(parts):
        k = kind(nm)
        if k in ("bolt", "cover"):
            continue
        rgb = BLUE if i == cell else ORG if i == bus else COL[k]
        items.append((V, F, rgb, 1.0))
    c0 = (lo + hi) / 2; c0[2] = lo[2] + 0.62 * H
    draw(ax, items, (c0, 0.72 * H))
    ztop = parts[bus][0][:, 2].max()
    ax.plot([xc, xc], [yc, yc], [ztop + 0.02 * H, ztop + 0.38 * H], color="#C0392B", lw=2.5)
    ax.text(xc, yc, ztop + 0.45 * H, "x", color="#C0392B", fontsize=26, ha="center", va="center", weight="bold")
    fig.subplots_adjust(0, 0, 1, 1)
    save_cropped([fig], ["blocked.png"], out)
    plt.close(fig)


if __name__ == "__main__":
    main()
