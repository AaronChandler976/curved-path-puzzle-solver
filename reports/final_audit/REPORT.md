# Final audit (2026-11-27)

A full review of the project after the campaign, in the order Aaron asked for: novelty and scope against current
literature (§1), the professor's specific proposal feedback (§2), his general feedback to the class, turned into
explicit questions with decision criteria (§3), extra experiments where they help (§4), repo, code and method checks
(§5), the course requirements for the talk, paper and repo (§6), the slide redesign (§7) and a final check (§8).

**Test-set rule.** The v2 test split was evaluated once on 2026-11-24 (`data/splits/.v2_test_evaluated`). Nothing in
this audit trains, tunes or selects anything on test. New analyses run on train/val, or, where they only replay saved
test labels with untrained policies or re-run logged test queries for diagnosis, they are labelled
**post-hoc exploratory** and cannot change the registered result (`reports/final_eval/REPORT.md`).

Every number below links to the run folder that produced it.

## Summary

| question | verdict |
|---|---|
| Is the idea novel? | Yes as a combination; every ingredient exists separately (§1). The paper's related work missed several close works (now added). |
| Does it answer the specific feedback? | Mostly. Application, data and baselines changed as asked. Battery/module tasks were only a suggestion and were not evaluated with real CAD; a small procedural battery-module case study was added (§4.5). |
| Strongest baseline left out? | **A non-learned "pull-first" dispatch: run the cheap straight-pull check on every part before any CMG-RRT query.** It cuts replay cost by 74–84% for every ordering on val and test (§4.1). It makes "ordering expensive queries" matter in only 1% of states. |
| Is the main metric measuring the claim? | Only partly: 99% of scored states have a free straight pull, so total planner time mostly measures how well an ordering avoids launching CMG-RRT on a blocked part, not how it orders curved-planner queries (§3, Q8). |
| Were the "confident timeouts" bad luck? | See §4.2 (test-retest with new planner seeds). |
| Repo, code, method | Reproducible and well documented; fixed: inference CLI added, related work, slide figures, minor inconsistencies (§5). |

## 1. Novelty, scope and state of the art

Searches run on 2026-11-27 (web search plus reading the arXiv/venue pages). Each work is placed by *what is learned*
and *what it is used for*.

| work | learns | used for | models query cost / timeouts? |
|---|---|---|---|
| Assemble Them All (Tian et al., SIGGRAPH Asia 2022) | nothing (physics-based AbD) | data source | no |
| Cebulla et al. (ICRA 2023); Cebulla dissertation (KIT, published 2025-11) | GNN removability | order AbD removal tests | no (ranks by p only; reports total and failed removal tests and total time; fixed fast-directional-then-RRT test schedule, but no per-test cost model, no timeouts/censoring; dissertation Sec. 3.6 checked 2026-12-12, same results) |
| ASAP (Tian et al., ICRA 2024) | GNN next removable part | guide AbD tree search | no |
| SBDP (Lei et al., AAAI 2025) | nothing | translation before rotation, blocking-graph heuristics | no |
| GLARE (Harlacher & Friedrich, arXiv 2609.17263, Sep 2026) | geometric relations | geometric-symbolic disassembly planning | no (reports planning time) |
| PEEL (Bayraktar et al., arXiv 2608.08773, Aug 2026) | sampler choice online (bandit) | parallel extraction planning | no |
| PIGINet (Yang et al., RSS 2023) | feasibility of task plans | refine plans in order of p | no (orders by p only) |
| Odense et al. (IROS 2022) | GNN planner runtime | pick a planner from a portfolio | runtime yes, censoring no |
| Run2Survive (Tornede et al., ACML 2020) | survival models of solver runtimes | algorithm selection | **yes, censored timeouts** |
| Jiang et al. (arXiv 2609.30599, Sep 2026) | collision probabilities | order narrow-phase collision checks by expected cost | **yes, p/c-style order** |
| Amato, Ashur, Har-Peled (arXiv 2506.19016, 2025); Luby et al. (IPL 1993) | nothing | restart / time-to-live policies for randomized planners | budgets, not learned |
| **this project** | GNN + discrete-time survival head | order AbD queries by p/c for a tight-clearance SE(3) planner | **yes** |

