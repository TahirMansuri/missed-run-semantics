"""Catch-up conformance: unmodified Airflow timetables vs. the model's CATCH rule.

For each set of scheduler-down ticks, the scheduler is emulated as Airflow's
scheduler loop does for one DAG: whenever it is up, it keeps asking the real
timetable (next_dagrun_info) for the next run and creates it while
run_after <= now. The created nominal times (data-interval ends) and the tick
at which each is created are compared with model CATCH = All (catchup=True)
or CATCH = Latest (catchup=False). Overlap control (max_active_runs) is not
part of this check. Clock: utcnow patched; 1 tick = 1 hour; period = 2 ticks.
"""
import json, os, sys, itertools
from datetime import timedelta
import pendulum
import airflow
import airflow.timetables.interval as iv
import airflow.timetables._cron as cr
from airflow.timetables.interval import CronDataIntervalTimetable, DeltaDataIntervalTimetable
from airflow.timetables.base import TimeRestriction

T0 = pendulum.datetime(2026, 1, 1, tz="UTC")
CLOCK = {"tick": 0}
def fake_now():
    return T0 + timedelta(hours=CLOCK["tick"])
iv.utcnow = fake_now
if hasattr(cr, "utcnow"):
    cr.utcnow = fake_now

H, P, MAXD = 8, 2, 3

def real(tt, catchup, down):
    last, created = None, {}
    for n in range(1, H + 1):
        CLOCK["tick"] = n
        if n in down:
            continue
        while True:
            info = tt.next_dagrun_info(last_automated_data_interval=last,
                                       restriction=TimeRestriction(earliest=T0, latest=None, catchup=catchup))
            if info is None or info.run_after > fake_now():
                break
            nom = round((info.data_interval.end - T0).total_seconds() / 3600)
            created[nom] = n
            last = info.data_interval
    return created

def model(catch, down):
    last, created = 0, {}
    for n in range(1, H + 1):
        if n in down:
            continue
        U = [t for t in range(P, H + 1, P) if last < t <= n]
        for t in (U if catch == "All" else U[-1:]):
            created[t] = n
        last = n
    return created

downs = [set()] + [set(c) for k in range(1, MAXD + 1) for c in itertools.combinations(range(1, H + 1), k)]
rows = []
for tname, tt in [("cron '0 */2 * * *'", CronDataIntervalTimetable("0 */2 * * *", "UTC")),
                  ("delta 2h", DeltaDataIntervalTimetable(timedelta(hours=2)))]:
    for catchup, catch in [(True, "All"), (False, "Latest")]:
        mism, wrong, ex = 0, 0, None
        for d in downs:
            r, m = real(tt, catchup, d), model(catch, d)
            if r != m:
                mism += 1
                ex = ex or {"down": sorted(d), "real": r, "model": m}
            wrong += r != model("Latest" if catch == "All" else "All", d)
        print(f"{tname:20s} catchup={catchup!s:5s} traces={len(downs)} mismatches={mism} wrong-model mismatches={wrong}")
        rows.append({"timetable": tname, "catchup": catchup, "model_catch": catch, "traces": len(downs),
                     "mismatches": mism, "wrong_model_mismatches": wrong, "first_mismatch": ex})
json.dump({"airflow_version": airflow.__version__, "rows": rows,
           "all_match": all(r["mismatches"] == 0 for r in rows)},
          open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results_conformance_airflow.json"), "w"),
          indent=1, default=str)
