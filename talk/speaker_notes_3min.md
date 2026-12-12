# Cue notes, 3-minute makeup talk (`main_3min.tex`, 7 slides)

Makeup presentation, Team T02, on Zoom with screen share. Assume the 3 minutes include setup and the cut-off is hard.
Aim for **about 2:45 of talking**. Seven slides is a lot for 3 minutes, so move on as soon as the one idea is said.

These are cues, not a script (reading is graded). Look at the picture, say the idea in your own words, and point at
the one number. Every number is already on the slide.

Before your slot: PDF open in full-screen mode, other windows closed, camera and mic on, Zoom "Share screen" one
click away.

| # | Slide | Time | Cues |
|---|-------|------|------|
| 1 | Title | 0:08 | Name. Robots taking products apart, e.g. a battery module. Which part do you try next? |
| 2 | Disassembly | 0:20 | One part at a time: bolts, lid, bus bar. Each step asks "can this part come out?" Cheapest test: **straight pull**, slide along an axis, check collisions. 0.03 s, works 82% of the time |
| 3 | Blocked | 0:25 | Pull blocked (bus bar on top). Then the **oracle** calls **CMG-RRT**, a motion planner that can rotate the part. Sometimes finds a curved path (2%). Often times out at 30 s (16%), and a timeout proves nothing |
| 4 | Order matters | 0:25 | Each step stops at the first part that comes out. Bad order: two timeouts first, 60 s. Good order: 0.03 s. Time is spent on the parts you try *before* the right one. Five orderings: random, fewest contacts, ASAP, mine, hindsight best |
| 5 | What's new | 0:30 | Prior GNNs (Cebulla, ASAP) predict *whether*, rank by p. Mine also predicts **cost** c and ranks by p over c. **Censored**: a timeout only says "not by 30 s", so the loss uses only that, never "impossible" |
| 6 | Test result | 0:25 | Fresh 347-assembly test set, pre-registered, run once. Beats random and ASAP. Vs fewest contacts the CIs include 1: **no significant win**. Say it plainly |
| 7 | Pull-first | 0:30 | Exploratory. Try every straight pull before any planner run: same fewest-contacts order, -83%. GNN still ties. Not my idea: Cebulla checks fixed directions first, SBDP tries translations first. Next: blocking-direction features, 0.889 to 0.512, cross-validation only. "Thank you" |

Total: 2:43.

## If you run long
- Slide 4: skip the list of orderings, just say "I compare five orderings".
- Slide 7: say only the -83% and "next: blocking features".

## Numbers to know cold (if asked)
- Test ratio vs fewest contacts: replay 1.055 [0.89, 1.26], live 0.915 [0.82, 1.02].
- Vs ASAP: 34-39% cheaper in replay, 9-21% live (live ratios 0.789 zero-shot, 0.906 retrained).
- Why it ties: 85 test states where the model queried a timeout first cost +3,153 s, almost its whole gap.
- Pull-first dispatch (test replay, exploratory, `reports/final_audit/REPORT.md` §4.1): same fewest-contacts order,
  per-query dispatch 7,202 s vs pull-first dispatch 1,207 s (0.168, the -83%); GNN 7,595 s to 1,188 s; GNN vs
  fewest contacts under pull-first 0.984 [0.81, 1.18]. Live on 250 validation assemblies: 0.458 of per-query time.
  Only 17 of 2,195 test states have no free straight pull.
- Blocking features (cross-validation on train+val only, no test run): GNN 0.889 to 0.512 of fewest contacts' time;
  untrained fewest-blocked-rays ORDER 0.558 of the fewest-contacts order under per-query dispatch, 0.698 when both
  orders run under pull-first dispatch (`reports/explore_dbg/REPORT.md`). So 0.698 compares two orders with pull-first
  held fixed; the -83% compares two dispatch policies with the order held fixed. Not the same experiment.
- Survival vs BCE head: 0.89 in replay, but not live and not for the MLP, so not robust.
- If asked "is cost-aware ordering new?": not in general. Bradley & Roy (CoRL 2022) order task-and-motion-planning
  queries by learned success and cost, without censored timeouts; Jiang 2026 orders checks by p/c. New here is doing
  it for disassembly queries with censored timeouts.
- Cebulla 2023 counts all removal tests and reports total time, but has no per-test cost model and no timeouts.
- Ranker: 2.5 ms per state, 32k parameters.
- The module pictures are a procedural battery module from the repo's generator, not real product CAD.
