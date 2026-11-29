#!/usr/bin/env python
"""Final audit (2026-11-27), EXPLORATORY case study: procedurally generated battery-module-like assemblies.

The course feedback suggested battery/module disassembly as the target application. No public battery-module CAD that
downloads without a login was found (reports/explore/REPORT.md), so this script builds simple PARAMETRIC modules of
cylindrical cells. They are not real product CAD; they test whether the trained ranker and the oracle transfer to the
structure of a module (tray, cell holders, cells, bus bars, cover, bolts), which is out of the training distribution.

Parts (units: cm before the loader's unit normalisation; every part is a watertight mesh):
  tray        base plate + side walls (open top)
  holder_lo   plate with one hole per cell (radial clearance cl), resting on the tray base
  cell_i      cylinder r x H standing on the tray base, through both holders
  holder_up   plate with holes, its top flush with the cell tops
  busbar_j    thin strip over one row of cells
  cover       lid with a skirt that overlaps the tray walls from outside
  bolt_k      (optional) head + shaft through the cover, both holders, ending on the tray base
Solids are built from boxes and 64-segment cylinders with exact mesh booleans (trimesh + manifold3d), so every
part is a watertight mesh. Runs in the small conda env `battgen` (trimesh 4.5.3, manifold3d 3.0.1), which exists only
for this generator; everything else uses `disasm`.
Writes data/raw/battery_modules/<id>/<k>.obj and manifest.json (part names, parameters, seed).
"""
import argparse
import json
import os

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def box(lo, hi):
    import trimesh
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    return trimesh.creation.box(extents=hi - lo, transform=trimesh.transformations.translation_matrix((lo + hi) / 2))


def cyl(x, y, r, z0, z1, seg=64):
    import trimesh
    return trimesh.creation.cylinder(radius=r, height=z1 - z0, sections=seg,
                                     transform=trimesh.transformations.translation_matrix([x, y, (z0 + z1) / 2]))


def diff(a, cutters):
    import trimesh
    return trimesh.boolean.difference([a] + list(cutters), engine="manifold") if cutters else a


def union(ms):
    import trimesh
    return trimesh.boolean.union(ms, engine="manifold")


def build(nx, ny, n_bolts, rng):
    import trimesh
    r = 0.9 * rng.uniform(0.95, 1.05)          # 18 mm cells (+-5%)
    H = 6.5 * rng.uniform(0.97, 1.03)
    cl = 0.06                                   # radial clearance in the holder holes
    P = 2 * r + rng.uniform(0.25, 0.45)         # cell pitch
    t_base, t_wall, t_hold, t_bus, t_cov = 0.4, 0.3, 0.8, 0.15, 0.3
    margin = 0.9 if n_bolts else 0.35           # room for the bolts at the ends
    gap = 0.05                                   # clearance between holders and the tray walls
    cx = (np.arange(nx) - (nx - 1) / 2) * P
    cy = (np.arange(ny) - (ny - 1) / 2) * P
    in_x, in_y = nx * P / 2 + margin, ny * P / 2 + 0.35
    z0 = t_base                                  # top of the tray base
    zt = z0 + H                                  # cell tops
    wall_h = z0 + 2.2
    tray_lo, tray_hi = np.array([-in_x - t_wall, -in_y - t_wall, 0.0]), np.array([in_x + t_wall, in_y + t_wall, wall_h])
    bolts = [(-in_x + margin / 2, 0.0), (in_x - margin / 2, 0.0)][:n_bolts]
    rb, rbh = 0.22, 0.42
    parts, names = [], []

    def hole_cutters(z0c, z1c):
        cs = [cyl(x, y, r + cl, z0c - 1, z1c + 1) for x in cx for y in cy]
        return cs + [cyl(bx, by, rb + 0.05, z0c - 1, z1c + 1) for (bx, by) in bolts]

    parts.append(diff(box(tray_lo, tray_hi), [box([-in_x, -in_y, z0], [in_x, in_y, wall_h + 1.0])]))
    names.append("tray")
    hl = [-in_x + gap, -in_y + gap, z0], [in_x - gap, in_y - gap, z0 + t_hold]
    parts.append(diff(box(*hl), hole_cutters(hl[0][2], hl[1][2]))); names.append("holder_lo")
    for x in cx:
        for y in cy:
            parts.append(cyl(x, y, r, z0, zt)); names.append(f"cell_{len(names)}")
    hu = [-in_x + gap, -in_y + gap, zt - t_hold], [in_x - gap, in_y - gap, zt]
    parts.append(diff(box(*hu), hole_cutters(hu[0][2], hu[1][2]))); names.append("holder_up")
    for y in cy:
        parts.append(box([cx[0] - r, y - 0.6 * r, zt], [cx[-1] + r, y + 0.6 * r, zt + t_bus]))
        names.append(f"busbar_{len(names)}")
    # cover: lid over everything, skirt down over the tray walls (outside, with clearance)
    ztop = zt + t_bus                            # the lid rests on the bus bars
    co_lo = [tray_lo[0] - 0.05 - t_cov, tray_lo[1] - 0.05 - t_cov, wall_h - 1.2]
    co_hi = [tray_hi[0] + 0.05 + t_cov, tray_hi[1] + 0.05 + t_cov, ztop + t_cov]
    inner = box([tray_lo[0] - 0.05, tray_lo[1] - 0.05, wall_h - 2.0], [tray_hi[0] + 0.05, tray_hi[1] + 0.05, ztop])
    parts.append(diff(box(co_lo, co_hi), [inner] + [cyl(bx, by, rb + 0.05, ztop - 1, ztop + 1) for (bx, by) in bolts]))
    names.append("cover")
    for (bx, by) in bolts:
        parts.append(union([cyl(bx, by, rb, z0, ztop + t_cov), cyl(bx, by, rbh, ztop + t_cov, ztop + t_cov + 0.35)]))
        names.append(f"bolt_{len(names)}")
    params = {"nx": nx, "ny": ny, "n_bolts": n_bolts, "r": r, "H": H, "pitch": P, "clearance": cl}
    return parts, names, params


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=os.path.join(ROOT, "data/raw/battery_modules"))
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    # (nx, ny, bolts): 6-12 parts, inside the trained 3-12 range
    layouts = [(3, 1, 0), (4, 1, 0), (3, 1, 2), (4, 1, 2), (2, 2, 0), (2, 2, 2), (3, 2, 0), (5, 1, 0)]
    man = {}
    for k, (nx, ny, nb) in enumerate(layouts):
        aid = f"bm{k:02d}"
        parts, names, params = build(nx, ny, nb, rng)
        d = os.path.join(a.out, aid)
        os.makedirs(d, exist_ok=True)
        for i, m in enumerate(parts):
            m.export(os.path.join(d, f"{i}.obj"))
        man[aid] = {"names": names, "params": params, "n_parts": len(parts),
                    "watertight": [bool(m.is_watertight) for m in parts], "n_faces": [int(len(m.faces)) for m in parts]}
        print(aid, len(parts), names, all(man[aid]["watertight"]))
    json.dump({"seed": a.seed, "assemblies": man}, open(os.path.join(a.out, "manifest.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
