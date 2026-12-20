"""Full reachable state graph per (configuration, environment): TLC with TypeOK only.
Used for state-graph conformance of the Python model on the main bounds."""
import json, os, sys
sys.argv = [sys.argv[0], sys.argv[1] if len(sys.argv) > 1 else "main"]
import run_matrix as R
work = os.path.join(R.HERE, "_work_full")
os.makedirs(work, exist_ok=True)
import shutil; shutil.copy(os.path.join(R.HERE, "MissedRuns.tla"), work)
rows = []
for cfg in R.CONFIGS:
    for env in R.ENVS:
        r = R.run_one(cfg, env, "TypeOK", work)
        rows.append({k: r[k] for k in ("config", "env", "verdict", "distinct_states", "seconds")})
        print(cfg[0], env[0], r["distinct_states"], flush=True)
json.dump({"set": R.SET, "envs": R.ENVS, "rows": rows}, open(os.path.join(R.HERE, f"results_fullgraph_{R.SET}.json"), "w"), indent=1)
