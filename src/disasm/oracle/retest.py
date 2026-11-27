"""Final audit (2026-11-27): re-run one logged oracle-v2 query with a NEW planner seed (test-retest of CMG-RRT).

job = {key, asm_dir, assembly_id, state_key, removed, part_id, seed, T, allowance, workdir}. Same oracle as the
labels (oracle v2, exact detector, eps 0.005, label mode: CMG-RRT always runs), no path saved."""
from __future__ import annotations

_ASM = {}


def retest_job(job: dict) -> dict:
    from disasm.oracle.cmgrrt import load_assembly
    from disasm.oracle.oracle_v2 import query_v2
    d = job["asm_dir"]
    if d not in _ASM:
        _ASM.clear()
        _ASM[d] = load_assembly(d)
    r = query_v2(_ASM[d], set(job["removed"]), job["part_id"], job["T"], job["seed"], job["workdir"], eps=0.005,
                 always_cmgrrt=True, save_path=False, allowance=job.get("allowance"))
    keep = ["outcome", "time_s", "error", "start_valid", "precheck_free", "precheck_time_s", "cmgrrt_outcome",
            "cmgrrt_time_s", "cmgrrt_iterations", "stage"]
    out = {k: r.get(k) for k in keep}
    out.update({k: job[k] for k in ("assembly_id", "state_key", "part_id", "seed")})
    return out
