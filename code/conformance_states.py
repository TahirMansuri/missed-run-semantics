"""Strong state-graph conformance: the SET of reachable states of model.py must equal
the set TLC writes with -dump, for every configuration and environment.
(Equal state counts alone are not enough: two different policies can reach the
same number of states.)"""
import json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from model import Params, reachable, INF

HERE = os.path.dirname(os.path.abspath(__file__))
TLA = os.path.join(HERE, "..", "tla")
JAR = os.path.join(HERE, "..", "tools", "tla2tools.jar")
sys.argv = [sys.argv[0], sys.argv[1] if len(sys.argv) > 1 else "small"]
sys.path.insert(0, TLA)
import run_matrix as R   # noqa: E402  (configs, environments)


class P:
    """Tiny parser for the TLA+ values TLC prints in state dumps."""
    def __init__(self, s):
        self.s, self.i = s, 0

    def ws(self):
        while self.i < len(self.s) and self.s[self.i].isspace():
            self.i += 1

    def eat(self, t):
        self.ws()
        assert self.s.startswith(t, self.i), (t, self.s[self.i:self.i + 40])
        self.i += len(t)

    def peek(self, t):
        self.ws()
        return self.s.startswith(t, self.i)

    def value(self):
        self.ws()
        c = self.s[self.i]
        if self.peek("<<"):
            self.eat("<<"); out = []
            while not self.peek(">>"):
                out.append(self.value())
                if self.peek(","): self.eat(",")
            self.eat(">>"); return tuple(out)
        if c == "{":
            self.eat("{"); out = []
            while not self.peek("}"):
                out.append(self.value())
                if self.peek(","): self.eat(",")
            self.eat("}"); return frozenset(out)
        if c == "[":
            self.eat("["); rec = {}
            while not self.peek("]"):
                m = re.compile(r"\s*(\w+)\s*\|->").match(self.s, self.i)
                self.i = m.end(); rec[m.group(1)] = self.value()
                if self.peek(","): self.eat(",")
            self.eat("]"); return ("rec", tuple(sorted(rec.items())))
        if c == "(":
            self.eat("("); fn = {}
            while True:
                k = self.value(); self.eat(":>"); fn[k] = self.value()
                if self.peek("@@"): self.eat("@@")
                else: break
            self.eat(")"); return ("fn", tuple(sorted(fn.items())))
        if c == '"':
            j = self.s.index('"', self.i + 1); v = self.s[self.i + 1:j]; self.i = j + 1; return v
        m = re.compile(r"-?\d+|TRUE|FALSE").match(self.s, self.i)
        self.i = m.end(); t = m.group(0)
        return True if t == "TRUE" else False if t == "FALSE" else int(t)


def tlc_states(cfg, env, work):
    name, _, catch, ov, w = cfg
    ename, H, Pp, D, OD = env
    cf = os.path.join(work, f"{name}_{ename}.cfg")
    open(cf, "w").write(f"""INIT Init\nNEXT Next\nCONSTANTS H = {H}\n P = {Pp}\n D = {D}\n OD = {OD}\n W = {w}\n INF = {R.INF}
 L = {Pp}\n AGE = {2 * Pp}\n CATCH = "{catch}"\n OVERLAP = "{ov}"\nINVARIANT TypeOK\n""")
    dump = os.path.join(work, f"{name}_{ename}")
    subprocess.run(["java", "-cp", JAR, "tlc2.TLC", "-deadlock", "-workers", "1", "-config", cf,
                    "-metadir", os.path.join(work, "st"), "-dump", dump, os.path.join(work, "MissedRuns.tla")],
                   capture_output=True, text=True, check=True)
    txt = open(dump + ".dump").read()
    states = set()
    for block in re.split(r"State \d+:\n", txt)[1:]:
        d = {}
        for m in re.finditer(r"/\\ (\w+) = (.*?)(?=\n/\\ |\Z)", block.strip(), re.S):
            d[m.group(1)] = P(m.group(2)).value()
        run = frozenset((dict(r[1])["t"], dict(r[1])["s"]) for r in d["run"])
        status = tuple(v for _, v in d["status"][1])
        start = tuple(v for _, v in d["startAt"][1])
        states.add((d["now"], d["down"], d["lastProc"], tuple(d["buf"]), run, status, start, d["stale"]))
    return states


def main():
    work = os.path.join(TLA, "_work_dump_" + R.SET)
    os.makedirs(work, exist_ok=True)
    import shutil; shutil.copy(os.path.join(TLA, "MissedRuns.tla"), work)
    rows, ok = [], True
    for cfg in R.CONFIGS:
        for env in R.ENVS:
            name, _, catch, ov, w = cfg
            _, H, Pp, D, OD = env
            t = tlc_states(cfg, env, work)
            p = reachable(Params(H, Pp, D, OD, w, catch, ov, 2 * Pp))
            same = t == p
            ok &= same
            rows.append({"config": name, "env": env[0], "tlc": len(t), "python": len(p), "identical_sets": same})
            print(f"{name:22s} {env[0]:10s} {len(t):7d} {len(p):7d} {'IDENTICAL' if same else 'DIFFERENT'}", flush=True)
    json.dump({"set": R.SET, "all_identical": ok, "rows": rows},
              open(os.path.join(HERE, f"results_conformance_states_{R.SET}.json"), "w"), indent=1)
    shutil.rmtree(work, ignore_errors=True)
    print("ALL IDENTICAL" if ok else "DIFFERENCES FOUND")


if __name__ == "__main__":
    main()
