"""EXPLORATORY (2026-12-07): cheap directional-blocking features, computed from the meshes only.

Question: the positive control (reports/final_audit §4.3) shows that knowing the logged straight-pull outcome takes
the CV cost ratio from 0.87 to 0.13. Can a feature much cheaper than the pull check itself recover part of that gap?

Method: a ray-cast directional blocking graph (DBG), in the spirit of Wilson & Latombe's blocking graphs and SBDP's
static DBG, but computed with ray casting instead of SDF sweeps:
  * Each part p gets N_RAYS area-weighted surface samples (seed 0) with outward normals n. Each sample is moved
    OFFSET (< the oracle's contact tolerance eps = 0.005) along -n, into p. Translating p along d sweeps each sample
    along the ray (origin, d), so "a ray hits part q" approximates "q blocks p's straight pull along d". The
    inward offset gives sliding contacts (d tangent to a shared face) the same slack the oracle's eps gives them.
  * For every direction d and every other part q we keep the first-hit distance of each ray against q alone. The
    per-assembly result is two bitmasks per (p, d, ray): parts hit anywhere ("any") and parts hit within NEAR
    ("near", i.e. local blocking at a contact, the information a contact-normal cone carries).
  * A state (set of present parts) is then scored without any geometry: a ray is blocked iff its mask shares a bit
    with the present parts. Directions: the 6 axes (computed once per assembly) plus the state's mean outward
    contact normal (the oracle's first candidate direction; cast per state, against present parts only).
99.5% of free pulls in the train+val labels use one of these 7 directions (contact_normal 49%, axes 51%).

Not an oracle and never a replacement for one: rays are a sampled approximation (thin gaps between samples are
missed; interpenetrating "allowance" assemblies start some rays inside a neighbour). Its only use here is as a
ranker input or a non-learned ordering, scored against the logged planner labels.
"""
from __future__ import annotations

import time

import numpy as np
import trimesh

N_RAYS = 512
OFFSET = 0.004          # < oracle eps 0.005 (unit frame)
NEAR = 0.02             # 2 x CONTACT_EPS: a hit this close counts as local (contact) blocking
FREE_TAU = 0.0          # a direction is "free" when at most this fraction of rays is blocked
AXES = [("+x", (1, 0, 0)), ("-x", (-1, 0, 0)), ("+y", (0, 1, 0)), ("-y", (0, -1, 0)), ("+z", (0, 0, 1)),
        ("-z", (0, 0, -1))]
# node feature layout (DBG_DIM columns), appended after the 18 hand features
DBG_NAMES = ([f"any_{n}" for n, _ in AXES] + ["any_cn", "any_min", "n_free_dirs"]
             + [f"near_{n}" for n, _ in AXES] + ["near_cn", "near_min", "has_cn"])
DBG_DIM = len(DBG_NAMES)                     # 17
GLOBAL_COLS = list(range(0, 9))              # "any" group (global blocking, includes non-contact blockers)
LOCAL_COLS = list(range(9, 17))              # "near" group (local, contact-level blocking) + has_cn
EDGE_DBG_DIM = 12                            # per directed edge p->q: near frac x 6 axes, any frac x 6 axes


def ray_engine() -> str:
    try:
        from trimesh.ray import ray_pyembree  # noqa: F401
        import embreex  # noqa: F401
        return "embree"
    except Exception:
        return "triangle"


def _intersector(mesh, engine):
    if engine == "embree":
        from trimesh.ray.ray_pyembree import RayMeshIntersector
    else:
        from trimesh.ray.ray_triangle import RayMeshIntersector
    return RayMeshIntersector(mesh)


def first_hit(inter, origins: np.ndarray, d: np.ndarray) -> np.ndarray:
    """distance along unit d to the first hit of each ray (inf if none)."""
    dirs = np.broadcast_to(d, origins.shape).copy()
    out = np.full(len(origins), np.inf)
    tri, ray, loc = inter.intersects_id(origins, dirs, multiple_hits=False, return_locations=True)
    if len(ray):
        dist = np.einsum("ij,j->i", loc - origins[ray], d)
        out[ray] = np.minimum(out[ray], np.maximum(dist, 0.0))
    return out


