"""Final audit: replay cost of the dispatch policies in scripts/audit_policies.py on hand-made states."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from audit_policies import optimal_policies, policies, rand_exp, random_policies  # noqa: E402


def state(tp, fr, tc, sc):
    tp, fr, tc, sc = (np.asarray(x, dtype=float if i % 2 == 0 else bool) for i, x in enumerate((tp, fr, tc, sc)))
    sc = sc & ~fr
    return {"t": np.where(fr, tp, tp + tc), "s": fr | sc, "tp": tp, "fr": fr, "tc": tc, "sc": sc}


def test_pullfirst_skips_cmgrrt_when_a_pull_is_free():
    # part 0: pull blocked, CMG-RRT times out (30 s); part 1: free pull (0.05 s)
    q = state([0.2, 0.05], [False, True], [30.0, 0.0], [False, False])
    c = policies([0, 1], q)
    assert np.isclose(c["perquery"], 0.2 + 30.0 + 0.05)
    assert np.isclose(c["pullfirst"], 0.2 + 0.05)          # pre-check of part 0, then the free pull of part 1
    assert np.isclose(c["perquery_b3"], 3.0 + 0.05)   # pass 1 truncates the whole logged query of part 0 at 3 s (registered rule)


def test_pullfirst_hard_state_runs_cmgrrt_in_order():
    q = state([0.2, 0.3], [False, False], [30.0, 4.0], [False, True])
    c = policies([0, 1], q)
    assert np.isclose(c["perquery"], 0.2 + 30.0 + 0.3 + 4.0)
    assert np.isclose(c["pullfirst"], 0.5 + 30.0 + 4.0)
    assert np.isclose(optimal_policies(q)["pullfirst"], 0.5 + 4.0)


def test_random_expectation_matches_enumeration():
    from itertools import permutations
    q = state([0.1, 0.2, 0.3], [False, True, False], [10.0, 0.0, 2.0], [False, False, True])
    exact = np.mean([policies(list(p), q)["pullfirst"] for p in permutations(range(3))])
    assert np.isclose(random_policies(q, np.random.default_rng(0))["pullfirst"], exact)
    assert np.isclose(rand_exp(q["t"], q["s"]), np.mean([policies(list(p), q)["perquery"] for p in permutations(range(3))]))
