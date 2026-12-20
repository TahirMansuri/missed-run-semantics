"""Negative control for the state-set check: TLC's states of AB-NFB compared with the
Python model run with a different backfill policy. The counts are equal, the sets differ."""
import sys, os, shutil, json
sys.argv = [sys.argv[0], "small"]
import conformance_states as C
from model import Params, reachable
work = "/tmp/negwork"; os.makedirs(work, exist_ok=True)
shutil.copy(os.path.join(C.TLA, "MissedRuns.tla"), work)
cfg = [c for c in C.R.CONFIGS if c[0] == "ab_nfb"][0]
rows = []
for env in C.R.ENVS:
    t = C.tlc_states(cfg, env, work); _, H, P, D, OD = env
    for ov in ["BufAllLIFO", "BufAll"]:
        p = reachable(Params(H, P, D, OD, 99, "All", ov, 2 * P))
        rows.append({"env": env[0], "python_policy": ov, "tlc_states": len(t), "python_states": len(p),
                     "same_count": len(t) == len(p), "identical_sets": t == p})
json.dump(rows, open(os.path.join(C.HERE, "results_negative_control_states.json"), "w"), indent=1)
print(rows)
