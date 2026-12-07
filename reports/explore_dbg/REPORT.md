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
