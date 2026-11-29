# Speaker notes (10 min; 19 main slides + 3 backup)

Every number on the slides comes from `reports/final_eval/` (test, pre-registered, evaluated once), an earlier logged
run, or the final audit `reports/final_audit/` (marked EXPLORATORY on the slide). Footers name the source. Talk to
the picture; the slides carry only the numbers. Bracketed times add up to about 9 min 15 s including the 13 s video,
which leaves some slack for slide changes. Spoken text below is about 1,150 words (about 8 min at 145 wpm).

1. **Title [10 s].** "Robots that take products apart for recycling have to keep asking a motion planner one
   question: can this part come out? This talk is about which part to ask about next."
2. **One question [25 s].** Assembly-by-disassembly: take the CAD model, ask a planner whether a part can leave,
   remove it if yes, repeat. The planner is CMG-RRT, an open-source SE(3) planner that can rotate parts through tight
   clearances. Recycling, repair and battery teardown all run this loop.
3. **Query cost [30 s].** Every query we logged on the training assemblies. 82% are straight pulls that answer in
   hundredths of a second. 16% hit the 30-second timeout. And a timeout proves nothing: a sampling planner might
   still find a path. So a timeout is a *censored* observation, not a "no".
4. **Exact problem [30 s].** The cost of a step is the planner time until the first "yes". Same parts, two orders:
   30 seconds versus half a second. Classic result: for independent tests, ask in order of p over c, success
   probability over expected cost. So we need a model that predicts both, handles censoring, and is cheap.
5. **Landscape [30 s].** Left column: prior learning predicts feasibility. Cebulla and ASAP learn whether a part is
   removable; PIGINet orders task plans by feasibility. Right column: others learn runtime, but not for disassembly:
   Odense picks a planner, Run2Survive fits survival models to solver timeouts, Jiang orders collision checks by p
   over c. This project sits in the empty corner: the pieces existed, the combination had not been tested. I do not
   claim "a GNN predicts the next removable part"; ASAP does that.
6. **Feedback [25 s].** The proposal used puzzles and DeepCubeA-style backward rollouts. Following the feedback we
   moved to 2,022 real Fusion 360 assemblies, states reached by planner-verified disassemblies, a GNN that ranks the
   next expensive query, and every baseline on the same planner.
7. **System [25 s].** State to contact graph, a small GINE GNN with 32 thousand parameters, a survival head that
   gives p and c, order by p over c, then the oracle: straight pull first, CMG-RRT if blocked. Remove the first
   success and repeat. Each ablation swaps one box.
8. **Survival head [30 s].** Real predictions. Part A: almost surely solved, in half a second. Part B: 85% success,
   about 6 seconds. The head predicts a hazard in 8 time bins; an unsolved query only tells the loss "not by 30 s".
   p is where the curve ends, c is the area under it. Part B actually timed out. Remember that.
9. **Data [25 s].** 2,022 assemblies, 41,913 labelled queries, 12.6 hours on 10 cores with an idle guard so the
   timings are clean. Pre-registered protocol; the 347-assembly test set was evaluated once. And the test set is much
   bigger than training: half of it has 9 to 12 parts.
10. **Demo [15 s + 13 s video].** Last step of a test assembly: parts 5 and 7 left. The model puts part 7 first,
    p 0.97. The straight pull is blocked; CMG-RRT finds a path that rotates it by about 100 degrees. Play
    `talk/demo.mp4`.
11. **Main result [40 s].** Total planner time on the test set, replay left, fresh live queries right. GNN-Surv is far
    below random and 34 to 39% below both ASAP models. Against "fewest contacts first" it ties: 1.055 in replay, 0.915
    live, both confidence intervals include 1. The pre-registered rule says "does not beat", and I report it that way.
12. **Ablations [30 s].** Left of the dashed line means GNN-Surv is cheaper; blue is significant. It beats random,
    both ASAPs, and its own cost-blind BCE head, 0.89. That last one does not hold live or for the MLP, so the
    cost-aware head is a modest effect. GNN vs MLP, PointNet, tail loss: no detectable difference on test.
