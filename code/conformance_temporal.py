"""Trace conformance: Temporal's unmodified ProcessBuffer (via Go harness) vs model.py."""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from model import Params, run_trace, INF
H, P, D, MAXDOWN = 8, 2, 3, 3
MAP = {"Skip": "Skip", "BufferOne": "BufOneFirst", "BufferAll": "BufAll",
       "TerminateOther": "Replace", "AllowAll": "Allow"}
WRONG = {"Skip": "BufOneLatest", "BufferOne": "BufOneLatest", "BufferAll": "Skip",
         "TerminateOther": "Skip", "AllowAll": "BufAll"}
noms = list(range(P, H + 1, P))
stats = {}
for line in open(os.path.join(os.path.dirname(__file__), "temporal_harness", "temporal_traces.jsonl")):
    r = json.loads(line)
    down, durs = set(r["down"] or []), dict(zip(noms, r["durs"]))
    real_s = {int(k): v for k, v in r["started"].items()}
    real_k = set(r["killed"] or [])
    s = stats.setdefault(r["policy"], {"traces": 0, "mismatches": 0, "wrong_model_mismatches": 0,
                                       "wrong_catch_latest_mismatches": 0})
    s["traces"] += 1
    def pred(catch, ov):
        m = run_trace(Params(H, P, D, MAXDOWN, INF, catch, ov), down, durs)
        return ({t: v[1] for t, v in m.items() if v[0] in ("start", "kill")},
                {t for t, v in m.items() if v[0] == "kill"})
    s["mismatches"] += pred("All", MAP[r["policy"]]) != (real_s, real_k)
    s["wrong_model_mismatches"] += pred("All", WRONG[r["policy"]]) != (real_s, real_k)
    s["wrong_catch_latest_mismatches"] += pred("Latest", MAP[r["policy"]]) != (real_s, real_k)
ok = all(v["mismatches"] == 0 for v in stats.values())
for k, v in stats.items():
    print(k, v)
json.dump({"all_match": ok, "per_policy": stats, "wrong_overlap_map": WRONG},
          open(os.path.join(os.path.dirname(__file__), "results_conformance_temporal.json"), "w"), indent=1)
print("ALL MATCH" if ok else "MISMATCH")
