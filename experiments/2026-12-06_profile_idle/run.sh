#!/bin/bash
cd /home/aaron/SJSU/FALL_2026/CMPE_258/CMPE_258_PROJECT
D=experiments/2026-12-06_profile_idle
load() { echo "== $1 $(date -Is)"; uptime; nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv; powerprofilesctl get; }
load START > $D/load.log 2>&1
bash $D/cmd.txt
rc=$?
load END >> $D/load.log 2>&1
echo "exit=$rc" >> $D/load.log
