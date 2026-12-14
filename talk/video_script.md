# 3-minute narrated video script (makeup presentation, `main_3min.tex`, 10 slides)

One voice clip per slide. `scripts/record_clips.py` shows each block below, records it, and saves
`talk/video/clips/clip01.wav` ... `clip10.wav` (clips recorded elsewhere work too: any audio format, named
`clip01` ... `clip10`). `scripts/make_video.py` then times each slide to its clip and writes
`talk/video/Aaron_Chandler_T02_makeup.mp4` (1080p, under 3:00).

About 380 words, so roughly 2:40 to 2:50 at a relaxed pace.
Lines starting with `>` are what you say (the recorder reads them from this file).

## 1. Title
> Hi, I'm Aaron Chandler. My project is cost-aware query ordering for robotic disassembly: helping robots take products apart faster, for repair and recycling.

## 2. Straight pull
> We take real CAD assemblies apart one part at a time. For each part, we first try the cheap check: a straight pull, sliding the part out in one direction.

## 3. Curved path
> If the part is blocked, like this blue one, a motion planner called CMG-RRT searches for a curved path that can also rotate. It runs for up to thirty seconds, and a timeout doesn't prove the part is stuck.

## 4. Order matters
> So the order we try parts in sets the time. If A and B both time out before C comes out, that step costs a minute. Try C first, and it's done in a fraction of a second. Each step ends at the first part that comes out.

## 5. Ranking
> To choose the order, we turn the assembly into a graph of which parts touch, and a ranker puts the parts in order. It can be random, a heuristic like fewest contacts first, or a learned GNN that predicts the chance p that each part comes out.

## 6. What is new
> What's new is that my model also predicts c, the cost of asking the planner. Part A is likely but slow, part C is less likely but instant, so ranking by p over c tries C first. And a timeout only means "not within thirty seconds", so the model learns from it as exactly that, not as "never".

## 7. Test result
> We ran the real planner on 347 unseen test assemblies. My ordering beats random and ASAP, but it ties fewest contacts: the difference is within the error bars, so there's no significant win.

## 8. Pull-first
> A simpler change helps much more: try every part's straight pull before running any planner. That cuts each ordering's time by about 83 percent, and the orderings still tie.

## 9. Blocking features
> We then added new graph features: cast rays from each part, record which directions are blocked, and give that to the GNN. In cross-validation, that halves the time compared to fewest contacts.

## 10. Limitations and next steps
> The main limitation is easy data: almost every state has a free straight pull. Next, I'll test the blocking features on the held-out test set, use pull-first with the learned order only for hard states, and try real products like battery packs. Thank you.
