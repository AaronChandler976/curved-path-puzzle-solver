#!/usr/bin/env python
"""Clean 3D CAD illustrations for the 3-minute talk, rendered from real Assemble Them All meshes.

No text in any image. Rendering is a small z-buffered rasterizer in PyTorch (GPU if available): every pixel shows the
nearest face, so nothing shows through. Shading = two-light Lambert + soft ambient on smooth-shaded normals (split at
30 deg creases), with dark outlines at part boundaries, silhouettes and creases. Ghost poses are separate layers
alpha-composited only where they are in front of the opaque layer.

Data used (all logged, nothing simulated):
  - exploded view: removal order and escape vectors from data/labels/pilot_v2 (chosen part per state + its logged
    straight-pull / CMG-RRT escape vector);
  - pull_free: a part whose logged straight pull is FREE in data/labels/pilot_v2 (precheck_free, precheck_vec);
  - pull_blocked / curved_path: assembly 01310, last state of the demo run experiments/2026-11-26_demo_01310
    (parts 5 and 7), the first candidate straight direction of part 7 (cmgrrt.candidate_directions), and the logged
    CMG-RRT path of part 7.

Usage:  python scripts/talk_cad_figures.py gallery            # candidate gallery for the exploded view
        python scripts/talk_cad_figures.py all [--exploded ID] [--free ID:PART]
"""
import argparse
import json
import os
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
RUN = os.path.join(ROOT, "experiments/2026-11-26_demo_01310")
ATA = os.path.join(ROOT, "data/raw/multi_assembly/multi_assembly")
LABELS = os.path.join(ROOT, "data/labels/pilot_v2")
OUT = os.path.join(ROOT, "talk/figures/cad")

BLUE = (0x2A / 255, 0x78 / 255, 0xD6 / 255)
ORANGE = (0xEB / 255, 0x68 / 255, 0x34 / 255)
GREEN = (0x1B / 255, 0xAF / 255, 0x7A / 255)
RED = (0.85, 0.15, 0.15)
WARM = [(0.83, 0.82, 0.79), (0.70, 0.69, 0.66), (0.77, 0.76, 0.73), (0.62, 0.61, 0.59)]
BLUEGRAY = [(0.80, 0.81, 0.82), (0.63, 0.67, 0.71), (0.72, 0.73, 0.73), (0.52, 0.57, 0.62)]

import torch  # noqa: E402

DEV = os.environ.get("CAD_RENDER_DEVICE", "cuda" if torch.cuda.is_available() else "cpu")


# ----------------------------------------------------------------------------------------------------------- camera
class Cam:
    """Orthographic camera looking from direction (elev, azim) degrees, z up."""

    def __init__(self, elev=24, azim=-58):
        e, a = np.radians(elev), np.radians(azim)
        self.fwd = -np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])  # view direction
        up = np.array([0.0, 0.0, 1.0])
        self.right = np.cross(self.fwd, up); self.right /= np.linalg.norm(self.right)
        self.up = np.cross(self.right, self.fwd)
        self.scale, self.off, self.W, self.H = 1.0, np.zeros(2), 1, 1

    def fit(self, P, long_px=2600, pad=0.04):
        x, y = P @ self.right, P @ self.up
        w, h = np.ptp(x), np.ptp(y)
        self.scale = long_px * (1 - 2 * pad) / max(w, h)
        self.W = int(np.ceil(w * self.scale / (1 - 2 * pad))) + 2
        self.H = int(np.ceil(h * self.scale / (1 - 2 * pad))) + 2
        self.off = np.array([self.W / 2 - (x.min() + x.max()) / 2 * self.scale,
                             self.H / 2 + (y.min() + y.max()) / 2 * self.scale])

    def project(self, P):
        P = np.atleast_2d(P)
        return np.stack([P @ self.right * self.scale + self.off[0], -(P @ self.up) * self.scale + self.off[1],
                         P @ self.fwd], 1)


# ------------------------------------------------------------------------------------------------------- rasterizer
def smooth_mesh(m):
    import trimesh
    s = trimesh.graph.smooth_shade(m, angle=np.radians(30))
    return np.asarray(s.vertices, float), np.asarray(s.faces, np.int64), np.asarray(s.vertex_normals, float)


class Item:
    """A mesh instance: vertices (posed), faces, vertex normals (posed), rgb, integer group id (for outlines)."""

    def __init__(self, V, F, N, rgb, gid):
        self.V, self.F, self.N, self.rgb, self.gid = V, F, N, np.asarray(rgb, float), gid


def posed(mesh_s, M, rgb, gid):
    V, F, N = mesh_s
    if M is None:
        return Item(V, F, N, rgb, gid)
    return Item(V @ M[:3, :3].T + M[:3, 3], F, N @ M[:3, :3].T, rgb, gid)