**Verdict.** No paper found combines a learned per-query cost model with the p/c test order inside assembly-by-
disassembly with a curved tight-clearance planner. The closest are Jiang et al. (same expected-cost ordering, one
level down: collision checks inside a planner) and Run2Survive (same censored survival treatment, used to select
solvers). Censoring itself is not a contribution here: with one fixed 30 s budget, the censored loss term of an
unsolved query is −log(1−p), the same as the BCE timeout term, so it changes nothing for p (correction 2026-12-14).
The new part is the learned query time cost c and the p/c order. The contribution is therefore an integration and a careful evaluation, not a new learning method; the
paper now says so and cites all of the above (`paper/main.tex` §2, `paper/refs_check.md`).
**Scope.** Option 1 asks for trained models, two recent open-source methods (CMG-RRT, ASAP) and two interventions
(GNN vs MLP, survival vs BCE, plus PointNet and tail loss): all present.
**SOTA techniques used.** GINE/GATv2/graph-transformer encoders, PointNet features, discrete-time survival heads,
NeuralSort and ListNet ranking losses, a 2026 tight-clearance planner, pre-registration with Holm-corrected
paired tests. The new restart literature (2025) is the right frame for the two-pass budget result.

## 2. The professor's specific feedback

Feedback (`docs/course/professor_feedback.md`): puzzles are niche; move evaluation toward industrial disassembly
(simulated mechanical assemblies or battery/module tasks with realistic CAD); reconsider the training formulation
(DeepCubeA backward rollouts do not give physically valid states); rank which part gets the next expensive planner
query; compare random, geometric/contact heuristics, an MLP and the GNN with the same planner.

| point | criterion for "addressed" | check | status |
|---|---|---|---|
| realistic CAD instead of puzzles | evaluation data are real product CAD | 2,022 Fusion 360 assemblies (ATA) | met |
| closer to industrial disassembly | at least one battery/module-like evaluation | none before this audit; procedural module case study added (§4.5), labelled as not real CAD | partly met |
| training formulation | every training state reachable by a physically valid removal sequence | states reached by planner-found, path-validated removals; allowance caveat for 439 assemblies disclosed | met (caveat disclosed) |
| GNN ranks the next expensive query | model output is an order over parts at each state | p/c order from the survival head | met |
| random / heuristic / MLP / GNN, same planner | all orderings use the same oracle and budget | replay and live, oracle v2, T = 30 s | met; ASAP added |

## 3. The general feedback, as questions with decision criteria

For each question: what would count as resolved, what was measured, and the answer.

**Q1. What is the closest recent work?** *Resolved if* the five closest works since 2022 are found by real searches,
read at the source, contrasted on what they learn and what tester they use, and cited. *Check:* §1. *Answer:* Jiang
et al. 2026 and Run2Survive 2020 are closest in method; Cebulla/ASAP in application. Previously missing from the
paper: PIGINet, Run2Survive, SBDP, GLARE, PEEL, restarts (fixed).

**Q2. What result would make the contribution unnecessary?** Three candidate results, each with its test:
(a) a simple heuristic does as well → registered test: it does (GNN-Surv / fewest contacts 1.055 replay, 0.915 live,
both CIs include 1); (b) a cost-blind ranker does as well → survival vs BCE: 0.887 [0.785, 0.999] in replay, not
robust live or for the MLP; (c) a non-learned change to *how* queries are dispatched removes most of the cost the
ranker is meant to save → **pull-first dispatch, §4.1: yes**. All three happened at least partly. The paper reports
the contribution as negative-to-modest and says why.

**Q3. What is the strongest baseline being avoided?** Candidates and criterion: a baseline counts as "strongest" if it
needs no training or only standard tools and is at least as cheap as GNN-Surv on val/CV. Checked:
pull-first dispatch (§4.1, beats every registered ordering by 4×), gradient-boosted trees on the same features
(§4.3), a 3 s restart policy (already reported, exploratory), and running all parts in parallel (not run; noted as
future work, since every ordering would then cost about the slowest pre-check plus one CMG-RRT wave).

