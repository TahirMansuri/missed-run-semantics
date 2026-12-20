"""Check that model.py generates exactly the state graph TLC explores."""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from model import Params, reachable
M = json.load(open(os.path.join(os.path.dirname(__file__), "..", "tla", "results_matrix.json")))
envs = {e[0]: e for e in M["meta"]["envs"]}
out, ok = [], True
for name, _, catch, overlap, w in M["meta"]["configs"]:
    for ename, (_, H, P, D, OD) in envs.items():
        # TLC full-graph count = any run whose property holds; take max over props that held
        full = [r["distinct_states"] for r in M["results"]
                if r["config"] == name and r["env"] == ename and r["verdict"] == "holds"]
        if not full:
            continue
        tlc = max(full)
        py = len(reachable(Params(H, P, D, OD, w, catch, overlap, 2 * P)))
        out.append({"config": name, "env": ename, "tlc": tlc, "python": py, "match": tlc == py})
        ok &= tlc == py
        print(f"{name:22s} {ename:10s} TLC={tlc:6d} py={py:6d} {'OK' if tlc==py else 'MISMATCH'}")
json.dump({"all_match": ok, "rows": out}, open(os.path.join(os.path.dirname(__file__), "results_conformance_tlc.json"), "w"), indent=1)
print("ALL MATCH" if ok else "MISMATCHES FOUND")
