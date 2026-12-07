# Exploratory: directional-blocking features for the ranker (train+val CV only)

**Status: plan and decision rule, written 2026-12-07 before any result of this study was seen.** Results will be
added below with links to their run folder. Everything here is post-registration and exploratory. The test split is
never loaded (`scripts/explore_dbg.py` asserts it); the registered result in `reports/final_eval/` is unchanged.

## Question
The final audit (§4.3, §4.4) found that GNN-Surv over-predicts success for parts whose straight pull is blocked
(train: mean p 0.57, observed 13%), and that a ranker given the logged pull outcome (a label leak, positive control)
reaches a CV ratio of 0.130 against 0.874 for GNN-Surv. The current edge features carry one *mean* "away" direction
per contact, so a part held by contacts on opposite sides (a peg in a hole) looks free, and parts that block
without touching are invisible. Can a feature much cheaper than the pull check itself close part of that gap?

## Features (`src/disasm/data/blocking.py`)
A ray-cast directional blocking graph, in the spirit of Wilson & Latombe's blocking graphs and SBDP's static DBG:
512 surface samples per part, moved 0.004 (< ε = 0.005) into the part, cast along the 6 axes against every other
part once per assembly, plus the state's mean outward contact normal (the oracle's first candidate direction) per
state. Per part and state: fraction of blocked rays per direction, its minimum, and the number of fully free
directions, each for global blocking (any hit) and local blocking (hit within 0.02, i.e. at a contact: what a
contact-normal cone would give). 17 node features; 12 edge features (per-axis local and global ray fractions) plus
extra edges between parts that block each other without touching. 99.5% of free pulls in the train+val labels use
one of these 7 directions.

## Experiments (`scripts/explore_dbg.py`)
1. `features`: compute the features for all 1,675 train+val assemblies; log build time next to each assembly's
   logged pre-check time.
2. `analyze` (no training): ROC AUC of each feature for "straight pull free"; non-learned orderings replayed on
   the logged labels under per-query dispatch and pull-first (`scripts/audit_policies.py` cost model).
3. `cv`: the 5-fold group CV of `scripts/audit_cv_extra.py` (same folds, configs, seeds 100–102): trees and
   GNN-Surv, each without and with the DBG features; trees with the local half only; GNN-Surv with DBG edges.

## Decision rule (fixed before the cv stage)
- DBG features **recover most of the positive-control gap** if `gnn_survival_dbg`'s pooled ratio vs fewest contacts
  is ≤ 0.50 (midpoint of 0.874 and 0.130).
- They **help** if a DBG variant is cheaper than its same-seed baseline (`gnn_survival` or `gbdt_pc`) in all 3 seeds.
- If the non-learned `dbg_global` ordering is within 5% of the best learned DBG variant, the report says the gain
  comes from the geometric feature, not from learning.
- Only if a variant meets the first rule may it be run once on the test split, reported as post-registration,
  exploratory, next to (never instead of) the registered result.

## Results (added 2026-12-07, after the runs; train+val only, exploratory)
Run folder: `experiments/2026-12-07_explore_dbg/` (features, `analyze.json`, CV `results.json`/`summary.json`, logs;
copies of the JSON files are in this folder). Env `disasm_dbg` = clone of `disasm` + `embreex` 4.4.0.post1 (ray
engine: embree for all 1,675 assemblies, 0 errors). The test split was never loaded.

### Cost of the feature
DBG build for all 1,675 train+val assemblies: 26.7 s in total (median 11 ms per assembly), plus 6.4 s of per-state
contact-normal rays. The logged pre-check time of the same assemblies is 7,695.9 s. (Feature times were measured in a
pool of 8 workers; pre-check times are the logged label times. Both are wall clock on the same desktop.)

### No training (`analyze.json`; 6,897 states, 29,469 queries, 81.9% free pulls)
| feature | ROC AUC for "straight pull free" |
|---|---|
| fewest blocked rays over 7 directions (`any_min`, global) | 0.877 |
| number of fully free directions | 0.865 |
| fewest blocked rays, local hits only (`near_min`) | 0.743 |
| hand feature: number of contacts (fewest first) | 0.737 |
| hand feature: contact fraction | 0.675 |