**Q4. What confound could explain the result?** (i) *Size and source shift* between train (89.5% 3–8 parts) and test
(51% 9–12 parts): tested in §4.4. (ii) *Planner stochasticity*: a label is one random CMG-RRT run, so a "timeout"
may be bad luck: tested in §4.2. (iii) *Soft budget* (median unsolved 31.2 s): same for every ordering, disclosed.
(iv) *Desktop load*: idle guard, confounded queries re-run (0 left). (v) *Replay visits a fixed state path*: live
evaluation covers it and agrees in verdict. (vi) *41 test assemblies touched an oracle pilot*: pre-registered clean
check agrees.

**Q5. How can a positive control be designed?** *Resolved if* the same training and replay pipeline, given a feature
known to carry the answer, produces a large cost drop (otherwise the pipeline could hide a real signal). Two
controls: the hindsight-optimal order (lower bound, already reported: 416 s vs 7,202 s on test) and a ranker that
sees the logged straight-pull outcome as an input (label leak by design), trained exactly like GNN-Surv in CV (§4.3).

**Q6. What experiment should have come before the large runs?** The data to compute the pull-first baseline existed
from run 04 on (every label stores the pre-check outcome and time separately). Replaying it would have taken seconds
and would have reframed the project before the campaign's training budget was spent. Lesson recorded in §4.1.

**Q7. If the result is null, what can still be learned?** Criteria: the null is informative if the cost gap can be
attributed. Attribution so far: (a) dispatch, not ordering, holds most of the avoidable cost (§4.1); (b) whether the
remaining confident timeouts are model error or planner noise (§4.2); (c) whether the error grows with assembly size
(§4.4). Each of these is a concrete, testable lead rather than "the model was not good enough".

**Q8. Is the metric measuring the capability claimed?** The claim is "cost-aware ordering of expensive tight-clearance
planner queries". *Resolved if* a metric isolates states where the curved planner is needed. Finding: only 11 of
1,010 scored val states and 17 of 2,195 test states have no free straight pull (14 test assemblies), so total planner
time mainly measures avoiding a CMG-RRT launch on a blocked part. The registered secondary configuration (CMG-RRT for
every query) is the closest isolating metric: GNN-Surv / fewest contacts 0.986 [0.882, 1.100] on test. A CV check that
trains on that configuration is in §4.3. The paper now states this limitation.

## 4. Extra experiments (exploratory)

### 4.1 Pull-first dispatch (val and test replay; no training)
Script `scripts/audit_policies.py`; runs `experiments/2026-11-27_audit_policies_val/`,
`experiments/2026-11-27_audit_policies_test/`. Every cost is read from the logged label of the same (assembly, state,
part) query; the script first reproduces the registered replay totals exactly (all 12 test orderings identical; on
val, the two ASAP rows differ slightly because the registered val replay scored ASAP on the GPU, which is not
bit-reproducible, see audit phase1_1).

Policies: *per query* = registered (pre-check, then CMG-RRT on the same part, before moving on); *3 s first pass* =
registered exploratory two-pass; *pull-first* = pre-check every part in the ordering's order, stop at the first free
pull, otherwise CMG-RRT in the same order.

| split | ordering | per query (registered) | 3 s first pass | pull-first |
|---|---|---|---|---|
| val (1,010 states) | random | 6,059 | 1,146 | 595 |
| | fewest contacts | 2,275 | 757 | 594 |
| | GNN-Surv | 1,835 | 638 | 452 |
| | hindsight-optimal | 115 | 115 | 125 |
| test (2,195 states) | random | 22,186 | 3,692 | 1,855 |
| | fewest contacts | 7,202 | 2,008 | **1,207** |
| | GNN-Surv | 7,595 | 1,904 | **1,188** |
| | ASAP zero-shot / retrained | 12,387 / 11,500 | 2,597 / 2,454 | 1,691 / 1,483 |
| | hindsight-optimal | 416 | 416 | 425 |

- Pull-first / per query, same ordering: fewest contacts 0.168 [0.118, 0.226] on test (0.261 on val); GNN-Surv 0.156
  [0.108, 0.214] (0.246 val). Random with pull-first (1,855 s) is cheaper than every registered ordering.
