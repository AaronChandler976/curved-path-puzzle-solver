#!/bin/bash
# Final audit queue (runs after the retest job). Timed planner work first (idle-guarded), GPU training last.
cd /home/aaron/SJSU/FALL_2026/CMPE_258/CMPE_258_PROJECT
PY="env -u PYTHONPATH conda run --no-capture-output -n disasm python"
while [ ! -f experiments/2026-11-27_audit_retest_DONE ]; do sleep 60; done
# 1. live check of pull-first dispatch on VAL (fresh queries; seeds "audit-live")
D=experiments/2026-11-27_audit_live_val_pf; mkdir -p $D; git rev-parse HEAD > $D/git_hash.txt
CMD="$PY scripts/live_abd.py --assemblies experiments/2026-11-27_audit_val_ids.json --outdir $D --methods fewest_contacts,fewest_contacts@pf,gnn_survival#s101,gnn_survival#s101@pf --model-spec experiments/2026-11-24_final_eval_live/model_spec.json --oracle v2 --seed-prefix audit-live --workers 10 --T 30 --idle-wait 300 --max-reruns 2 --allowance-file experiments/2026-11-23_run04_t6_pool/allowance.json"
echo "$CMD" > $D/cmd.txt; $CMD >> $D/stdout.log 2>&1
# 2. battery-module case study (procedural modules; live, idle-guarded, paths saved)
D=experiments/2026-11-27_audit_battery_live; mkdir -p $D; git rev-parse HEAD > $D/git_hash.txt
CMD="$PY scripts/live_abd.py --assemblies experiments/2026-11-27_audit_battery_ids.json --raw-dir data/raw/battery_modules --outdir $D --methods random,outside_in,fewest_contacts,fewest_contacts@pf,gnn_survival#s100,gnn_survival#s101,gnn_survival#s102,gnn_survival#s103,gnn_survival#s104,gnn_survival#s101@pf --model-spec experiments/2026-11-24_final_eval_live/model_spec.json --oracle v2 --seed-prefix audit-battery --workers 10 --T 30 --idle-wait 300 --max-reruns 2 --save-paths"
echo "$CMD" > $D/cmd.txt; $CMD >> $D/stdout.log 2>&1
# 3. CV extras on train+val (GPU; not timed)
D=experiments/2026-11-27_audit_cv_extra; mkdir -p $D; git rev-parse HEAD > $D/git_hash.txt
CMD="$PY scripts/audit_cv_extra.py --outdir $D --parts gbdt,leak,cm --seeds 100,101,102"
echo "$CMD" > $D/cmd.txt; $CMD >> $D/stdout.log 2>&1
echo DONE > experiments/2026-11-27_audit_queue_DONE
