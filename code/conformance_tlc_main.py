"""Python model vs TLC: full distinct-state counts on the main bounds (51 cases)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from model import Params, reachable
from tla_configs import CONFIGS
F = json.load(open(os.path.join(os.path.dirname(__file__), "..", "tla", "results_fullgraph_main.json")))
envs = {e[0]: e for e in F["envs"]}
cfg = {c[0]: c for c in CONFIGS}
rows, ok = [], True
for r in F["rows"]:
    _, H, P, D, OD = envs[r["env"]]
    _, _, catch, ov, w = cfg[r["config"]]
    py = len(reachable(Params(H, P, D, OD, w, catch, ov, 2 * P)))
    rows.append({"config": r["config"], "env": r["env"], "tlc": r["distinct_states"], "python": py, "match": py == r["distinct_states"]})
    ok &= py == r["distinct_states"]
json.dump({"all_match": ok, "rows": rows, "max_states": max(x["tlc"] for x in rows),
           "total_states": sum(x["tlc"] for x in rows)},
          open(os.path.join(os.path.dirname(__file__), "results_conformance_tlc_main.json"), "w"), indent=1)
print("ALL MATCH" if ok else "MISMATCH", "max", max(x["tlc"] for x in rows), "total", sum(x["tlc"] for x in rows))
