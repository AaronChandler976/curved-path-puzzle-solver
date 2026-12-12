# Cue notes, 3-minute makeup talk (`main_3min.tex`, 5 slides)

Makeup presentation, Team T02, on Zoom with screen share. Assume the 3 minutes include setup and the cut-off is hard,
so aim for **2:30 of talking**, which leaves about 30 s to share the screen.

These are cues, not a script (reading is graded). Look at the picture, say the idea in your own words, and point at
the one number. Every number is already on the slide.

Before your slot: PDF open in full-screen mode, other windows closed, camera and mic on, Zoom "Share screen" one
click away.

| # | Slide | Time | Cues |
|---|-------|------|------|
| 1 | Title | 0:10 | Name. Robots taking products apart. One question: which part to ask about next |
| 2 | Every step asks | 0:30 | Loop: ask planner "can part *i* come out?", remove, repeat. Recycling, repair, batteries. Median answer 0.03 s. Timeout 30 s, ~1,000x more, and proves nothing |
| 3 | What is new | 0:40 | Left box: Cebulla, ASAP already use a GNN for *whether*, rank by p. New: also predict **cost c**, timeout = **censored** ("not by 30 s"). Try parts by p over c. Ask, remove, repeat |
| 4 | Test result | 0:40 | Fresh 347-assembly test set, pre-registered, run once. Far below random, well below ASAP. Vs fewest contacts the CIs include 1: **no significant win**. Say it plainly |
| 5 | Takeaways | 0:30 | Beats ASAP (34-39% replay, 9-21% live). Ties the heuristic: confident timeouts on blocked parts. Biggest saving not learned: 3 s first pass, -72%, exploratory. Next: pull-check first. QR = code. "Thank you" |

Total: 2:30.

## If you run long
- Slide 3: one sentence ("prior work learns whether a part comes out, I also learn what asking costs").
- Slide 5: skip the -72% line.

## Numbers to know cold (if asked)
- Test ratio vs fewest contacts: replay 1.055 [0.89, 1.26], live 0.915 [0.82, 1.02].
- Vs ASAP live: 0.789 (zero-shot), 0.906 (retrained).
- Why it ties: 85 test states where the model queried a timeout first cost +3,153 s, almost its whole gap.
- Survival vs BCE head: 0.89 in replay, but not live and not for the MLP, so not robust.
- Two-pass budget: about -50% live, -72% to -79% replay. Exploratory.
- Cebulla 2023 counts all removal tests and reports total time, but has no per-test cost model and no timeouts.
- Ranker: 2.5 ms per state, 32k parameters.
