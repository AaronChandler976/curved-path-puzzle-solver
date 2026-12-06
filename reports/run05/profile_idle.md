# Run 05: ranker latency and memory (val states)

Script `scripts/profile_rankers.py`; raw `experiments/2026-12-06_profile_idle/profile.json`; load at start/end in `experiments/2026-12-06_profile_idle/load_info.txt`. 200 val states (seeded sample); median over repeats. Busy samples during the run: 7/57 (busy_frac 0.123; idle_samples.jsonl; the load average rises during the 24-thread benchmark because that load is ours).

**What is timed:** the model forward pass only, on inputs already collated into tensors (median over repeats; batch 1 = one state per forward, 100 repeats; batched = all 200 sampled states in one forward, 30 repeats, divided by the state count). Not included: building the state's contact-graph features (timed separately: **2.45 ms** per state, median of 50, from the per-assembly contact graph that is computed once per assembly and cached), the per-assembly contact graph itself, PointNet's point-cloud sampling, and ASAP's point-cloud sampling and redmax contact graph (both per assembly, once).

| model | params | CPU 1 thread, batch 1 (ms/state) | CPU 24 threads, batch 1 | CPU 24 threads, batched (ms/state) | GPU batch 1 (ms/state) | GPU batched (ms/state) | GPU peak mem, batched (MB) | planner s saved / state vs fewest_contacts (val, descriptive) |
|---|---|---|---|---|---|---|---|---|
| mlp_bce | 22,337 | 0.04 | 0.08 | 0.002 | 0.08 | 0.0004 | 10 | +0.07 |
| mlp_survival | 22,792 | 0.04 | 0.08 | 0.002 | 0.08 | 0.0004 | 10 | +0.25 |
| gnn_bce | 23,105 | 0.08 | 0.20 | 0.003 | 0.17 | 0.0009 | 11 | +0.37 |
| gnn_survival | 32,392 | 0.12 | 0.30 | 0.006 | 0.24 | 0.0013 | 11 | +0.44 |
| gnn_survival_tail | 88,072 | 0.10 | 0.21 | 0.005 | 0.17 | 0.0010 | 13 | +0.63 |
| pn_gnn_survival | 61,192 | 1.91 | 0.84 | 1.117 | 0.23 | 0.0267 | 904 | +0.59 |
| asap_retrained | 1,703,681 | 6.97 | 2.40 | 5.013 | 0.74 | 0.1904 | 3849 | -0.86 |
| asap_zs | 1,703,681 | 6.93 | 2.65 | 4.926 | 0.71 | 0.1949 | 3849 | -1.26 |

**Rule outcome (note added by hand after the script ran, 2026-12-06):** busy_frac 0.123 > 0.05, so by the CLAUDE.md rule for single timed runs these timings are **CONFOUNDED**, as in the 2026-11-25 run. Unlike that run, outside load crossed the 0.5-core threshold in 4 of the 7 busy samples (max 0.62 cores; top outside processes were the desktop session's firefox and gnome-shell); the other 3 came from the load-average criterion (`experiments/2026-12-06_profile_idle/idle_samples.jsonl`). The paper's latency table still cites the 2026-11-25 run. The numbers agree with it to within 0.02 ms on CPU 1 thread and GPU batch 1 for GNN-Surv and MLP-Surv. `load.log` shows `exit=126`: `profile_rankers.py` rewrites `cmd.txt` in its outdir with a second line, which the wrapper then tried to run after the profile finished. The profile itself completed (see `stdout.log`).
