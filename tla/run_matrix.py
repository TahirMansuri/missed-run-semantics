"""Run TLC over every (scheduler configuration x environment x property).

Writes results_matrix.json. Each run checks ONE invariant so that every cell of
the matrix gets its own verdict and, if violated, its own shortest counterexample
(TLC uses BFS, so the reported trace is a shortest one).
"""
import json, os, re, subprocess, sys, time, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
JAR = os.environ.get("TLA2TOOLS", os.path.join(HERE, "..", "tools", "tla2tools.jar"))
INF = 99

# name, system, CATCH, OVERLAP, W   (derivation: see semantics.md)
CONFIGS = [
    ("cron",                 "Vixie cron / cronie",                      "None",   "Allow",        0),
    ("systemd",              "systemd timer, Persistent=false",          "None",   "Skip",         0),
    ("systemd_persist",      "systemd timer, Persistent=true / anacron", "Latest", "Skip",         INF),
    ("k8s_allow",            "Kubernetes CronJob, Allow (default)",      "Latest", "Allow",        INF),
    ("k8s_forbid",           "Kubernetes CronJob, Forbid",               "Latest", "BufOneLatest", INF),
    ("k8s_forbid_deadline",  "Kubernetes CronJob, Forbid + deadline=1",  "Latest", "BufOneLatest", 1),
    ("k8s_replace",          "Kubernetes CronJob, Replace",              "Latest", "Replace",      INF),
    ("aps_default",          "APScheduler 3.x defaults (coalesce, max_instances=1, grace 1 s)", "Latest", "Skip", 0),
    ("aps_nograce",          "APScheduler 3.x, misfire_grace_time=None", "Latest", "Skip",         INF),
    ("airflow_catchup_mar1", "Airflow catchup=True, max_active_runs=1",  "All",    "BufAll",       INF),
    ("airflow_catchup",      "Airflow catchup=True, max_active_runs=16", "All",    "Allow",        INF),
    ("airflow_nocatchup",    "Airflow catchup=False, max_active_runs=16","Latest", "Allow",        INF),
    ("temporal_skip",        "Temporal Schedule, Skip (default)",        "All",    "Skip",         INF),
    ("temporal_bufone",      "Temporal Schedule, BufferOne",             "All",    "BufOneFirst",  INF),
    ("temporal_bufall",      "Temporal Schedule, BufferAll",             "All",    "BufAll",       INF),
    ("temporal_terminate",   "Temporal Schedule, TerminateOther",        "All",    "Replace",      INF),
    ("temporal_allowall",    "Temporal Schedule, AllowAll",              "All",    "Allow",        INF),
    ("lifo_backfill",        "Hypothetical: catch up all, newest first, no overlap", "All", "BufAllLIFO", INF),
    ("ab_nfb",               "Proposed: age-bounded newest-first backfill (AGE = 2 periods)", "All", "BufAllAged", INF),
]
ENV_SETS = {  # name, H, P, D, OD
    "small": [("long_jobs", 8, 2, 3, 0), ("outage", 8, 2, 1, 3), ("both", 8, 2, 3, 3)],
    "main":  [("long_jobs", 18, 3, 5, 0), ("outage", 18, 3, 1, 6), ("both", 18, 3, 5, 6)],
}
SET = sys.argv[1] if len(sys.argv) > 1 else "small"
ENVS = ENV_SETS[SET]
PROPS = ["NoOverlap", "NoLoss", "NoKill", "BoundedLateness", "Freshness"]


def run_one(cfg, env, prop, workdir):
    name, _, catch, overlap, w = cfg
    ename, H, P, D, OD = env
    cfgtxt = f"""INIT Init
NEXT Next
CONSTANTS H = {H}
          P = {P}
          D = {D}
          OD = {OD}
          W = {w}
          INF = {INF}
          L = {P}
          AGE = {2 * P}
          CATCH = "{catch}"
          OVERLAP = "{overlap}"
INVARIANT TypeOK
INVARIANT {prop}
"""
    cf = os.path.join(workdir, f"{name}_{ename}_{prop}.cfg")
    with open(cf, "w") as f:
        f.write(cfgtxt)
    t0 = time.time()
    out = subprocess.run(
        ["java", "-XX:+UseParallelGC", "-cp", JAR, "tlc2.TLC", "-deadlock",
         "-workers", "1", "-config", cf, "-metadir", os.path.join(workdir, "states"),
         os.path.join(workdir, "MissedRuns.tla")],
        capture_output=True, text=True).stdout
    dt = time.time() - t0
    m = re.findall(r"states generated, ([\d,]+) distinct states found", out)
    distinct = int(m[-1].replace(",", "")) if m else None   # final summary line, not a progress line
    if "No error has been found" in out:
        verdict, trace = "holds", None
    elif re.search(r"Invariant \w+ is violated", out):
        verdict = "violated"
        trace = len(re.findall(r"^State \d+:", out, re.M)) - 1  # number of steps
    else:
        sys.stderr.write(out[-3000:])
        raise RuntimeError(f"TLC failed for {name} {ename} {prop}")
    return {"config": name, "env": ename, "property": prop, "verdict": verdict,
            "cex_steps": trace, "distinct_states": distinct, "seconds": round(dt, 2),
            "trace_text": out[out.find("Error: Invariant"):] if verdict == "violated" else None}


def main():
    workdir = os.path.join(HERE, "_work_" + SET)
    os.makedirs(workdir, exist_ok=True)
    shutil.copy(os.path.join(HERE, "MissedRuns.tla"), workdir)
    ver = subprocess.run(["java", "-cp", JAR, "tlc2.TLC", "-h"], capture_output=True, text=True).stdout
    vm = re.search(r"TLC2 Version ([^\n]+)", ver)
    results = []
    for cfg in CONFIGS:
        for env in ENVS:
            for prop in PROPS:
                r = run_one(cfg, env, prop, workdir)
                results.append(r)
                print(f"{cfg[0]:22s} {env[0]:10s} {prop:16s} {r['verdict']:9s} "
                      f"cex={r['cex_steps']} states={r['distinct_states']}", flush=True)
    meta = {"tlc": vm.group(1).strip() if vm else "unknown", "configs": CONFIGS,
            "envs": ENVS, "set": SET, "props": PROPS, "INF": INF}
    with open(os.path.join(HERE, "results_matrix.json" if SET == "small" else f"results_matrix_{SET}.json"), "w") as f:
        json.dump({"meta": meta, "results": results}, f, indent=1)


if __name__ == "__main__":
    main()
