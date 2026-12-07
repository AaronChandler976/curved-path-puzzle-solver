"""Exploratory DBG features (src/disasm/data/blocking.py) on a toy peg-in-plate-under-cap assembly."""
import types

import numpy as np
import trimesh

from disasm.data.blocking import AssemblyDBG, DBG_NAMES


def toy():
    boxes = [trimesh.creation.box((0.4, 1, 0.2)), trimesh.creation.box((0.4, 1, 0.2)),
             trimesh.creation.box((0.2, 0.4, 0.2)), trimesh.creation.box((0.2, 0.4, 0.2))]
    for b, t in zip(boxes, [(-0.3, 0, 0), (0.3, 0, 0), (0, 0.3, 0), (0, -0.3, 0)]):
        b.apply_translation(t)
    plate = trimesh.util.concatenate(boxes)                       # plate with a square through-hole
    peg = trimesh.creation.box((0.2, 0.2, 0.6)); peg.apply_translation((0, 0, 0.1))
    cap = trimesh.creation.box((0.6, 0.6, 0.1)); cap.apply_translation((0, 0, 0.45))   # rests on the peg
    return types.SimpleNamespace(part_ids=[0, 1, 2], meshes={0: plate, 1: peg, 2: cap})


def test_peg_blocked_up_by_cap_free_down():
    d = AssemblyDBG(toy(), n_rays=256)
    col = {n: i for i, n in enumerate(DBG_NAMES)}
    X = d.node_features([0, 1, 2], {})
    peg = X[1]
    assert peg[col["any_+z"]] == 1.0           # the cap sits on the peg
    assert peg[col["any_-z"]] == 0.0           # the hole is open below
    assert peg[col["any_+x"]] > 0.2            # the plate walls block sideways
    X2 = d.node_features([0, 1], {})           # cap removed: the peg's +z pull frees up
    assert X2[1][col["any_+z"]] == 0.0


def test_non_contact_blocker_is_global_not_local():
    d = AssemblyDBG(toy(), n_rays=256)
    col = {n: i for i, n in enumerate(DBG_NAMES)}
    plate = d.node_features([0, 1, 2], {})[0]
    assert plate[col["any_+z"]] > 0.0          # the cap overhangs the plate without touching it
    assert plate[col["near_+z"]] == 0.0        # so it is not a local (contact) blocker
    assert (0, 2) in d.blocking_pairs([0, 1, 2])
    assert np.isfinite(d.build_s)
