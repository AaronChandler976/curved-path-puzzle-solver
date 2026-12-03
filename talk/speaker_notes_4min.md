# Cue notes, 4-minute talk (`main_4min.tex`, 7 slides)

Thu Dec 3, Team T02, 3:10-3:14 PM PT on Zoom. The 4 minutes include setup and the cut-off is hard.
Aim for **3:30 of talking**, which leaves 30 s to share the screen.

These are cues, not a script (reading is graded). Look at the picture, say the idea in your own words, and point at
the one number. Every number is already on the slide.

Before 3:10: PDF open in full-screen presenter mode, other windows closed, camera and mic on, Zoom "Share screen"
one click away.

| # | Slide | Time | Cues |
|---|-------|------|------|
| 1 | Title | 0:10 | Name. Robots that take products apart, one question: which part to ask about next |
| 2 | Every step asks | 0:35 | Loop: ask the planner "can part *i* come out?", remove, repeat. Recycling, repair, batteries. Most answers 0.03 s. Timeouts 30 s, 1,000x more. Timeout proves nothing, so it is **censored** |
| 3 | Landscape | 0:25 | Left: prior work learns *whether* (Cebulla, ASAP, both GNNs). Right: others learn *cost*, not for disassembly. Empty corner = this project. Not claiming "GNN picks the removable part" |
| 4 | What I built | 0:35 | Contact graph, GNN, survival head gives p (success) and c (cost). Try parts by p over c (classic optimal order). Censored loss: timeout = "not by 30 s". Ask, remove, repeat |
| 5 | Test result | 0:40 | Fresh 347-assembly test set, pre-registered, run once. Far below random. **34-39% below ASAP.** Vs fewest contacts: CIs include 1, so **no significant win**. Say it plainly |
| 6 | Not learned | 0:35 | Why the tie: a few confident timeouts on blocked parts. Post-hoc, exploratory. 3 s first pass: -72%. Pull-check every part first: -83%. Dispatch matters more than order |
| 7 | Takeaways | 0:20 | Three lines: beats ASAP, ties the heuristic, next = pull-check first + learned order for hard states. QR = code and logs. "Thank you" |

Total: 3:20, leaving about 10 s of slack inside 3:30.

## If you run long
- Slide 3: one sentence only ("prior work learns whether, nobody learned the cost for disassembly").
- Slide 6: say only the -83%.

## Numbers to know cold (if asked)
- Test ratio vs fewest contacts: replay 1.055 [0.89, 1.26], live 0.915 [0.82, 1.02].
- Why it ties: 85 test states where the model queried a timeout first cost +3,153 s, almost its whole gap.
- Survival vs BCE head: 0.89 in replay, but not live and not for the MLP, so not robust.
- Two-pass budget live: about -50% (replay -72% to -79%). Exploratory.
- Ranker: 2.5 ms per state, 32k parameters.
