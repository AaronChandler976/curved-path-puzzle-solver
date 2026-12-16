# Cost-Aware Query Ordering for Assembly-by-Disassembly with a Tight-Clearance SE(3) Planner

CMPE 258 Deep Learning (Fall 2026, San José State University), Option 1 (train + deploy). Solo project by Aaron Chandler.

**Paper:** [`paper/main.pdf`](paper/main.pdf) · **Talk:** [`talk/main.pdf`](talk/main.pdf) ·
**Demo video:** [youtu.be/K9GC0Rqp0jA](https://youtu.be/K9GC0Rqp0jA) · **Final results:** [`reports/final_eval/REPORT.md`](reports/final_eval/REPORT.md) ·
**Final audit:** [`reports/final_audit/REPORT.md`](reports/final_audit/REPORT.md)

(The repository name comes from the proposal-stage topic, curved-path puzzles; the project moved to mechanical CAD
assemblies after the proposal feedback.)

## What this is
Robotic disassembly needs a removal sequence for a real product. Assembly-by-disassembly finds one by asking a
motion planner, one part at a time, *"can this part come out?"*. With the tight-clearance SE(3) planner
[CMG-RRT](https://github.com/TAU-CGL/cmg-rrt), a query takes anywhere from 0.04 s (a straight pull) to a 30 s
timeout, and a timeout does not prove the part is stuck. The order of queries therefore decides the planning cost.

We train a **graph neural network with a discrete-time survival head** over each state's contact graph. It predicts,
for every part, the probability that the planner succeeds within T (p) and the expected query time cost (c, where a
timeout costs the full T). Parts are queried in descending p/c. The new quantity is c, learned from the times of
successful queries. Unsolved queries enter training as censored at T, but with one fixed budget for every query that
term equals the timeout term of binary cross-entropy, so it changes nothing for p. Earlier learned guidance (Cebulla et al., ICRA 2023;
[ASAP](https://github.com/yunshengtian/ASAP), ICRA 2024) ranks parts by predicted removability alone. Cebulla et al. count all removal tests and report total
planning time, but model no per-test cost.

## Results (test set, 347 fresh assemblies, pre-registered, evaluated once)
Total planner time in seconds. Replay re-uses logged query costs; live runs fresh CMG-RRT queries over full
disassemblies. Trained models are 5-seed means. Full tables, CIs and tests: `reports/final_eval/`.

| ordering | replay | live |
|---|---|---|
| random | 22,186 | 26,464 |
| ASAP zero-shot (released weights) | 12,387 | 26,667 |
| ASAP retrained on our labels | 11,500 | 23,212 |
| outside-in | 9,130 | 23,239 |
| **fewest contacts** (best heuristic, chosen on val) | **7,202** | **23,002** |
| MLP-BCE / MLP-Surv | 7,672 / 7,983 | 21,139 / 20,827 |
| GNN-BCE (removability only) | 8,563 | 20,131 |
| **GNN-Surv (ours)** | **7,595** | **21,038** |
| GNN-Surv-Tail / PN-GNN-Surv | 7,415 / 7,771 | 19,885 / 20,805 |

- **Pre-registered decision:** GNN-Surv does **not** beat fewest contacts. Replay ratio 1.055 [0.887, 1.257], Holm
  p 0.43; live 0.915 [0.819, 1.015], Holm p 0.13.
- **Against ASAP:** GNN-Surv is cheaper than both ASAP models in replay (0.613 and 0.660) and live (0.789 and 0.906).
- **Survival vs BCE:** the survival (cost-aware) head is cheaper than BCE (removability) ordering with the same GNN in
  the main replay analysis (0.887 [0.785, 0.999], Holm p 6e-7), but not robustly across evaluations.
- **Why it loses to the heuristic:** a few confident timeouts on larger, unseen assemblies (`failure_analysis.md`).
- **Biggest practical win (exploratory, not learned):** query every part with a 3 s budget first. Replay cost falls
  72–79% for every ordering replayed, and about 50% live for the two orderings run with it.
- **Ranker cost:** about 2.5 ms per state on one CPU thread (32k parameters).

**Final audit (post-hoc, exploratory; [`reports/final_audit/REPORT.md`](reports/final_audit/REPORT.md)).**
- The strongest baseline the registered comparison left out is non-learned: run the straight-pull check on every part
  before any CMG-RRT query ("pull-first"). Replayed on test it cuts fewest contacts from 7,202 s to 1,207 s and
  GNN-Surv from 7,595 s to 1,188 s; only 17 of 2,195 test states need CMG-RRT at all. Live on validation: −54%.
- The confident timeouts are model errors, not planner luck: re-run with new seeds, 5.6% of them succeed (375 test
  queries). The model over-predicts success for parts whose pull is blocked, even on its training data.
- In 5-fold CV on train+val: boosted trees on the same features match the GNN (0.80 vs 0.87 of fewest contacts); a
  positive control with the pull outcome as input reaches 0.13; when every query runs CMG-RRT, the cost-aware GNN
  reaches 0.88 vs 0.93 for its BCE twin.
- A procedural battery-module case study (8 modules, not real CAD): every ordering disassembles all of them;
  pull-first saves 96%.

## Evidence for each function
Every major function is evaluated with logged metrics or a demo. The paper's Table "Every intervention evaluated on
the test set" (Sec. IV) puts all ablations and their effects, null results included, in one place.

| function | evidence | where |
|---|---|---|
| Oracle: straight-pull pre-check, then CMG-RRT, with path validation | 123 of 124 earlier misses solved; path-invalid successes of the original adapter found and fixed; elk 4 h negative result | [`reports/run04/oracle_v2.md`](reports/run04/oracle_v2.md), [`reports/run04/REPORT.md`](reports/run04/REPORT.md) |
| Data: states from verified disassemblies, planner labels | 41,913 labelled queries on 2,022 assemblies; frozen split; pre-registration committed before training | [`reports/run04/labels_v2.md`](reports/run04/labels_v2.md), [`docs/PREREG_run05.md`](docs/PREREG_run05.md) |
| Ranker: GNN with survival head (p and c) | replay and live totals with 95% CIs and Holm-corrected tests; C-index, ECE | [`reports/final_eval/REPORT.md`](reports/final_eval/REPORT.md), [`reports/final_eval/live.md`](reports/final_eval/live.md) |
| Ablations: GNN vs MLP, survival vs BCE, PointNet, tail loss | all on test, 5 seeds each | [`reports/final_eval/REPORT.md`](reports/final_eval/REPORT.md) |
| Baselines: random, outside-in, fewest contacts, ASAP zero-shot and retrained, hindsight-optimal | same tables, replay and live | [`reports/final_eval/`](reports/final_eval/) |
| Live full disassembly | 17,697 runs on 347 test assemblies, none left confounded | [`reports/final_eval/live.md`](reports/final_eval/live.md) |
| Budget and pull-first dispatch (exploratory) | replay on test, live on validation | [`reports/final_eval/REPORT.md`](reports/final_eval/REPORT.md) §3, [`reports/final_audit/REPORT.md`](reports/final_audit/REPORT.md) §4.1 |
| Failure analysis | cost breakdown, planner test-retest with new seeds | [`reports/final_eval/failure_analysis.md`](reports/final_eval/failure_analysis.md), [`reports/final_audit/REPORT.md`](reports/final_audit/REPORT.md) |
| Latency and memory | forward-pass profile per model (the run is flagged confounded by the idle guard; see the file) | [`reports/run05/profile.md`](reports/run05/profile.md) |
| Inference on one assembly | `scripts/rank_assembly.py` on test assembly 01310 (GNN-Surv seed 101, parts 0–4 and 6 removed): part 7 p=0.967, c=1.33 s; part 5 p=0.904, c=3.34 s, matching the logged live run | [`experiments/2026-12-06_rank_01310/`](experiments/2026-12-06_rank_01310/) |
| Working demo | a curved removal in test assembly 01310, rendered from the logged path; demo video | [`experiments/2026-11-26_demo_01310/`](experiments/2026-11-26_demo_01310/), [video](https://youtu.be/K9GC0Rqp0jA) |

**Open-source methods used.** CMG-RRT (arXiv 2026) is the planner inside every compared method, run unmodified through
our collision adapter and tested on its own (adapter comparison, elk). ASAP (ICRA 2024) is the learned method compared
directly, zero-shot and retrained. Assemble Them All supplies the data and is not counted as a method.

## Repository layout
```
src/disasm/oracle/   CMG-RRT adapter (exact union SDF), straight-pull pre-check, oracle v2, path validation
src/disasm/data/     contact graph + features, point clouds, penetration allowance
src/disasm/models/   MLP / GNN / attention encoders, survival head, PointNet, tail and ListNet losses, ASAP training
src/disasm/eval/     replay, statistics (bootstrap, Hodges–Lehmann, Wilcoxon, Holm, C-index, ECE)
src/disasm/util/     idle guard (timing hygiene), planner slots, run logging
scripts/             one CLI per step (all take --help)
configs/             final_frozen.yaml (every test checkpoint + sha256), final_methods.json
docs/                PLAN.md, PREREG_run05.md (pre-registration), PREREG_addendum.md, course texts
reports/             per-run reports (run02–run05, explore, final_eval) and campaign logs and audits
experiments/         one folder per run: cmd.txt, git_hash.txt, logs, small results (large files are not in git)
paper/ talk/ video/  final report (LaTeX), slides (Beamer; figures from scripts/talk_figures.py, talk_hero.py), demo video script
tests/               pytest
```

## Environment
Ubuntu, Python 3.11, PyTorch with CUDA 12.8 (RTX 5070 Ti), PyG. No sudo is needed.
```bash
conda create -n disasm python=3.11 -y && conda activate disasm
pip install torch --index-url https://download.pytorch.org/whl/cu128
pip install torch_geometric trimesh rtree scikit-learn scipy pyyaml matplotlib imageio threadpoolctl spatialmath-python pymcubes tqdm
# CMG-RRT (MIT) as a third-party clone, never edited in place (our adapter lives in src/disasm/oracle):
git clone https://github.com/TAU-CGL/cmg-rrt external/cmg-rrt
pip install -e external/cmg-rrt/src/quicksdf -e external/cmg-rrt/src/taucgl-sdf -e external/cmg-rrt/src/taucgl-rrt
pip install -e .            # this package (src/disasm)
# ASAP baseline (separate env, for its redmax contact graph): see reports/run04/DECISIONS.md #9
# LaTeX and video tools: conda create -n paper -c conda-forge tectonic ffmpeg
```
`environment-disasm.yml` lists the exact package versions used (`conda env create -f environment-disasm.yml`, then the
three local CMG-RRT packages and `pip install -e .` as above; `quicksdf` is a C++ extension built with CMake, see
`external/cmg-rrt/src/quicksdf/README.md`). On machines where ROS sets `PYTHONPATH`, prefix
commands with `env -u PYTHONPATH`. Tests: `env -u PYTHONPATH PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest`.

## Data
Assemblies come from the Assemble Them All / ASAP Fusion 360 dataset (`data/raw/multi_assembly/`, download per the
[ATA repository](https://github.com/yunshengtian/Assemble-Them-All)). The procedural battery modules of the audit are
regenerated with `conda run -n battgen python scripts/make_battery_modules.py` (env: `pip install trimesh==4.5.3
manifold3d==3.0.1`). Labels (`data/labels/pilot_v2/`, 41,913 queries) and processed graphs are not in git because of their
size. The frozen split `data/splits/v2_split.json` and the test marker are in git. Checkpoints, the split and the planner
labels are published as the GitHub release v1.1-final (see below). To get the labels, download `labels_pilot_v2.tar.gz`
from the release, check it against `SHA256SUMS`, and extract it into `data/labels/pilot_v2/`:
`mkdir -p data/labels/pilot_v2 && tar -xzf labels_pilot_v2.tar.gz --strip-components=1 -C data/labels/pilot_v2`.
The labels are derived from the Fusion 360 Gallery Dataset and may be used only for non-commercial research under its
licence (see `LABELS_LICENSE.md` in the archive); the repository's MIT licence does not cover them.

## How to run
Each step writes `experiments/<date>_<name>/` with the command, git hash, load info and logs. Inputs that are not in
git or in the release must be regenerated by the earlier steps or downloaded: the raw assemblies (`data/raw/`), the
labels (`data/labels/pilot_v2/`, step 1), the processed graphs (`data/processed/run05/`, step 2), the redmax contact
graphs (`scripts/asap_contact_graphs.py`, env `asap`), the run 04 pool files `source.json` and `allowance.json`
(`experiments/2026-11-23_run04_t6_pool/`, built in run 04 T6; see `reports/run04/data_pool.md`) and the demo frames used by `video/build_video.sh` (step 6). The
checkpoints come from the release.
```bash
# 1. labels (timed; idle-guarded; 10 planner workers; ~12 h)
python scripts/label_abd.py --outdir experiments/<d>_label --labels-dir data/labels/pilot_v2 --oracle v2 --detector exact \
  --T 30 --workers 10 --groups 3-12 --idle-wait 300 --max-reruns 2   # full command: experiments/2026-11-24_run04_label_v2/cmd.txt
# 2. split + graphs (train/val only)
python scripts/build_split_v2.py --source-file experiments/2026-11-23_run04_t6_pool/source.json --seed 0
python scripts/build_dataset_v2.py --splits train,val --clouds
# 3. training (registered grid, 5 seeds per variant, val selection)
python scripts/train_v2.py --variant gnn_survival --outdir experiments/<d>_train
python scripts/train_asap_v2.py --outdir experiments/<d>_train --redmax experiments/2026-11-24_run05_redmax/asap_graphs.jsonl
# 4. evaluation (val; the test evaluation runs once and is guarded by data/splits/.v2_test_evaluated)
python scripts/eval_v2.py --split val --methods configs/final_methods.json \
  --redmax experiments/2026-11-24_run05_redmax/asap_graphs.jsonl --outdir experiments/<d>_val --md val.md --fig-dir figs
# 5. live disassembly with any ordering (fresh planner queries)
python scripts/live_abd.py --assemblies ids.json --outdir experiments/<d>_live --methods fewest_contacts,gnn_survival#s101 \
  --model-spec experiments/2026-11-24_final_eval_live/model_spec.json --oracle v2 --save-paths
# 6. inference: rank the parts of one assembly state with a trained checkpoint (add --plan to also query the oracle)
python scripts/rank_assembly.py data/raw/multi_assembly/multi_assembly/01310 \
  --ckpt experiments/2026-11-24_run05_train/gnn_survival/seed101/best.pt --removed 0,1,2,3,4,6
# 7. final-audit analyses (exploratory): dispatch policies, planner test-retest, CV extras, live pull-first (method@pf)
python scripts/audit_policies.py --split val --outdir experiments/<d>_policies_val
python scripts/audit_retest.py prepare --split val --outdir experiments/<d>_retest && python scripts/audit_retest.py run --outdir experiments/<d>_retest
python scripts/audit_cv_extra.py --outdir experiments/<d>_cv_extra
# 8. demo render (from a live run with saved paths)
python scripts/render_demo.py --live-dir experiments/2026-11-26_demo_01310 --aid 01310 --method "gnn_survival#s101" --out demo --hd
```

## Checkpoints
The 50 frozen checkpoints (10 variants × 5 seeds) are listed with sha256 in `configs/final_frozen.yaml`. They are
published with the v2 split as release
[v1.1-final](https://github.com/AaronChandler976/curved-path-puzzle-solver/releases/tag/v1.1-final)
(`checkpoints_final_frozen.tar.gz`, extract at the repo root; `SHA256SUMS`).

## How the project was run
Work was done in logged runs with pre-registration (`docs/PREREG_run05.md`), an idle guard for all timed planner
work, and an independent audit after every phase (`reports/campaign/AUDITS/`). Every number in the reports links to
the run folder that produced it.

## License and credits
Our code is released under the MIT License (see `LICENSE`). Third-party code and data keep their own licenses:
CMG-RRT (MIT, TAU-CGL), ASAP and Assemble Them All (see their repositories). CMG-RRT is used unmodified, through our collision
adapter; `patches/README.md` lists any patches.