`any_min = 0` (some direction with no blocked ray) predicts 19,338 free pulls with precision 0.969 and recall 0.777.

Non-learned orderings replayed on the logged labels (6,772 scored states), total planner time / fewest contacts:

| ordering | per-query dispatch (registered) | pull-first dispatch |
|---|---|---|
| random | 2.091 | 1.206 |
| fewest contacts | 1.000 (20,421 s) | 1.000 (3,547 s) |
| DBG global, ties by fewest contacts | **0.558** | **0.698** |
| DBG local only | 0.834 | 0.838 |
| leak: logged pull outcome first (positive control) | 0.160 | 0.925 |
| hindsight optimum | 0.048 | 0.287 |

Under pull-first the leak ordering is cheaper only where a free pull exists; in states with no free pull it falls
back to fewest contacts for the CMG-RRT pass, while the DBG ordering also reorders that pass. This explains why the
leak row is not the lowest there. Split by state type (`experiments/2026-12-07_explore_dbg/diag_pullfirst_split.json`):
in the 6,715 states with a free pull, leak 1,091.8 s vs DBG global 1,106.9 s vs fewest contacts 1,359.3 s; in the 57
states with none, leak = fewest contacts = 2,187.3 s vs DBG global 1,367.1 s (57 states: underpowered).

### 5-fold group CV (`summary.json`; per-query cost, pooled ratio vs fewest contacts, mean ± sd over seeds 100–102)
| variant | ratio | per seed (100 / 101 / 102) | folds better than own baseline |
|---|---|---|---|
| gbdt_pc (baseline trees) | 0.798 ± 0.008 | 0.807 / 0.795 / 0.792 | — |
| gbdt_pc_dbg | **0.378 ± 0.011** | 0.389 / 0.379 / 0.368 | 5 / 5 |
| gbdt_pc_dbglocal | 0.613 ± 0.015 | 0.597 / 0.627 / 0.613 | 5 / 5 |
| gnn_survival (baseline GNN-Surv) | 0.889 ± 0.058 | 0.838 / 0.951 / 0.877 | — |
| gnn_survival_dbg | 0.512 ± 0.042 | 0.465 / 0.528 / 0.544 | 5 / 5 |
| gnn_survival_dbge (+ DBG edges) | 0.500 ± 0.025 | 0.491 / 0.481 / 0.528 | 5 / 5 |

(Fold-level means are in `results.json`; "folds better" compares seed-averaged fold ratios. The re-run baselines
match the earlier CV: trees 0.798 here and in the final audit, GNN-Surv 0.889 here vs 0.874 over 5 seeds.)

### Decision rule outcome
- **"Recovers most of the positive-control gap" (gnn_survival_dbg ≤ 0.50): not met** (0.512). The rule named this
  variant before the run; 0.500 for the edge variant and 0.378 for trees are descriptive only. Per the rule, nothing
  is run on the test split.
- **"Helps": met** for every DBG variant, in all 3 seeds and all 5 folds.
- **Feature vs learning:** the non-learned DBG ordering (0.558) is 48% above the best learned DBG variant (trees,
  0.378), far outside 5%, so the learned models add value on top of the feature.
- **Local vs global:** local (contact-level, contact-normal-cone) blocking alone gives 0.613 with trees; adding the
  global rays (non-contact blockers) gives 0.378. Most of the gain needs blockers that do not touch the part.
- **Message passing:** as before, trees on per-part features are at least as good as the GNN (0.378 vs 0.512).

### Limits
Exploratory, chosen after the registered test; train+val CV only. Rays approximate the swept pull (sampled surface,
fixed 0.004 inward offset, 7 directions), and interpenetrating "allowance" assemblies start some rays inside a
neighbour. Only per-query cost was used for training and CV scoring; the pull-first numbers are untrained orderings.
