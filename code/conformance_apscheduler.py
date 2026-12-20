"""Trace conformance: unmodified APScheduler 3.x vs. the model (model.py).

The real scheduler, job store, trigger, coalescing, max_instances check and
misfire-grace check are exercised; only the wall clock is replaced by a fake
clock and the thread pool by a synchronous executor that keeps an instance
"running" for the trace's job duration.
Scheduler unavailability at tick n = the scheduler does not wake at tick n
(e.g. the host is suspended) while using a persistent job store.
"""
import json, os, sys, logging
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(__file__))
import apscheduler
import apscheduler.schedulers.base as sbase
import apscheduler.executors.base as ebase
from apscheduler.schedulers.base import BaseScheduler
from apscheduler.executors.base import BaseExecutor, run_job
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.events import EVENT_JOB_EXECUTED
from model import Params, run_trace, all_traces, INF

logging.getLogger("apscheduler").setLevel(logging.CRITICAL)
T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
TICK = 60  # seconds per model tick
CLOCK = {"tick": 0}


class FakeDT(datetime):
    @classmethod
    def now(cls, tz=None):
        t = T0 + timedelta(seconds=CLOCK["tick"] * TICK)
        return t.astimezone(tz) if tz else t


sbase.datetime = FakeDT
ebase.datetime = FakeDT


class SyncExecutor(BaseExecutor):
    def __init__(self):
        super().__init__()
        self.executed = {}       # nominal tick -> start tick
        self.pending = []        # (job_id, release_tick)
        self.durations = {}

    def _do_submit_job(self, job, run_times):
        events = run_job(job, job._jobstore_alias, run_times, "apscheduler.executors")
        ran = [e.scheduled_run_time for e in events if e.code == EVENT_JOB_EXECUTED]
        rel = CLOCK["tick"]
        for rt in ran:
            nom = round((rt - T0).total_seconds() / TICK)
            self.executed[nom] = CLOCK["tick"]
            rel = CLOCK["tick"] + self.durations.get(nom, 1)
        self.pending.append((job.id, rel))

    def release(self, tick):
        keep = []
        for jid, rel in self.pending:
            if rel <= tick:
                self._run_job_success(jid, [])
            else:
                keep.append((jid, rel))
        self.pending = keep


class HarnessScheduler(BaseScheduler):
    def shutdown(self, wait=True):
        super().shutdown(wait)

    def wakeup(self):
        pass


def run_real(H, P, grace, down, durations):
    CLOCK["tick"] = 0
    ex = SyncExecutor()
    ex.durations = durations
    s = HarnessScheduler(timezone=timezone.utc)
    s.add_executor(ex, "default")
    s.add_job(lambda: None, IntervalTrigger(seconds=P * TICK, start_date=T0 + timedelta(seconds=P * TICK),
                                            timezone=timezone.utc),
              id="j", coalesce=True, max_instances=1, misfire_grace_time=grace)
    s.start()
    for n in range(1, H + 1):
        CLOCK["tick"] = n
        ex.release(n)
        if n not in down:
            s._process_jobs()
            ex.release(n)  # instances whose run times were all missed end at once
    s.shutdown(wait=False)
    return ex.executed


def main():
    H, P, D, MAXDOWN = 8, 2, 3, 3
    rows, total_ok = [], True
    for name, grace, W in [("aps_default", 1, 0), ("aps_nograce", None, INF)]:
        p = Params(H, P, D, MAXDOWN, W, "Latest", "Skip")
        n = mism = 0
        example = None
        for down, durs in all_traces(p, MAXDOWN):
            model = run_trace(p, down, durs)
            m_exec = {t: v[1] for t, v in model.items() if v[0] == "start"}
            real = run_real(H, P, grace, down, durs)
            n += 1
            if m_exec != real:
                mism += 1
                if example is None:
                    example = {"down": sorted(down), "durations": durs, "model": m_exec, "real": real}
        print(f"{name}: {n} traces, {mism} mismatches")
        rows.append({"config": name, "traces": n, "mismatches": mism, "first_mismatch": example})
        total_ok &= mism == 0
    # Discrimination check: deliberately wrong models must be rejected.
    mutants = []
    for label, grace, W, catch, ov in [
        ("W=INF instead of grace 1 s", 1, INF, "Latest", "Skip"),
        ("CATCH=All (nograce)", None, INF, "All", "Skip"),
        ("OVERLAP=BufOneLatest (nograce)", None, INF, "Latest", "BufOneLatest"),
        ("OVERLAP=BufAll (nograce)", None, INF, "Latest", "BufAll"),
        ("OVERLAP=Allow (nograce)", None, INF, "Latest", "Allow"),
        ("CATCH=None (nograce)", None, INF, "None", "Skip")]:
        p = Params(H, P, D, MAXDOWN, W, catch, ov)
        n = mism = 0
        for down, durs in all_traces(p, MAXDOWN):
            m_exec = {t: v[1] for t, v in run_trace(p, down, durs).items() if v[0] == "start"}
            n += 1
            mism += m_exec != run_real(H, P, grace, down, durs)
        print(f"mutant {label}: {mism}/{n} traces disagree")
        mutants.append({"mutant": label, "traces": n, "mismatches": mism})
    json.dump({"mutants": mutants, "apscheduler_version": apscheduler.__version__, "H": H, "P": P, "D": D,
               "max_down": MAXDOWN, "rows": rows, "all_match": total_ok},
              open(os.path.join(os.path.dirname(__file__), "results_conformance_apscheduler.json"), "w"),
              indent=1, default=str)


if __name__ == "__main__":
    main()
