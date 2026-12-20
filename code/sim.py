"""E2: Monte-Carlo comparison of the 17 scheduler configurations.

fast_trace() is an O(1)-per-tick re-implementation of model.run_trace();
check_equivalence() verifies on every small trace that both give identical
results before any experiment is run.
"""
import json, os, sys, math, time, random
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from model import Params, run_trace, all_traces, INF

HERE = os.path.dirname(os.path.abspath(__file__))


def decide(ov, Q, busy, tick=0, age=0):
    n = len(Q)
    if ov == "Allow":
        return list(Q), [], False
    if ov == "Skip":
        return ([Q[0]] if (not busy and n) else []), [], False
    if n == 0:
        return [], [], False
    if ov == "BufOneFirst":
        return ([Q[0]], Q[1:2], False) if not busy else ([], Q[:1], False)
    if ov == "BufOneLatest":
        return ([Q[-1]], [], False) if not busy else ([], Q[-1:], False)
    if ov == "BufAll":
        return ([Q[0]], Q[1:], False) if not busy else ([], list(Q), False)
    if ov == "BufAllLIFO":
        return ([Q[-1]], list(Q[:-1]), False) if not busy else ([], list(Q), False)
    if ov == "BufAllAged":
        if busy:
            return [], list(Q), False
        if tick - Q[0] >= age:
            return [Q[0]], list(Q[1:]), False
        return [Q[-1]], list(Q[:-1]), False
    if ov == "Replace":
        return [Q[-1]], [], busy
    raise ValueError(ov)