class AssemblyDBG:
    """Per-assembly ray bitmasks. Bit k of a mask = the k-th part in asm.part_ids."""

    def __init__(self, asm, n_rays: int = N_RAYS, seed: int = 0, engine: str | None = None):
        t0 = time.perf_counter()
        self.asm, self.engine = asm, engine or ray_engine()
        self.ids = list(asm.part_ids)
        self.bit = {p: 1 << k for k, p in enumerate(self.ids)}
        self.inter = {p: _intersector(asm.meshes[p], self.engine) for p in self.ids}
        rng = np.random.default_rng(seed)
        self.origins, self.any, self.near, self.near_count, self.any_count = {}, {}, {}, {}, {}
        for p in self.ids:
            m = asm.meshes[p]
            pts, fi = trimesh.sample.sample_surface(m, n_rays, seed=rng)
            o = np.asarray(pts) - OFFSET * np.asarray(m.face_normals[fi])
            self.origins[p] = o
            for name, v in AXES:
                v = np.asarray(v, dtype=float)
                a = np.zeros(len(o), dtype=np.int64)
                nr = np.zeros(len(o), dtype=np.int64)
                for q in self.ids:
                    if q == p:
                        continue
                    dist = first_hit(self.inter[q], o, v)
                    hit, close = np.isfinite(dist), dist <= NEAR
                    a[hit] |= self.bit[q]
                    nr[close] |= self.bit[q]
                    self.any_count[(p, q, name)] = float(hit.mean())
                    self.near_count[(p, q, name)] = float(close.mean())
                self.any[(p, name)], self.near[(p, name)] = a, nr
        self.build_s = time.perf_counter() - t0
        self.state_s = 0.0          # accumulated per-state ray time (contact-normal direction)

    def _cn_dir(self, p, present, pairs):
        acc, w = np.zeros(3), 0
        for q in present:
            if q == p:
                continue
            e = pairs.get(f"{p}-{q}")
            if e:
                acc += np.asarray(e["away"]) * e["n"]; w += e["n"]
        if w > 0 and np.linalg.norm(acc) > 1e-6:
            return acc / np.linalg.norm(acc)
        return None

    def node_features(self, present: list, pairs: dict) -> np.ndarray:
        """(len(present), DBG_DIM) float32, rows in sorted(present) order (same as data.graph.state_graph)."""
        present = sorted(present)
        X = np.zeros((len(present), DBG_DIM), dtype=np.float32)
        for i, p in enumerate(present):
            S = 0
            for q in present:
                if q != p:
                    S |= self.bit[q]
            fa = [float(((self.any[(p, n)] & S) != 0).mean()) for n, _ in AXES]
            fn = [float(((self.near[(p, n)] & S) != 0).mean()) for n, _ in AXES]
            d = self._cn_dir(p, present, pairs)
            if d is not None:
                t0 = time.perf_counter()
                o = self.origins[p]
                ba, bn = np.zeros(len(o), bool), np.zeros(len(o), bool)
                for q in present:
                    if q == p:
                        continue
                    dist = first_hit(self.inter[q], o, d)
                    ba |= np.isfinite(dist); bn |= dist <= NEAR
                self.state_s += time.perf_counter() - t0
                ca, cn, has = float(ba.mean()), float(bn.mean()), 1.0
            else:
                ca, cn, has = 1.0, 1.0, 0.0
            alla, alln = fa + [ca], fn + [cn]
            X[i] = fa + [ca, min(alla), sum(v <= FREE_TAU for v in alla)] + fn + [cn, min(alln), has]
        return X

    def edge_features(self, present: list, src: np.ndarray, dst: np.ndarray) -> np.ndarray:
        """(E, EDGE_DBG_DIM) for given directed edges (indices into sorted(present))."""
        present = sorted(present)
        out = np.zeros((len(src), EDGE_DBG_DIM), dtype=np.float32)
        for k, (s, t) in enumerate(zip(src, dst)):
            p, q = present[int(s)], present[int(t)]
            out[k] = ([self.near_count[(p, q, n)] for n, _ in AXES] + [self.any_count[(p, q, n)] for n, _ in AXES])
        return out

    def blocking_pairs(self, present: list) -> list:
        """directed (i, j) index pairs where q=present[j] blocks p=present[i] along some axis (any hit)."""
        present = sorted(present)
        out = []
        for i, p in enumerate(present):
            for j, q in enumerate(present):
                if i != j and max(self.any_count[(p, q, n)] for n, _ in AXES) > 0:
                    out.append((i, j))
        return out