13. **Failure [30 s].** Each dot is a test state where GNN-Surv paid more than the heuristic. The blue ones are 85
    states where it asked about a part that then timed out: 3,153 seconds, almost its whole gap. It had predicted
    p of at least 0.9. Confident mistakes, mostly on big assemblies.
14. **Retest [35 s].** Were those timeouts bad luck? A sampling planner is random, so we re-ran every such query three
    times with new seeds. Only 6% succeed (1% for the timeouts it had predicted as unlikely). So the model really
    is wrong.
    Looking closer, it is wrong about one thing: parts whose straight pull is blocked. Even on its own training data
    it gives them 57% success on average, and 13% succeed.
15. **Pull-check first [40 s].** That points to the baseline we had not tried. Run the cheap straight-pull check on
    every part first, and only then the expensive planner. Replayed from the same logged queries: fewest contacts
    drops 83%, every ordering drops about as much. Only 17 of 2,195 test states need CMG-RRT at all. After this
    change, learned and heuristic tie again. This is post-hoc and exploratory, but it changes the story: dispatch
    matters more than order.
16. **Three checks [35 s].** Cross-validation on train and val only. One: boosted trees on the same features, with
    no tuning, are as good as the GNN, 0.80 vs 0.87. Two: a positive control. Give the GNN the pull outcome as an
    input and it drops to 0.13, so the pipeline can learn a real signal. Three: when every query runs the curved
    planner, costs really vary, and there the cost-aware GNN is 12% cheaper than the heuristic and beats its
    cost-blind twin. The learning works; the inputs miss what blocks a pull.
17. **Battery modules [25 s].** The feedback suggested battery modules. These are 8 procedural modules, not real
    product CAD: tray, holders, cells, bus bars, lid, bolts. Every ordering takes all of them apart. GNN-Surv is half
    the cost of random and ties fewest contacts, with only 8 modules. Pull-check first removes 96% of the time.
18. **What failed [30 s].** The planner adapter was the first bug, fixed before training. A learned collision model
    "solved" a puzzle by going through it, so the oracle stays exact. Validation optimism: the most-tuned variants did
    not hold up. And dispatch beats ordering: live on validation, checking pulls first halves the planner time.
19. **Takeaways [25 s].** Cost-aware ordering beats ASAP by a third on a fresh test set. It ties a simple heuristic
    because it is confidently wrong about blocked parts. The biggest savings are not learned: check all pulls first,
    then use a short first budget. Next: keep pull-first and use the learned order for the rare hard states, give the
    model features that see what blocks a pull, and real battery CAD. The QR code links the repo.

Backup slides: the 3-second two-pass budget policy, the ranker's cost (2.5 ms per state, 32k parameters; one avoided
timeout pays for 12,000 calls), and test-set discipline.

## Likely questions
1. **"Why doesn't the GNN beat fewest contacts if it ranks better on average?"** The total is dominated by rare
   timeouts. Its within-state C-index is 0.67; a few confident mistakes cost as much as all its small wins (436
   cheaper states saved 3,240 s; 85 timeout-first states lost 3,153 s).
2. **"Isn't pull-first tuned on the test set?"** It has no parameters and was not tuned; it is replayed from the same
   logged queries, so it is labelled post-hoc exploratory. Validation shows the same effect in replay (−74%) and in a
   fresh live run (−54%).
3. **"Isn't the 3-second policy just tuning?"** Chosen on validation from three pre-listed values after the
   pre-registration, so exploratory. It is a restart policy, a classical idea for randomized algorithms (Luby et al.
   1993; Amato et al. 2025), not a learning result.
4. **"How do you know the timings are clean?"** An idle guard pauses dispatch while anything else uses the machine,
   records how busy it was during every query, and re-runs confounded queries with the same seed.
5. **"What is censored, exactly?"** An unsolved query ran out of budget: the true solve time is longer than 30 s or
   infinite. The survival likelihood uses exactly "not by 30 s".
6. **"Why not real battery CAD?"** No public battery-module CAD that downloads without a login was found. The
   procedural modules test the structure only; the claim stays limited to general mechanical CAD.
7. **"If trees match the GNN, why a GNN?"** On this data the message passing did not help detectably (GNN vs MLP
   0.95, n.s.). That is a reported negative result; the cost-aware head and the evaluation are the contribution.
