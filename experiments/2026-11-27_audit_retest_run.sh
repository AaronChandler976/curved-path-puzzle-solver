#!/bin/bash
# Final audit: CMG-RRT test-retest, val then test (idle-guarded). Started in tmux session "audit".
cd /home/aaron/SJSU/FALL_2026/CMPE_258/CMPE_258_PROJECT
for s in val test; do
  D=experiments/2026-11-27_audit_retest_$s
  env -u PYTHONPATH conda run --no-capture-output -n disasm python scripts/audit_retest.py run --outdir $D >> $D/stdout.log 2>&1
  env -u PYTHONPATH conda run --no-capture-output -n disasm python scripts/audit_retest.py report --outdir $D >> $D/stdout.log 2>&1
done
echo DONE > experiments/2026-11-27_audit_retest_DONE