def rasterize(items, cam):
    """Returns dict of per-pixel tensors: rgb (H,W,3), alpha (H,W), depth (H,W), gid (H,W), nrm (H,W,3)."""
    W, H = cam.W, cam.H
    Vs, Fs, Ns, cols, gids, base = [], [], [], [], [], 0
    for it in items:
        Vs.append(cam.project(it.V)); Ns.append(it.N); Fs.append(it.F + base); base += len(it.V)
        cols.append(np.tile(it.rgb, (len(it.F), 1))); gids.append(np.full(len(it.F), it.gid))
    V = torch.tensor(np.concatenate(Vs), dtype=torch.float64, device=DEV)
    F = torch.tensor(np.concatenate(Fs), dtype=torch.long, device=DEV)
    N = torch.tensor(np.concatenate(Ns), dtype=torch.float64, device=DEV)
    C = torch.tensor(np.concatenate(cols), dtype=torch.float64, device=DEV)
    G = torch.tensor(np.concatenate(gids), dtype=torch.long, device=DEV)
    zmin, zmax = V[:, 2].min(), V[:, 2].max()
    zn = (V[:, 2] - zmin) / (zmax - zmin + 1e-12)
    T = V[F]                                   # M,3,3 (x,y,z)
    x0 = torch.floor(T[..., 0].min(1).values).clamp(0, W - 1).long()
    x1 = torch.floor(T[..., 0].max(1).values).clamp(0, W - 1).long()
    y0 = torch.floor(T[..., 1].min(1).values).clamp(0, H - 1).long()
    y1 = torch.floor(T[..., 1].max(1).values).clamp(0, H - 1).long()
    bw, bh = x1 - x0 + 1, y1 - y0 + 1
    area = bw * bh
    order = torch.argsort(area)
    EMPTY = torch.iinfo(torch.long).max
    buf = torch.full((H * W,), EMPTY, dtype=torch.long, device=DEV)
    ZQ = 2 ** 30
    budget = 2e6
    i, M = 0, len(order)
    area_c = area[order].cpu().numpy()
    if os.environ.get("CAD_DEBUG"):
        print("faces", M, "max bbox area", area_c.max(), "W,H", W, H, "free GB", torch.cuda.mem_get_info()[0] / 1e9 if DEV == "cuda" else 0)
    while i < M:
        a = max(int(area_c[i]), 1)
        j = min(M, i + max(1, int(budget // a)))
        # all faces in [i, j) have area <= area_c[j-1]; shrink j until count*maxarea fits
        while j - i > 1 and (j - i) * area_c[j - 1] > budget:
            j = i + max(1, (j - i) // 2)
        idx = order[i:j]
        sw, sh = int(bw[idx].max()), int(bh[idx].max())
        while j - i > 1 and (j - i) * sw * sh > budget:   # the grid is (max w) x (max h), not max area
            j = i + max(1, (j - i) // 2)
            idx = order[i:j]
            sw, sh = int(bw[idx].max()), int(bh[idx].max())
        oy, ox = torch.meshgrid(torch.arange(sh, device=DEV), torch.arange(sw, device=DEV), indexing="ij")
        px = x0[idx, None] + ox.reshape(1, -1)
        py = y0[idx, None] + oy.reshape(1, -1)
        valid = (px <= x1[idx, None]) & (py <= y1[idx, None])
        t = T[idx]
        cx, cy = px.double() + 0.5, py.double() + 0.5
        ax, ay, bx, by, qx, qy = (t[:, 0, 0:1], t[:, 0, 1:2], t[:, 1, 0:1], t[:, 1, 1:2], t[:, 2, 0:1], t[:, 2, 1:2])
        den = (by - qy) * (ax - qx) + (qx - bx) * (ay - qy)
        ok = den.abs() > 1e-12
        den = torch.where(ok, den, torch.ones_like(den))
        l0 = ((by - qy) * (cx - qx) + (qx - bx) * (cy - qy)) / den
        l1 = ((qy - ay) * (cx - qx) + (ax - qx) * (cy - qy)) / den
        l2 = 1 - l0 - l1
        ins = valid & ok & (l0 >= -1e-9) & (l1 >= -1e-9) & (l2 >= -1e-9)
        f = F[idx]
        z = l0 * zn[f[:, 0:1]] + l1 * zn[f[:, 1:2]] + l2 * zn[f[:, 2:3]]
        key = (z.clamp(0, 1) * ZQ).long() * (2 ** 32) + idx[:, None]
        sel = ins.nonzero(as_tuple=True)
        buf.scatter_reduce_(0, (py[sel] * W + px[sel]), key[sel], reduce="amin")
        i = j
        if DEV == "cuda" and torch.cuda.memory_reserved() > 4e9:
            torch.cuda.empty_cache()
    hit = buf != EMPTY
    _BUF[0] = buf
    del buf
    pix = hit.nonzero(as_tuple=True)[0]
    nrm = torch.zeros((H * W, 3), dtype=torch.float32, device=DEV)
    depth = torch.full((H * W,), float("inf"), dtype=torch.float64, device=DEV)
    fid = torch.zeros(H * W, dtype=torch.long, device=DEV)
    fwd = torch.tensor(cam.fwd, device=DEV, dtype=torch.float64)
    CH = 1_000_000

    _rest_per_pixel(pix, W, T, F, N, zn, zmin, zmax, fwd, nrm, depth, fid, CH, _BUF[0])
    G2 = torch.full((H * W,), -1, dtype=torch.long, device=DEV)
    G2[pix] = G[fid[pix]]
    col = torch.zeros((H * W, 3), dtype=torch.float32, device=DEV)
    col[pix] = C[fid[pix]].float()
    out = {"hit": hit.reshape(H, W), "fid": fid.reshape(H, W), "col": col.reshape(H, W, 3), "gid": G2.reshape(H, W),
           "nrm": nrm.reshape(H, W, 3), "depth": depth.reshape(H, W)}
    _BUF[0] = None
    if DEV == "cuda":
        torch.cuda.empty_cache()   # the NVIDIA driver/NVML mismatch on this machine makes allocator retries assert
    return out


_BUF = [None]


def _rest_per_pixel(pix, W, T, F, N, zn, zmin, zmax, fwd, nrm, depth, fid, CH, buf):
    """Per hit pixel (in chunks): winning face, barycentrics, smooth normal, depth."""
    for s in range(0, len(pix), CH):
        p = pix[s:s + CH]
        fi = buf[p] % (2 ** 32)
        fid[p] = fi
        cx, cy = (p % W).double() + 0.5, (p // W).double() + 0.5
        t = T[fi]
        ax, ay, bx, by, qx, qy = t[:, 0, 0], t[:, 0, 1], t[:, 1, 0], t[:, 1, 1], t[:, 2, 0], t[:, 2, 1]
        den = (by - qy) * (ax - qx) + (qx - bx) * (ay - qy)
        den = torch.where(den.abs() > 1e-12, den, torch.ones_like(den))
        l0 = (((by - qy) * (cx - qx) + (qx - bx) * (cy - qy)) / den).clamp(0, 1)
        l1 = (((qy - ay) * (cx - qx) + (ax - qx) * (cy - qy)) / den).clamp(0, 1)
        l2 = (1 - l0 - l1).clamp(0, 1)
        f = F[fi]
        n = l0[:, None] * N[f[:, 0]] + l1[:, None] * N[f[:, 1]] + l2[:, None] * N[f[:, 2]]
        n = n / (n.norm(dim=1, keepdim=True) + 1e-12)
        n = torch.where((n @ fwd)[:, None] > 0, -n, n)       # face the camera
        nrm[p] = n.float()
        depth[p] = (l0 * zn[f[:, 0]] + l1 * zn[f[:, 1]] + l2 * zn[f[:, 2]]) * (zmax - zmin) + zmin


def shade(r, cam, outline=True, edge_px=3, crease_deg=35.0):
    """rgb in [0,1] (H,W,3) and alpha (H,W)."""
    n = r["nrm"]
    toW = lambda v: torch.tensor(v / np.linalg.norm(v), device=DEV, dtype=torch.float32)  # noqa: E731
    key = toW(-cam.fwd * 0.9 + cam.up * 0.9 + cam.right * -0.45)
    fill = toW(-cam.fwd * 1.0 + cam.right * 0.8 - cam.up * 0.2)
    lam = 0.40 + 0.50 * (n @ key).clamp(min=0) + 0.18 * (n @ fill).clamp(min=0)
    view = toW(-cam.fwd)
    h = toW(-cam.fwd + (-cam.fwd * 0.9 + cam.up * 0.9 + cam.right * -0.45) / np.linalg.norm(
        -cam.fwd * 0.9 + cam.up * 0.9 + cam.right * -0.45))
    spec = (n @ h).clamp(min=0) ** 40 * 0.18
    rgb = (r["col"] * lam[..., None] + spec[..., None]).clamp(0, 1)
    del view
    alpha = r["hit"].float()
    if outline:
        g, d, nn = r["gid"], r["depth"], n
        dfin = torch.where(torch.isfinite(d), d, torch.full_like(d, 1e9))
        edge = torch.zeros_like(alpha, dtype=torch.bool)
        span = float(cam.scale)
        cosc = np.cos(np.radians(crease_deg))
        for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
            g2 = torch.roll(g, (dy, dx), (0, 1))
            d2 = torch.roll(dfin, (dy, dx), (0, 1))
            n2 = torch.roll(nn, (dy, dx), (0, 1))
            both = (g >= 0) & (g2 >= 0)
            e = (g != g2) | (both & ((dfin - d2).abs() * span > 6.0)) | (both & ((nn * n2).sum(-1) < cosc))
            edge |= e
        # thicken
        k = edge_px
        ed = torch.nn.functional.max_pool2d(edge.float()[None, None], 2 * (k // 2) + 1, 1, k // 2)[0, 0] > 0
        ink = torch.tensor((0.22, 0.22, 0.24), device=DEV, dtype=torch.float32)
        on_obj = ed & r["hit"]
        # edges darken the shaded color (keeps hue) instead of pure black
        rgb = torch.where(on_obj[..., None], rgb * 0.35 + ink * 0.25, rgb)
        # silhouette ring outside the object
        out_ring = ed & ~r["hit"]
        rgb = torch.where(out_ring[..., None], ink.expand_as(rgb), rgb)
        alpha = torch.where(out_ring, torch.ones_like(alpha), alpha)
    return rgb, alpha


def render_layers(cam, opaque, ghosts=(), ghost_alpha=0.35):
    """opaque: list of Item; ghosts: list of lists of Item (each list one layer, composited in given order, back first).
    Returns float RGBA numpy (H,W,4) and the opaque depth buffer."""
    r = rasterize(opaque, cam)
    rgb, a = shade(r, cam)
    depth = torch.where(r["hit"], r["depth"], torch.full_like(r["depth"], float("inf")))
    for g in ghosts:
        layer, ga = g[0], g[1]
        hidden_a = g[2] if len(g) > 2 else 0.0
        rg = rasterize(layer, cam)
        grgb, galpha = shade(rg, cam, edge_px=2)
        gd = torch.where(rg["hit"], rg["depth"], torch.full_like(rg["depth"], -float("inf")))
        # visible where in front of opaque geometry; outline ring (galpha=1, no hit) only over empty background
        front = (rg["hit"] & (gd < depth)) | ((galpha > 0) & ~rg["hit"] & ~r["hit"])
        behind = rg["hit"] & ~(gd < depth)
        aa = ga * front.float() + hidden_a * behind.float()
        del rg
        rgb = rgb * (1 - aa[..., None]) + grgb * aa[..., None]
        a = a + aa * (1 - a)
    out = torch.cat([rgb, a[..., None]], -1).cpu().numpy(), depth.cpu().numpy()
    if DEV == "cuda":
        torch.cuda.empty_cache()
    return out


# --------------------------------------------------------------------------------------------------------- overlays
def to_image(rgba):
    from PIL import Image
    return Image.fromarray((np.clip(rgba, 0, 1) * 255).astype(np.uint8), "RGBA")


def draw_arrow(img, pts2d, rgb, width, head=None, dashed=False):
    """Thick polyline with a triangular arrowhead at the end (pts2d: (k,2) pixels)."""
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    col = tuple(int(c * 255) for c in rgb) + (255,)
    P = np.asarray(pts2d, float)
    head = head or width * 3.2
    if head > 0:
        # stop the line under the head
        tip, k = P[-1], len(P) - 1
        while k > 0 and np.linalg.norm(P[k - 1] - tip) < head * 0.9:
            k -= 1
        dirv = tip - P[max(k - 1, 0)] if k > 0 else tip - P[0]
        dirv /= np.linalg.norm(dirv) + 1e-9
        base = tip - dirv * head
        P = np.vstack([P[:k], base])
    if dashed:
        seg, gap = width * 3, width * 2.2
        L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        s = 0.0
        while s < L[-1]:
            e = min(s + seg, L[-1])
            q = [np.array([np.interp(u, L, P[:, 0]), np.interp(u, L, P[:, 1])]) for u in np.linspace(s, e, 6)]
            d.line([tuple(p) for p in q], fill=col, width=int(width), joint="curve")
            s = e + gap
    else:
        d.line([tuple(p) for p in P], fill=col, width=int(width), joint="curve")
        for p in (P[0],):
            r = width / 2
            d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=col)
    if head > 0:
        nrm = np.array([-dirv[1], dirv[0]])
        tri = [tuple(tip), tuple(base + nrm * head * 0.62), tuple(base - nrm * head * 0.62)]
        d.polygon(tri, fill=col)


def draw_x(img, c, size, width, rgb):
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    col = tuple(int(v * 255) for v in rgb) + (255,)
    s = size / 2
    w = int(width)
    # white halo for contrast
    for (a, b) in (((-s, -s), (s, s)), ((-s, s), (s, -s))):
        d.line([(c[0] + a[0], c[1] + a[1]), (c[0] + b[0], c[1] + b[1])], fill=(255, 255, 255, 255), width=w + 10)
    for (a, b) in (((-s, -s), (s, s)), ((-s, s), (s, -s))):
        d.line([(c[0] + a[0], c[1] + a[1]), (c[0] + b[0], c[1] + b[1])], fill=col, width=w)


def finish(img, path, long_side=1800, pad=10):
    """Crop to content (alpha>0) + pad, resize so the long side is long_side, save transparent PNG."""
    from PIL import Image
    a = np.asarray(img)[..., 3]
    ys, xs = np.nonzero(a > 3)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    img = img.crop((x0, y0, x1, y1))
    s = (long_side - 2 * pad) / max(img.size)
    img = img.resize((max(1, round(img.size[0] * s)), max(1, round(img.size[1] * s))), Image.LANCZOS)
    out = Image.new("RGBA", (img.size[0] + 2 * pad, img.size[1] + 2 * pad), (0, 0, 0, 0))
    out.paste(img, (pad, pad))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    out.save(path)
    return out


def preview(path, bg=(255, 255, 255)):
    """White-background copy for looking at (scratch)."""
    from PIL import Image
    im = Image.open(path)
    b = Image.new("RGBA", im.size, bg + (255,))
    b.alpha_composite(im)
    return b.convert("RGB")


# ------------------------------------------------------------------------------------------------------------- data
def load(aid):
    from disasm.oracle.cmgrrt import load_assembly
    return load_assembly(os.path.join(ATA, aid))


def label_rows(aid):
    rows = []
    with open(os.path.join(LABELS, "labels.jsonl")) as fh:
        for l in fh:
            if f'"assembly_id": "{aid}"' in l:
                rows.append(json.loads(l))
    return rows


def removal_sequence(aid):
    """Logged pilot_v2 disassembly: [(part, escape_vec)] in removal order (chosen part per state)."""
    states = []
    with open(os.path.join(LABELS, "states.jsonl")) as fh:
        for l in fh:
            if f'"assembly_id": "{aid}"' in l:
                states.append(json.loads(l))
    states.sort(key=lambda s: s["depth"])
    lab = {}
    for r in label_rows(aid):
        if r.get("label_attempt", r["attempt"]) == r["attempt"] or (r["state_key"], r["part_id"]) not in lab:
            lab[(r["state_key"], r["part_id"])] = r
    seq = []
    for s in states:
        r = lab.get((s["state_key"], s["chosen"]))
        v = r.get("precheck_vec") if r and r.get("precheck_free") else (r or {}).get("escape_vec")
        seq.append((s["chosen"], None if v is None else np.asarray(v, float)))
    return seq


# ---------------------------------------------------------------------------------------------------------- figures
def exploded_items(asm, seq, gap=0.45, palette=BLUEGRAY, hl=None):
    """Each removed part moves along its logged escape vector; earlier-removed parts move farther (they travel past
    the ones removed after them). The last remaining part stays put."""
    n = len(asm.part_ids)
    order = [p for p, _ in seq]
    last = [p for p in asm.part_ids if p not in order]
    items, guides = [], []
    diag = asm.bbox_diag
    # cumulative offset: part removed at step j moves along its own escape vector by gap*diag*(n-1-j)/(n-1) + base
    vols = {p: asm.meshes[p].bounding_box.volume for p in asm.part_ids}
    if hl is None:  # highlight a mid-sized removed part
        cand = sorted(order, key=lambda p: vols[p])
        hl = cand[len(cand) * 2 // 3] if cand else asm.part_ids[0]
    for j, (p, v) in enumerate(seq):
        if v is None or np.linalg.norm(v) < 1e-9:
            v = asm.centroid(p) - np.mean([asm.centroid(q) for q in asm.part_ids], 0)
        v = v / (np.linalg.norm(v) + 1e-12)
        d = gap * diag * (0.35 + 0.65 * (n - 1 - j) / max(n - 1, 1))
        M = np.eye(4); M[:3, 3] = v * d
        rgb = BLUE if p == hl else palette[j % len(palette)]
        items.append(posed(smooth_mesh(asm.meshes[p]), M, rgb, gid=p))
        c = asm.centroid(p)
        guides.append((c, c + v * d))
    for p in last:
        items.append(posed(smooth_mesh(asm.meshes[p]), None, palette[(n - 1) % len(palette)], gid=p))
    return items, guides, hl


def best_view(items, cams):
    """Pick the camera with the largest visible-area spread (each part visible)."""
    best, bs = None, -1
    for cam in cams:
        P = np.concatenate([it.V for it in items])
        cam.fit(P, long_px=500)
        r = rasterize(items, cam)
        g = r["gid"].cpu().numpy()
        vis = [np.sum(g == it.gid) for it in items]
        score = min(vis) / (max(vis) + 1) + 0.002 * np.sum(np.asarray(vis) > 0)
        if score > bs:
            best, bs = cam, score
    return best


def fig_exploded(aid, path, gap=0.45, elev=None, azim=None, long_px=2600, guides_on=True):
    asm = load(aid)
    seq = removal_sequence(aid)
    items, guides, hl = exploded_items(asm, seq, gap=gap)
    if elev is None:
        cams = [Cam(e, a) for e in (20, 32) for a in (-60, -30, 30, 60, 120, 150, -120, -150)]
        cam = best_view(items, cams)
    else:
        cam = Cam(elev, azim)
    P = np.concatenate([it.V for it in items])
    cam.fit(P, long_px=long_px)
    rgba, depth = render_layers(cam, items)
    img = to_image(rgba)
    if guides_on:
        from PIL import Image
        lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        for a, b in guides:
            if np.linalg.norm(b - a) < 1e-6:
                continue
            q = cam.project(np.stack([a, b]))
            draw_arrow(lay, q[:, :2], (0.55, 0.55, 0.57), width=max(3, long_px // 700), head=0, dashed=True)
        # guides sit behind parts: composite only over background
        la = np.asarray(lay).astype(float)
        base = np.asarray(img).astype(float)
        m = (base[..., 3:4] < 10) * (la[..., 3:4] / 255) * 0.85
        base[..., :3] = base[..., :3] * (1 - m) + la[..., :3] * m
        base[..., 3:4] = np.maximum(base[..., 3:4], m * 255)
        img = Image.fromarray(base.astype(np.uint8), "RGBA")
    finish(img, path)
    return {"assembly": aid, "highlight_part": int(hl), "elev": float(np.degrees(np.arcsin(-cam.fwd[2]))),
            "n_parts": len(asm.part_ids), "sequence": [int(p) for p, _ in seq]}


def fig_free(aid, part, path, elev=24, azim=-58, travel=0.4, arrow_offset=0.0,
             ghost_spec=((0.0, 0.40, 0.30), (0.5, 0.35, 0.0))):
    """Assembled product; ``part`` slid out along its logged free straight-pull direction (pilot_v2)."""
    asm = load(aid)
    full = "-".join(str(p) for p in sorted(asm.part_ids))
    rows = [r for r in label_rows(aid) if r["state_key"] == full and r["part_id"] == part and r.get("precheck_free")]
    if not rows:
        raise SystemExit(f"no free straight pull logged for {aid} part {part} in the full assembly")
    v = np.asarray(rows[0]["precheck_vec"], float); v /= np.linalg.norm(v)
    D = travel * asm.bbox_diag
    others = []
    for i, p in enumerate(asm.part_ids):
        if p != part:
            others.append(posed(smooth_mesh(asm.meshes[p]), None, WARM[i % len(WARM)], gid=p))
    ms = smooth_mesh(asm.meshes[part])
    M = np.eye(4); M[:3, 3] = v * D
    final = posed(ms, M, BLUE, gid=1000)
    ghosts = []
    for k, (f, ga, ha) in enumerate(ghost_spec):
        Mk = np.eye(4); Mk[:3, 3] = v * D * f
        ghosts.append(([posed(ms, Mk, BLUE, gid=1001 + k)], ga, ha))
    cam = Cam(elev, azim)
    P = np.concatenate([it.V for it in others + [final]] + [ms[0]])
    cam.fit(P)
    rgba, _ = render_layers(cam, others + [final], ghosts)
    img = to_image(rgba)
    c0 = asm.centroid(part)
    q = cam.project(np.stack([c0, c0 + v * D]))[:, :2]
    u = (q[1] - q[0]) / (np.linalg.norm(q[1] - q[0]) + 1e-9)
    nrm = np.array([u[1], -u[0]])
    if nrm[1] > 0:                      # put the arrow on the upper side of the motion
        nrm = -nrm
    off = nrm * cam.W * arrow_offset
    a2, b2 = q[0] + off, q[1] + u * cam.W * 0.02 + off
    _overlay_arrow(img, np.stack([a2, b2]), GREEN, width=max(12, cam.W // 95))
    finish(img, path)
    return {"assembly": aid, "part": part, "precheck_vec": v.tolist(), "precheck_dir": rows[0].get("precheck_dir"),
            "label_row_state": full}


def _overlay_arrow(img, pts, rgb, width, head=None):
    from PIL import Image
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    # white halo underneath for contrast on gray parts
    draw_arrow(lay, pts, (1, 1, 1), width=width + 8, head=(head or width * 3.2) + 7)
    draw_arrow(lay, pts, rgb, width=width, head=head)
    img.alpha_composite(lay)


def demo_last_state():
    from taucgl_rrt.cspace import SE3
    r = [json.loads(l) for l in open(os.path.join(RUN, "results.jsonl"))]
    r = [x for x in r if x["assembly_id"] == "01310" and x["method"] == "gnn_survival#s101"][0]
    st = r["states"][-1]
    q = st["queries"][0]
    path = json.load(open(os.path.join(ROOT, q["path_file"])))["path"]
    Ms = [SE3(*p).to_matrix() for p in path]
    return q, Ms


def first_collision_shift(asm, mov, obs, v, max_t, min_depth_frac=0.005, n=1500, steps=48):
    """Translation t*v of ``mov`` at the deepest point of its first collision with ``obs`` (t in (0, max_t]), so the
    run-in is clearly visible. Exact point-to-mesh signed distance of surface samples (trimesh)."""
    import trimesh
    pts, _ = trimesh.sample.sample_surface(mov, n, seed=np.random.default_rng(0))
    pq = trimesh.proximity.ProximityQuery(obs)
    thr = min_depth_frac * asm.bbox_diag
    best = None
    for t in np.linspace(0, max_t, steps + 1)[1:]:
        sd = pq.signed_distance(pts + t * v)          # >0 = inside obs
        pen = float(np.max(sd))
        if pen > thr:
            if best is None or pen > best[0]:
                best = (pen, float(t), pts + t * v, sd)
        elif best is not None:
            break                                     # first blocked stretch is over
    if best is None:
        return None, None, None, None
    return best[1], best[2], best[3], best[0]


# In the last demo state only parts 5 (a small tank) and 7 (the big frame around it) are left, and CMG-RRT moves part 7
# while part 5 stays fixed. With two parts only the relative motion matters, so the figures draw the same logged motion
# in part 7's frame: the frame is held still and part 5 moves by the inverse transform. Collision and path are
# identical; the picture is far easier to read (a part leaving a frame instead of a frame sliding over a part).


def _contact_split(mesh_fixed, mesh_moving_posed, near, max_edge):
    """Split the fixed part's faces into (far, near) of the posed moving part (signed distance > -near)."""
    import trimesh
    m = mesh_fixed.copy()
    m = m.subdivide_to_size(max_edge=max_edge, max_iter=10)
    pq = trimesh.proximity.ProximityQuery(mesh_moving_posed)
    sd = pq.signed_distance(m.triangles_center)
    hot = sd > -near
    far = m.submesh([np.nonzero(~hot)[0]], append=True) if (~hot).any() else None
    nearm = m.submesh([np.nonzero(hot)[0]], append=True) if hot.any() else None
    return far, nearm


def fig_blocked(path, elev=20, azim=-20):
    from disasm.oracle.cmgrrt import candidate_directions
    asm = load("01310")
    name, v = candidate_directions(asm, 7, {5, 7})[0]      # part 7's first candidate straight pull (logged order)
    v = np.asarray(v, float); v /= np.linalg.norm(v)
    u = -v                                                  # the same relative motion, seen from part 7's frame
    t, P, sd, pen = first_collision_shift(asm, asm.meshes[5], asm.meshes[7], u, max_t=0.6 * asm.bbox_diag)
    if t is None:
        raise SystemExit("no collision along the first candidate direction")
    m5 = smooth_mesh(asm.meshes[5])
    M = np.eye(4); M[:3, 3] = u * t
    moved = asm.meshes[5].copy(); moved.apply_transform(M)
    far, hot = _contact_split(asm.meshes[7], moved, near=0.03 * asm.bbox_diag, max_edge=0.02 * asm.bbox_diag)
    cam = Cam(elev, azim)
    cam.fit(np.concatenate([asm.meshes[7].vertices, m5[0], m5[0] + u * t]))
    items = [posed(m5, None, BLUE, 5)]
    if far is not None:
        items.append(posed(smooth_mesh(far), None, WARM[1], 7))
    if hot is not None:
        items.append(posed(smooth_mesh(hot), None, ORANGE, 7))
    rgba, depth = render_layers(cam, items, [([posed(m5, M, BLUE, 50)], 0.5, 0.3)])
    img = to_image(rgba)
    hitp = P[int(np.argmax(sd))]
    c5 = asm.centroid(5)
    q = cam.project(np.stack([c5, c5 + u * t, hitp]))
    w = max(12, cam.W // 95)
    # arrow from the part's centre to just short of the collision point, X at the collision
    a2, b2 = q[0, :2], q[2, :2]
    b2 = a2 + (b2 - a2) * 0.86
    _overlay_arrow(img, np.stack([a2, b2]), (0.20, 0.20, 0.22), width=w)
    draw_x(img, q[2, :2], size=cam.W // 13, width=w * 1.25, rgb=RED)
    finish(img, path)
    return {"assembly": "01310", "state": [5, 7], "planner_moving_part": 7, "drawn_moving_part": 5,
            "drawn_in_frame_of": 7, "direction_name": name, "direction_part7": v.tolist(),
            "shift": t, "shift_frac_diag": t / asm.bbox_diag, "max_penetration_frac_diag": pen / asm.bbox_diag,
            "cam": [elev, azim]}


def fig_curved(path, elev=20, azim=-20, n_poses=6):
    asm = load("01310")
    q, Ms = demo_last_state()
    # the logged path ends with one straight edge to a far goal; keep it only until part 5 has just cleared part 7
    tree = Ms[:-1] + _last_edge_until_clear(asm, Ms[-2], Ms[-1])
    inv = [np.linalg.inv(M) for M in tree]                 # part 5's pose in part 7's frame
    m5 = smooth_mesh(asm.meshes[5])
    c5 = asm.centroid(5)
    cents = np.array([M[:3, :3] @ c5 + M[:3, 3] for M in inv])
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(_smooth3(cents), axis=0), axis=1))])
    sel = sorted(set(int(np.argmin(np.abs(L - s))) for s in np.linspace(0, L[-1], n_poses)))
    cam = Cam(elev, azim)
    cam.fit(np.concatenate([asm.meshes[7].vertices] + [m5[0] @ inv[k][:3, :3].T + inv[k][:3, 3] for k in sel]))
    opaque = [posed(smooth_mesh(asm.meshes[7]), None, WARM[1], 7), posed(m5, inv[sel[-1]], BLUE, 5)]
    ghosts = []
    alphas = np.linspace(0.75, 0.40, len(sel) - 1)        # start pose strongest, fading toward the end
    zs = [float(cam.project(cents[k])[0, 2]) for k in sel[:-1]]
    for (k, a), _ in sorted(zip(zip(sel[:-1], alphas), zs), key=lambda x: -x[1]):
        ghosts.append(([posed(m5, inv[k], BLUE, 100 + k)], float(a), 0.22 if k == sel[0] else 0.0))
    rgba, _ = render_layers(cam, opaque, ghosts)
    img = to_image(rgba)
    curve = smooth_curve(cam.project(_smooth3(cents))[:, :2])
    _overlay_arrow(img, curve, BLUE, width=max(12, cam.W // 100))
    finish(img, path)
    return {"assembly": "01310", "state": [5, 7], "planner_moving_part": 7, "drawn_moving_part": 5,
            "drawn_in_frame_of": 7, "path_file": q["path_file"], "poses": sel, "n_path_nodes": len(tree),
            "path_max_rot_deg": q["path_max_rot_deg"], "cam": [elev, azim],
            "note": "path nodes 0..n-2 as logged, then the logged final straight edge clipped once part 5 clears"}


def _last_edge_until_clear(asm, Ma, Mb, n=200, margin=0.04):
    """Poses along the final straight edge (translation lerp, rotation slerp) up to the first one where part 5 (drawn
    in part 7's frame) is clear of part 7's bounding box by margin*diag."""
    from scipy.spatial.transform import Rotation, Slerp
    sl = Slerp([0, 1], Rotation.from_matrix([Ma[:3, :3], Mb[:3, :3]]))
    lo7, hi7 = asm.meshes[7].bounds
    V5 = np.asarray(asm.meshes[5].vertices)
    out = []
    for s in np.linspace(0, 1, n + 1)[1:]:
        M = np.eye(4); M[:3, :3] = sl([s]).as_matrix()[0]; M[:3, 3] = (1 - s) * Ma[:3, 3] + s * Mb[:3, 3]
        out.append(M)
        Mi = np.linalg.inv(M)
        P = V5 @ Mi[:3, :3].T + Mi[:3, 3]
        gap = np.max(np.maximum(lo7 - P.max(0), P.min(0) - hi7))
        if gap > margin * asm.bbox_diag:
            break
    return out


def _smooth3(P, k=151):
    """Moving average along the path (display only: RRT paths zig-zag between tree nodes); endpoints kept."""
    P = np.asarray(P, float)
    if len(P) < k:
        return P
    pad = np.concatenate([np.repeat(P[:1], k // 2, 0), P, np.repeat(P[-1:], k // 2, 0)])
    ker = np.ones(k) / k
    out = np.stack([np.convolve(pad[:, i], ker, mode="valid") for i in range(3)], 1)
    out[0], out[-1] = P[0], P[-1]
    return out


def smooth_curve(P, n_out=300):
    """Chaikin-smoothed polyline (corner cutting), endpoints kept."""
    P = np.asarray(P, float)
    # drop near-duplicates
    keep = [0]
    for i in range(1, len(P)):
        if np.linalg.norm(P[i] - P[keep[-1]]) > 4:
            keep.append(i)
    P = P[keep]
    for _ in range(5):
        Q = [P[0]]
        for a, b in zip(P[:-1], P[1:]):
            Q += [0.75 * a + 0.25 * b, 0.25 * a + 0.75 * b]
        Q.append(P[-1])
        P = np.array(Q)
    return P


# ------------------------------------------------------------------------------------------------------------- main
GALLERY = ["00117", "00173", "00179", "00181", "00324", "00570", "00752", "01028", "01082", "01161", "01205",
           "01254", "01354", "01418", "01463", "01844", "01894", "02138"]


def gallery(ids, outdir):
    from PIL import Image
    tiles = []
    meta = []
    for aid in ids:
        p = os.path.join(outdir, f"gal_{aid}.png")
        try:
            meta.append(fig_exploded(aid, p, long_px=900, guides_on=False))
        except Exception as e:  # noqa: BLE001
            print(aid, "failed", e)
            continue
        im = preview(p)
        im.thumbnail((420, 420))
        t = Image.new("RGB", (440, 440), (255, 255, 255)); t.paste(im, ((440 - im.size[0]) // 2, (440 - im.size[1]) // 2))
        tiles.append((aid, t))
    cols = 6
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * 440, rows * 460), (255, 255, 255))
    from PIL import ImageDraw
    d = ImageDraw.Draw(sheet)
    for i, (aid, t) in enumerate(tiles):
        x, y = (i % cols) * 440, (i // cols) * 460
        sheet.paste(t, (x, y + 20)); d.text((x + 8, y + 4), aid, fill=(0, 0, 0))
    sheet.save(os.path.join(outdir, "gallery.png"))
    json.dump(meta, open(os.path.join(outdir, "gallery.json"), "w"), indent=1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["gallery", "exploded", "free", "blocked", "curved", "all"])
    ap.add_argument("--ids", nargs="*", default=GALLERY)
    ap.add_argument("--gallery-dir", default=None, help="where gallery tiles go (scratch)")
    ap.add_argument("--exploded", default="01254")
    ap.add_argument("--exploded-view", nargs=2, type=float, default=None, metavar=("ELEV", "AZIM"))
    ap.add_argument("--gap", type=float, default=0.22)
    ap.add_argument("--free", default="01310:2", help="ASSEMBLY:PART with a logged free straight pull")
    ap.add_argument("--free-view", nargs=2, type=float, default=(22, -20))
    ap.add_argument("--demo-view", nargs=2, type=float, default=(55, -75))
    a = ap.parse_args()
    meta = {}
    if a.what == "gallery":
        gallery(a.ids, a.gallery_dir or OUT)
        return
    if a.what in ("exploded", "all"):
        ev = a.exploded_view or (None, None)
        meta["title_exploded"] = fig_exploded(a.exploded, os.path.join(OUT, "title_exploded.png"), gap=a.gap,
                                              elev=ev[0], azim=ev[1])
    if a.what in ("free", "all"):
        aid, part = a.free.split(":")
        meta["pull_free"] = fig_free(aid, int(part), os.path.join(OUT, "pull_free.png"), *a.free_view)
    if a.what in ("blocked", "all"):
        meta["pull_blocked"] = fig_blocked(os.path.join(OUT, "pull_blocked.png"), *a.demo_view)
    if a.what in ("curved", "all"):
        meta["curved_path"] = fig_curved(os.path.join(OUT, "curved_path.png"), *a.demo_view)
    mp = os.path.join(OUT, "figures_meta.json")
    old = json.load(open(mp)) if os.path.exists(mp) else {}
    old.update(meta)
    json.dump(old, open(mp, "w"), indent=1)
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