- Under pull-first, GNN-Surv / fewest contacts: test 0.984 [0.808, 1.182] (Wilcoxon p 0.81, uncorrected): still a tie.
  On val 0.761 [0.582, 0.906] (val chose the model's config and epochs, so val favours it). GNN-Surv stays cheaper
  than random (0.640), ASAP zero-shot (0.703) and ASAP retrained (0.801) on test.
- Only 17 test states (14 assemblies) need CMG-RRT at all under pull-first; there GNN-Surv / fewest contacts is
  0.920 [0.638, 1.257] — underpowered.
- Why it matters: 81 of the failure analysis' 85 "timeout queried first" states (seed 101) had a free straight pull
  on some other part; those 81 hold 3,061 of the 3,153 s lost. Pull-first never launches CMG-RRT in such a state, so
  it removes almost all of that failure mode, for every ordering (`experiments/2026-11-25_final_failure_analysis/
  failure_analysis.json` joined with the per-state `hard` flag of the audit run).
- A live check of pull-first on val (fresh queries) is in §4.2b.

### 4.2 Test-retest of CMG-RRT outcomes (val, and test as a diagnostic)
Scripts `scripts/audit_retest.py`, `src/disasm/oracle/retest.py`; runs `experiments/2026-11-27_audit_retest_val/`,
`experiments/2026-11-27_audit_retest_test/` (summary.json). Queries whose straight pull is blocked, grouped by the
frozen GNN-Surv seed-101 prediction, re-run 3× each with new planner seeds (sha1 of the query), same oracle v2,
idle-guarded (0 left confounded, 0 errors).

| group (pull blocked) | val: queries, re-run success [95% CI] | test: queries, re-run success [95% CI] |
|---|---|---|
| logged unsolved, predicted p ≥ 0.9 | 96, 6.6% [3.5, 10.4] | 375 (all), 5.6% [3.9, 7.5] |
| logged unsolved, predicted p < 0.5 | 120 of 292, 2.5% [0.3, 5.3] | 120 of 1,179, 0.8% [0.0, 2.2] |
| logged CMG-RRT success | 95 (all), 78.6% [72.3, 84.9] | 120 of 286, 76.1% [70.0, 81.7] |

*Criterion fixed before looking:* if confident timeouts succeeded on re-run at a rate near the logged successes, the
failure would be planner noise and no ranker could fix it; if near the low-p timeouts, the model is wrong.
**Answer: the model is wrong** (5.6% vs 76%). The planner is also noticeably random on hard queries: about one in
four logged successes fails on a re-run, which bounds how well any ranker can predict CMG-RRT outcomes.

### 4.2b Live pull-first on val (fresh queries)
`scripts/live_abd.py` gained a `<method>@pf` mode (pass A: pre-check only, `cmgrrt.query(precheck_only=True)`; pass B:
CMG-RRT in the same order, charged only its CMG-RRT time). Run `experiments/2026-11-27_audit_live_val_pf/`
(250 val assemblies, seeds `audit-live`, idle-guarded, 0 confounded), summary by `scripts/audit_live_report.py`.

| method | total planner time (s) [95% CI] | complete / stuck |
|---|---|---|
| fewest contacts | 5,726 [4,318, 7,262] | 229 / 21 |
| fewest contacts, pull-first | 2,620 [1,691, 3,646] | 228 / 22 |
| GNN-Surv (seed 101) | 4,805 [3,392, 6,372] | 228 / 22 |
| GNN-Surv (seed 101), pull-first | 2,424 [1,508, 3,443] | 228 / 22 |

Pull-first / per query: 0.458 [0.338, 0.576] (fewest contacts), 0.505 [0.363, 0.648] (GNN-Surv). Live saves less than
replay, most likely because stuck disassemblies (no part removable within T) still pay every CMG-RRT query. The one-assembly
difference in stuck counts comes from different planner seeds on a stochastic planner.

### 4.3 Non-deep baseline, positive control, CMG-RRT-only training (5-fold group CV over train+val)
Script `scripts/audit_cv_extra.py`; run `experiments/2026-11-27_audit_cv_extra/` (summary.json). Same folds, inner-fold
early stopping and val-chosen GNN configs as `reports/explore/cv.md`; seeds 100–102; pooled ratio of total planner time
to fewest contacts (lower is better), mean ± sd over seeds. Point estimates (the CV saves per-fold totals only).

| ranker | pooled ratio vs fewest contacts |
|---|---|
| gradient-boosted trees, p/c order (no tuning) | 0.798 ± 0.008 |
| gradient-boosted trees, p order (BCE) | 0.835 ± 0.002 |
| GNN-Surv (campaign CV, 5 seeds, `reports/explore/cv.md`) | 0.874 |
| *positive control:* trees + logged pull outcome as input | 0.122 ± 0.002 |
| *positive control:* GNN-Surv + logged pull outcome as input | 0.130 ± 0.004 |
| CMG-RRT-only labels: GNN-Surv (p/c) | 0.883 ± 0.017 |
| CMG-RRT-only labels: GNN-BCE (p) | 0.934 ± 0.025 |
| CMG-RRT-only labels: random / hindsight-optimal | 1.683 / 0.201 |

- *Strongest non-deep baseline:* untuned trees on the same features are at least as good as the GNN. The GNN's
  message passing is not what makes the ranker work (consistent with GNN vs MLP 0.951, n.s., on test).
- *Positive control passes:* given the answer-bearing feature, the same pipeline gets within reach of the optimum,
  so the main null result is not a pipeline that cannot learn.
- *Cost modelling where costs vary:* with CMG-RRT on every query, survival p/c beats BCE p by about 5% and fewest
  contacts by about 12% in CV; the trees show the same p/c > p ordering. The cost-aware idea holds up where the
  premise (uneven query costs) holds; on the main configuration the premise rarely bites (§4.1).

### 4.4 Size shift vs a systematic blind spot
Script `scripts/audit_size_shift.py`; run `experiments/2026-11-27_audit_size_shift/` (frozen 5-seed GNN-Surv
predictions, no training). For parts whose straight pull is blocked:

| split | blocked parts queried | mean predicted p | observed success | share predicted p ≥ 0.9 | success when p ≥ 0.9 |
|---|---|---|---|---|---|
| train (in-sample) | 4,153 | 0.57 | 13.0% | 7.8% | 39.2% |
| val | 763 | 0.62 | 12.5% | 11.9% | 35.2% |
| test (exploratory) | 2,809 | 0.61 | 10.2% | 11.9% | 28.8% |

The over-prediction for blocked parts is present **on the training assemblies**, so the root cause is not the size
shift but features that cannot see whether a pull is blocked (overall calibration looks good, ECE 0.02–0.03, because
blocked parts are a minority). The shift adds exposure: 77% of test blocked queries are in 9–12-part assemblies, and
78% of the 375 confident test timeouts come from them. The paper's "plausible cause (not tested): shift" is replaced
by this tested account.

### 4.5 Battery-module case study (procedural, not real CAD)
`scripts/make_battery_modules.py` (env `battgen`, exact mesh booleans, seed 0) builds 8 modules of 8–12 parts (tray,
two cell holders, 3–6 cylindrical cells, bus bars, lid, 0–2 bolts), all watertight, written to
`data/raw/battery_modules/` (gitignored; regenerate with the script). Live run `experiments/2026-11-27_audit_battery_live/`
(idle-guarded, 0 confounded, paths saved).

| method | total planner time over 8 modules (s) [95% CI] |
|---|---|
| outside-in | 3,758 [2,933, 4,699] |
| random (1 seeded shuffle) | 2,522 [1,667, 3,335] |
| fewest contacts | 1,209 [630, 1,785] |
| GNN-Surv (mean of 5 seeds) | 1,125 [474, 1,879] |
| fewest contacts, pull-first | 41 [21, 67] |
| GNN-Surv seed 101, pull-first | 76 [48, 106] |

Every ordering fully disassembled all 8 modules. GNN-Surv / fewest contacts 0.930 [0.535, 1.425] (n = 8,
underpowered); / random 0.446; pull-first cuts 96%. Successes were almost all straight pulls (CMG-RRT found 15 of the
444 removals in GNN-Surv's six runs). The oracle has no gravity or fixtures, so it may pull the tray off the bottom before the cells
come out; the same limitation applies to the main data.

## 5. Repo, code and methodology
| check | criterion | result |
|---|---|---|
| tests | full suite passes | 39 passed (36 existing + 3 new for the audit replay policies), `env -u PYTHONPATH PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest` |
| registered numbers reproduce | re-scoring the frozen checkpoints on saved labels gives the registered totals | all 12 test replay totals identical (`audit_policies_test/stdout.log`) |
| survival loss and p, c | match the paper's equations | checked by reading `src/disasm/models/ranker3.py` (event bin by `searchsorted`, censored = bins with right edge ≤ censoring time; trapezoid c) |
| inference | README shows how to run a trained model on an assembly | added `scripts/rank_assembly.py`; it reproduces the logged live p and c for 01310 (0.967/1.33 s, 0.904/3.34 s) |
| checkpoints and data links | release assets exist | v1.1-final: checkpoints tarball, SHA256SUMS, split (checked with `gh release view`) |
| repo public | visibility | PUBLIC |
| commit history | meaningful, single author identity | 180+ commits by AaronChandler976 (one display-name variant); campaign autosave commits are labelled as such |
| demo numbers | slide and paper agree | they do: the live query took 19.5 s, the demo re-run 18.4 s (disassembly totals 20.5 s and 19.3 s); the old slide's "parts 5–7" meant parts 5 and 7 (fixed) |
| README | structure, environment, training/eval/inference, checkpoints, data links | complete; added inference, audit commands, ATA link, a note on the legacy repo name |
| oracle edits | adapter change documented, default unchanged | `precheck_only` flag added to `cmgrrt.query`/`query_v2` (default False); `live_abd.py --raw-dir` and `@pf` (defaults unchanged) |

## 6. Course requirements
| deliverable | requirement | status |
|---|---|---|
| Talk (Dec 3, 10 min) | course flow: application → landscape → what we did → experiments & ablations → insights/negative results; visual, not text-heavy | new 19-slide deck follows the flow (sections Problem, Landscape, Method, Results, Insights); speaker notes ≈ 8 min spoken + video |
| Paper (Dec 15, 50 pts) | LaTeX conference format, structure, abstract 150–250 words, vector graphics, failure analysis | IEEEtran, 7 pages, all sections present, abstract ≈ 230 words, all plots vector PDF; **video link still a placeholder** |
| Repo (30 pts) | public, README, reproducible, commits | met (§5) |
| Video (20 pts) | ≤ 2 min | out of scope for this audit at Aaron's request; `video/demo.mp4` (112.8 s) exists, link not yet inserted |

## 7. Slides
The old deck was a plain `dove` theme with bullet lists and tables on most slides. The new deck (`talk/main.tex`):
Fira Sans, one accent color system matching the figures (ours blue, ASAP orange, untrained gray), a large number or a
figure on every content slide, at most three short text items per slide, source footers in small gray type, a QR code
to the repo, and the old tables moved to figures (forest plot for the ablations, bar charts, the survival curve, a
rendered demo strip). New figures: `scripts/talk_figures.py` (from saved outputs only) and `scripts/talk_hero.py`
(renders from the logged CMG-RRT path). Exploratory results carry an orange "EXPLORATORY, post-hoc" tag.
`talk/speaker_notes.md` is rewritten slide by slide with target times and likely questions.

## 8. Final check (2026-11-27, 05:00 PT)
- **Registered result unchanged.** `reports/final_eval/` and the test marker were not touched; every new test number
  is tagged exploratory in the report, paper (§IV "Post-hoc audit") and slides.
- **Every new number traces to a run folder** listed above; the slides' footers and the paper cite them.
- **Builds.** `talk/main.pdf` (22 slides) and `paper/main.pdf` (7 pages) compile with tectonic without errors; the
  remaining warnings are under/overfull boxes of a few points.
- **Tests.** 39 passed.
- **Provenance note.** The audit runs record `git_hash.txt` = 1e56ec5 with a dirty tree (`load_info.txt` has
  `git_dirty`); the code they ran is exactly what commits 52e14b2 and 9f928b1 added (no later code change).
- **Branch.** All work is on the local branch `audit/final-review` (6 commits on top of `main`); nothing is pushed.

### Still open (Aaron)
1. Approve pushing `audit/final-review` and merging it into `main` (normal merge, as in the campaign).
2. Video: rework, upload, and put the link in `paper/main.tex` (`\videourl`) and `README.md` (out of scope here).
3. Rehearse with `talk/speaker_notes.md` (≈ 9 min with the video) and upload `talk/main.pdf` to Canvas after the talk.
4. Optional: add a one-line GitHub repository description.