def fast_trace(P, H, catch, ov, W, down, dur, age=0):
    """down: boolean array indexed by tick (1..H); dur: function nominal->ticks.
    Returns dict with per-nominal outcome codes and start ticks."""
    nnom = H // P
    status = np.zeros(nnom + 1, dtype=np.int8)   # 0 wait, 1 start, 2 drop, 3 kill
    start_at = np.full(nnom + 1, -1, dtype=np.int64)
    stale = 0
    max_conc = 0
    conc_ticks = 0
    lastProc, buf, run = 0, [], []                # run: list of (t, end_tick)
    for n in range(1, H + 1):
        if run:
            run = [r for r in run if n < r[1]]
        if len(run) > 1:
            conc_ticks += 1
        if down[n]:
            continue
        first = (lastProc // P + 1) * P
        U = list(range(first, n + 1, P))
        if catch == "None":
            C0 = [t for t in U if t == n]
        elif catch == "Latest":
            C0 = U[-1:]
        else:
            C0 = U
        Q0 = buf + C0
        Q = [t for t in Q0 if n - t <= W]
        st, keep, kill = decide(ov, Q, bool(run), n, age)
        sts, kp = set(st), set(keep)
        for t in U:
            if t not in C0:
                status[t // P] = 2
        for t in Q0:
            if t not in sts and t not in kp:
                status[t // P] = 2
        if kill:
            for (t, _) in run:
                status[t // P] = 3
            run = []
        if st:
            pend = set(U) | set(buf)
            if any(y > x for x in st for y in pend - sts):
                stale += 1
        for t in st:
            status[t // P] = 1
            start_at[t // P] = n
            run.append((t, n + dur(t)))
        max_conc = max(max_conc, len(run))
        buf = list(keep)
        lastProc = n
    return status, start_at, stale, max_conc, conc_ticks


def check_equivalence():
    """fast_trace must equal model.run_trace on every small trace."""
    from tla_configs import CONFIGS
    H, P, D, MAXD = 8, 2, 3, 3
    total = 0
    for name, _, catch, ov, W in CONFIGS:
        p = Params(H, P, D, MAXD, W, catch, ov, 2 * P)
        for dset, durs in all_traces(p, MAXD):
            ref = run_trace(p, dset, durs)
            down = [False] * (H + 1)
            for d in dset:
                down[d] = True
            status, start_at, *_ = fast_trace(P, H, catch, ov, W, down, lambda t: durs[t], 2 * P)
            code = {"wait": 0, "start": 1, "drop": 2, "kill": 3}
            for t, v in ref.items():
                assert status[t // P] == code[v[0]], (name, dset, durs, t, v)
                if v[0] in ("start", "kill"):
                    assert start_at[t // P] == v[1]
            total += 1
    return total


# --------------------------------------------------------------- scenarios
TICK_MIN = 5            # one tick = 5 minutes
P = 12                  # hourly job
DAYS = 30
H = DAYS * 24 * 60 // TICK_MIN
SCENARIOS = {
    # outages per week, median outage minutes, lognormal sigma; job median as fraction of P, sigma
    "S1_healthy":    dict(out_per_week=0.25, out_med=10,  out_sigma=1.0, job_frac=0.2, job_sigma=0.5),
    "S2_unstable":   dict(out_per_week=2.0,  out_med=45,  out_sigma=1.0, job_frac=0.2, job_sigma=0.5),
    "S3_overloaded": dict(out_per_week=0.25, out_med=10,  out_sigma=1.0, job_frac=0.8, job_sigma=0.5),
}
SEEDS = 40


def make_env(sc, rng):
    down = np.zeros(H + 1, dtype=bool)
    rate = sc["out_per_week"] / (7 * 24 * 60 / TICK_MIN)
    n_out = rng.poisson(rate * H)
    for _ in range(n_out):
        s = rng.integers(1, H + 1)
        length = max(1, int(round(rng.lognormal(math.log(sc["out_med"] / TICK_MIN), sc["out_sigma"]))))
        down[s:min(H + 1, s + length)] = True
    nnom = H // P
    durs = np.maximum(1, np.round(rng.lognormal(math.log(sc["job_frac"] * P), sc["job_sigma"], nnom + 1))).astype(int)
    return down, durs


AGE_PERIODS = [1, 2, 4, 8, 24]


def age_sweep():
    """AB-NFB with different age thresholds vs newest-first and oldest-first, same seeds."""
    variants = [("oldest-first (BufAll)", "BufAll", 0), ("newest-first", "BufAllLIFO", 0)] + \
               [(f"AB-NFB, AGE = {a} h", "BufAllAged", a * P) for a in AGE_PERIODS]
    rows = []
    for scn, sc in SCENARIOS.items():
        for seed in range(SEEDS):
            rng = np.random.default_rng(1000 + seed)
            down, durs = make_env(sc, rng)
            for label, ov, age in variants:
                status, start_at, stale, maxc, _ = fast_trace(P, H, "All", ov, 10 ** 9, down, lambda t: int(durs[t // P]), age)
                noms = np.arange(1, H // P + 1)
                st = status[1:]
                late = (start_at[1:][st == 1] - noms[st == 1] * P) * TICK_MIN
                rows.append(dict(scenario=scn, seed=seed, variant=label, started=int((st == 1).sum()),
                                 pending=int((st == 0).sum()), dropped=int((st == 2).sum()),
                                 late_mean=float(late.mean()), late_p99=float(np.percentile(late, 99)),
                                 late_max=float(late.max()), stale=int(stale), max_conc=int(maxc)))
    json.dump({"age_periods": AGE_PERIODS, "variants": [v[0] for v in variants], "rows": rows},
              open(os.path.join(HERE, "results_sim_age.json"), "w"), indent=0)


def main():
    from tla_configs import CONFIGS
    t0 = time.time()
    n_eq = check_equivalence()
    print(f"equivalence fast_trace == model.run_trace on {n_eq} traces", flush=True)
    W_MAP = {0: 0, 1: 2, INF: 10 ** 9}   # deadline: 0 -> grace 1 s; 1 -> startingDeadlineSeconds=600 (2 ticks)
    rows = []
    for scn, sc in SCENARIOS.items():
        for seed in range(SEEDS):
            rng = np.random.default_rng(1000 + seed)
            down, durs = make_env(sc, rng)
            for name, _, catch, ov, W in CONFIGS:
                status, start_at, stale, maxc, conct = fast_trace(P, H, catch, ov, W_MAP[W], down, lambda t: int(durs[t // P]), 2 * P)
                noms = np.arange(1, H // P + 1)
                st = status[1:]
                late = (start_at[1:][st == 1] - noms[st == 1] * P) * TICK_MIN
                rows.append(dict(scenario=scn, seed=seed, config=name, nominal=int(len(noms)),
                                 started=int((st == 1).sum()), dropped=int((st == 2).sum()),
                                 killed=int((st == 3).sum()), pending=int((st == 0).sum()),
                                 late_mean=float(late.mean()) if len(late) else 0.0,
                                 late_p99=float(np.percentile(late, 99)) if len(late) else 0.0,
                                 late_max=float(late.max()) if len(late) else 0.0,
                                 stale=int(stale), max_conc=int(maxc), overlap_min=int(conct) * TICK_MIN,
                                 down_min=int(down.sum()) * TICK_MIN))
        print(scn, "done", round(time.time() - t0, 1), "s", flush=True)
    age_sweep()
    json.dump({"tick_min": TICK_MIN, "P": P, "days": DAYS, "seeds": SEEDS, "scenarios": SCENARIOS,
               "equivalence_traces": n_eq, "rows": rows},
              open(os.path.join(HERE, "results_sim.json"), "w"), indent=0)


if __name__ == "__main__":
    main()
