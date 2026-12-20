"""Executable mirror of tla/MissedRuns.tla.

Used for two things:
  1. state-graph conformance with TLC (conformance_tlc.py): same distinct-state count;
  2. as the oracle that real scheduler code is compared against on concrete
     environment traces (conformance_apscheduler.py, conformance_temporal).
"""
from dataclasses import dataclass
from itertools import product

INF = 99


@dataclass(frozen=True)
class Params:
    H: int
    P: int
    D: int
    OD: int
    W: int
    CATCH: str
    OVERLAP: str
    AGE: int = 0          # only used by BufAllAged (AB-NFB)

    @property
    def nom(self):
        return tuple(t for t in range(1, self.H + 1) if t % self.P == 0)


def decide(overlap, Q, busy, tick=0, age=0):
    """Return (start:set, keep:tuple, kill:bool). Q is an ordered tuple."""
    n = len(Q)
    if overlap == "Allow":
        return set(Q), (), False
    if overlap == "Skip":
        return ({Q[0]} if (not busy and n) else set()), (), False
    if n == 0:
        return set(), (), False
    if overlap == "BufOneFirst":
        if not busy:
            return {Q[0]}, ((Q[1],) if n > 1 else ()), False
        return set(), (Q[0],), False
    if overlap == "BufOneLatest":
        if not busy:
            return {Q[-1]}, (), False
        return set(), (Q[-1],), False
    if overlap == "BufAll":
        if not busy:
            return {Q[0]}, tuple(Q[1:]), False
        return set(), tuple(Q), False
    if overlap == "BufAllLIFO":
        if not busy:
            return {Q[-1]}, tuple(Q[:-1]), False
        return set(), tuple(Q), False
    if overlap == "BufAllAged":
        if busy:
            return set(), tuple(Q), False
        if tick - Q[0] >= age:
            return {Q[0]}, tuple(Q[1:]), False
        return {Q[-1]}, tuple(Q[:-1]), False
    if overlap == "Replace":
        return {Q[-1]}, (), busy
    raise ValueError(overlap)


def process(p, lastProc, buf, run, n):
    """Scheduler processing at tick n. run: frozenset of (t, s).
    Returns (buf', run', started:set, dropped:set, killed:set, staleflag)."""
    U = {t for t in p.nom if lastProc < t <= n}
    if p.CATCH == "None":
        C0 = {t for t in U if t == n}
    elif p.CATCH == "Latest":
        C0 = {max(U)} if U else set()
    else:
        C0 = set(U)
    Q0 = tuple(buf) + tuple(sorted(C0))
    Q = tuple(t for t in Q0 if n - t <= p.W)
    start, keep, kill = decide(p.OVERLAP, Q, bool(run), n, p.AGE)
    dropped = (U - C0) | (set(Q0) - (start | set(keep)))
    killed = {t for (t, s) in run} if kill else set()
    stale = any(y > x for x in start for y in (U | set(buf)) - start)
    run2 = (frozenset() if kill else run) | frozenset((x, n) for x in start)
    return keep, run2, start, dropped, killed, stale


def initial(p):
    status = tuple("wait" for _ in p.nom)
    startAt = tuple(-1 for _ in p.nom)
    return (0, 0, 0, (), frozenset(), status, startAt, False)


def successors(p, st):
    now, down, lastProc, buf, run, status, startAt, stale = st
    out = []
    # Finish
    for r in run:
        if now > r[1]:
            out.append((now, down, lastProc, buf, run - {r}, status, startAt, stale))
    # Tick
    if now < p.H and all(now + 1 - s <= p.D for (_, s) in run):
        if down < p.OD:
            out.append((now + 1, down + 1, lastProc, buf, run, status, startAt, stale))
        n = now + 1
        keep, run2, start, dropped, killed, stl = process(p, lastProc, buf, run, n)
        idx = {t: i for i, t in enumerate(p.nom)}
        status2, startAt2 = list(status), list(startAt)
        for t in p.nom:
            i = idx[t]
            if t in start:
                status2[i], startAt2[i] = "start", n
            elif t in dropped:
                status2[i] = "drop"
            elif t in killed:
                status2[i] = "kill"
        out.append((n, down, n, keep, run2, tuple(status2), tuple(startAt2), stale or stl))
    return out


def reachable(p):
    s0 = initial(p)
    seen, frontier = {s0}, [s0]
    while frontier:
        nxt = []
        for s in frontier:
            for t in successors(p, s):
                if t not in seen:
                    seen.add(t)
                    nxt.append(t)
        frontier = nxt
    return seen


# ---------------------------------------------------------------- trace mode
def run_trace(p, down_ticks, durations):
    """Deterministic execution for one environment trace.
    down_ticks: set of ticks at which the scheduler is unavailable.
    durations: dict nominal_time -> duration in ticks (job ends at start+dur;
               it is no longer running when the scheduler processes tick start+dur).
    Returns dict nominal_time -> ("start", tick) | ("drop",) | ("kill", tick) | ("wait",)."""
    lastProc, buf, run = 0, (), frozenset()
    res = {t: ("wait",) for t in p.nom}
    for n in range(1, p.H + 1):
        run = frozenset(r for r in run if n < r[1] + durations.get(r[0], 1))
        if n in down_ticks:
            continue
        buf, run, start, dropped, killed, _ = process(p, lastProc, buf, run, n)
        lastProc = n
        for t in start:
            res[t] = ("start", n)
        for t in dropped:
            res[t] = ("drop",)
        for t in killed:
            res[t] = ("kill", res[t][1])
    return res


def all_traces(p, max_down):
    """Every environment trace: any set of <= max_down down ticks, any duration
    1..D per nominal time."""
    ticks = range(1, p.H + 1)
    downs = [set()]
    from itertools import combinations
    for k in range(1, max_down + 1):
        downs += [set(c) for c in combinations(ticks, k)]
    for dset in downs:
        for durs in product(range(1, p.D + 1), repeat=len(p.nom)):
            yield dset, dict(zip(p.nom, durs))
