# 3-minute narrated video script (makeup presentation, `main_3min.tex`, 11 slides)

Record it in ONE take: read the blocks in order and pause about 2 seconds between slides.
`scripts/make_video.py --single FILE` cuts the take at its 10 longest pauses, times each slide to its part and
writes a 1080p MP4 under 3:00. (Separate clips `clip01` ... `clip11` in `talk/video/clips/` also work, e.g. via
`scripts/record_clips.py`.)

About 390 words, roughly 2:45 at a relaxed pace.
Lines starting with `>` are what you say.

## 1. Title
> Hi, I'm Aaron Chandler. My project is cost-aware query ordering for robotic disassembly.

## 2. Why take things apart
> Why disassembly? First, recycling: robots need to take products apart to recover parts and materials. Second, reverse engineering: run a disassembly sequence backwards, and you get a way to assemble the product.

## 3. Straight pull
> We take real CAD assemblies apart one part at a time. For each part, we first try the cheap check: slide it straight out.

## 4. Curved path
> If it's blocked, a motion planner called CMG-RRT searches for a curved path that can also rotate. It runs for up to thirty seconds, and a timeout doesn't prove the part is stuck.

## 5. Order matters
> So the order we try parts in sets the time. If A and B time out before C comes out, that step costs a minute. Try C first, and it's done in a fraction of a second.

## 6. Ranking
> We turn the assembly into a graph of which parts touch, and a ranker orders the parts: randomly, by fewest contacts, or with a GNN that predicts the chance p that each part comes out.

## 7. What is new
> What's new is that my model also predicts c, how long the planner will take. It learns from when each part came out, and a timeout counts as the full thirty seconds. Part A is likely but slow, part C is less likely but instant, so ranking by p over c tries C first.

## 8. Test result
> We ran the real planner on 347 unseen test assemblies. My ordering beats random and ASAP, but ties fewest contacts: the difference is within the error bars.

## 9. Pull-first
> A simpler change helps much more: try every part's straight pull before any planner. That cuts each ordering's time by about 83 percent, and they still tie.

## 10. Blocking features
> We then added new graph features: cast rays from each part, record which directions are blocked, and give that to the GNN. In cross-validation, that halves the time compared to fewest contacts.

## 11. Limitations and next steps
> The main limitation is easy data: almost every state has a free straight pull. Next, I'll test the new features on the held-out set, use pull-first with the learned order for hard states, and try real products like battery packs. Thank you.
