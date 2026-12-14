# Cue notes, 3-minute makeup talk (`main_3min.tex`, 11 slides)

Makeup presentation, Team T02, on Zoom with screen share. Aim for **about 2:50 of talking**. Eleven slides in 3 minutes
means roughly one idea per slide, 15-20 s each. If the 3 minutes include setup, skip slide 11 (see below).

Cues, not a script (reading is graded). The slides carry almost no text on purpose: look at the picture and say the
idea in your own words.

Before your slot: PDF open in full-screen mode, other windows closed, camera and mic on, Zoom "Share screen" one
click away.

| # | Slide | Time | Cues |
|---|-------|------|------|
| 1 | Title | 0:06 | Name and title |
| 2 | Why take things apart | 0:12 | Recycling: robots take products apart to recover parts and materials. Reverse engineering: run a disassembly sequence backwards and you get an assembly sequence |
| 3 | Straight pull | 0:15 | Real CAD assemblies. One part at a time. First try the cheap check: slide it straight out |
| 4 | Curved path | 0:20 | Blue part runs into the gray one. Then CMG-RRT, a motion planner, searches for a path that also rotates. Up to 30 s, and a timeout tells you nothing |
| 5 | Order | 0:18 | A and B time out, C comes out. Bad order: 60 s. Good order: almost nothing. Each step stops at the first part that comes out |
| 6 | Ranking | 0:20 | State becomes a graph of which parts touch. A ranker puts the parts in order. Random, a heuristic (fewest contacts), or a learned GNN that predicts p, the chance a part comes out |
| 7 | What's new | 0:22 | I also predict c, how long the planner will take. It learns from when each part came out, and a timeout counts as the full 30 s. A is likely but slow, C is less likely but instant, so p over c tries C first |
| 8 | Result | 0:20 | Real planner runs on 347 unseen test assemblies. Beats random and ASAP. Same as fewest contacts within the error bars: no significant win. Say it plainly |
| 9 | Pull-first | 0:20 | Check every part's straight pull before running any planner. Each order drops to about a sixth of its own time (-83%), and they still tie |
| 10 | New graph features | 0:20 | We added new graph features: cast rays from each part, record which directions are blocked, give that to the GNN. Time vs fewest contacts falls from 0.89 to 0.51 |
| 11 | Next | 0:10 | Easy data. Test the features on the test set. Pull-first plus learned order. Real products. "Thank you" |

Total: about 2:50.

## If you run long
- Skip slide 11: end on slide 10 with "next step is testing that on the held-out set. Thank you."
- Slide 6: say only "a ranker orders the parts: a heuristic or a learned GNN".

## Numbers to know cold (if asked)
- Slide 8 is live (fresh planner runs, whole disassemblies); slide 9 is replay (logged answers on 2,195 fixed test
  states), so their seconds differ; slide 9 is shown as % of each order's own one-at-a-time time. Mine vs fewest
  contacts is a tie in both: live 0.915 [0.82, 1.02], replay 1.055 [0.89, 1.26].
- Slide 8 is the **live** run: every ordering actually drove the real planner from scratch on 347 test assemblies
  (`reports/final_eval/live.md`). Totals (1000 s, 95% CI): mine (GNN-Surv) 21.0 [16.7, 25.8], fewest contacts
  23.0 [18.6, 27.6], ASAP (retrained on our data) 23.2 [18.5, 28.4], random 26.5 [21.8, 31.2].
- Ratio vs fewest contacts: live 0.915 [0.82, 1.02]; replay 1.055 [0.89, 1.26]. Both CIs include 1, so no win.
  Replay = score an ordering by looking up answers the planner already logged for every state and part (cheap,
  no new planner runs). Live = run the planner fresh (the real test).
- Vs ASAP: 34-39% cheaper in replay, 9-21% live (live ratios 0.789 zero-shot, 0.906 retrained).
- Slide 9 (test replay, exploratory, `reports/final_audit/REPORT.md` §4.1): same order, one-at-a-time vs pull-first
  dispatch: fewest contacts 7,202 s -> 1,207 s (0.168, the -83%); mine 7,595 s -> 1,188 s; mine vs fewest contacts
  under pull-first 0.984 [0.81, 1.18]. Live on 250 validation assemblies: 0.458 of one-at-a-time time.
  Only 17 of 2,195 test states have no free straight pull. Not a new idea: Cebulla 2023's tester checks fixed
  directions first; SBDP 2025 tries translations before rotations.
- Slide 10 (5-fold CV on train+val only, no test run, `reports/explore_dbg/REPORT.md`): GNN 0.889 -> 0.512 of
  fewest contacts' time (0.500 with blocking edges). The 0.698 that also appears there is a different comparison:
  an untrained blocking-feature order vs the fewest-contacts order, both under pull-first.
- "Is cost-aware ordering new?" Not in general: Bradley & Roy (CoRL 2022) order task-and-motion-planning queries
  by learned success and cost. New here: a learned per-query time cost c for disassembly removal queries, ranked
  by p/c. The censored survival head is how c and p are trained; with the fixed 30 s budget its timeout term
  equals BCE's, so "timeout is not never" is not a contribution by itself. Cebulla 2023 and ASAP predict
  removability and rank by p alone.
- Survival vs BCE head: 0.89 in replay, but not live and not for the MLP, so not robust.
- Ranker: 2.5 ms per state, 32k parameters.
