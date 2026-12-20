# Missed-run and overlap semantics: evidence table (v0.1, 20 Dec 2026)

Every row below was read from the product's own source code or official documentation.
Source files are saved in `ext/` (fetched 20 Dec 2026 from the default branch on GitHub).

| System / setting | Missed times (CATCH) | Overlap (OVERLAP) | Deadline (W) | Evidence |
|---|---|---|---|---|
| Vixie cron / cronie | None (missed times are not run) | Allow (a new run starts even while the old one runs) | 0 | Cronitor troubleshooting guide (cron starts the job even if the previous run is still running); cron has no persistence of last run |
| systemd timer, `Persistent=false` | None | Skip (if the unit is still active it is "simply left running"; no new instance) | 0 | systemd.timer(5) man page |
| systemd timer, `Persistent=true` (anacron analogous) | Latest (fires once if at least one run was missed) | Skip | none | systemd.timer(5), Persistent= |
| Kubernetes CronJob, `Allow` (default) | Latest (`mostRecentScheduleTime` returns only the most recent unmet time; earlier ones are never started) | Allow | none unless `startingDeadlineSeconds` | `pkg/controller/cronjob/utils.go` (mostRecentScheduleTime); `cronjob_controllerv2.go` (syncCronJob); current docs page "Job creation" |
| Kubernetes CronJob, `Forbid` | Latest | BufOneLatest (no new Job while one is active; `LastScheduleTime` not advanced, so the newest unmet time is retried on later syncs) | `startingDeadlineSeconds` (tooLate check) | `cronjob_controllerv2.go` lines with `ForbidConcurrent`, `tooLate` |
| Kubernetes CronJob, `Replace` | Latest | Replace (active Jobs deleted, newest time started) | as above | `cronjob_controllerv2.go` `ReplaceConcurrent` |
| APScheduler 3.11.3, defaults | Latest (`coalesce=True`: `run_times[-1:]`) | Skip (`MaxInstancesReachedError`: run times dropped, `next_run_time` still advanced) | `misfire_grace_time` = 1 s (default) | `schedulers/base.py` `_process_jobs`; `executors/base.py` `submit_job`, `run_job`; job_defaults in `base.py` |
| Airflow 3, `catchup=True`, `max_active_runs=1` | All (a DagRun for every interval not yet run) | BufAll (runs wait; scheduler does not create more runs above the limit) | none | `airflow-core/.../timetables/interval.py` `next_dagrun_info`; `config.yml` `max_active_runs_per_dag` (default 16), `catchup_by_default` |
| Airflow 3, `catchup=False` | Latest (`_skip_to_latest`) | Allow up to 16 active runs | none | same files |
| Temporal Schedules, Skip (default) | All within catchup window (default 1 year) | Skip — **the oldest** due time is started, newer ones in the same batch are skipped | catchup window | `service/worker/scheduler/workflow.go` `processTimeRange`, `addStart`; `buffer.go` `ProcessBuffer` |
| Temporal, BufferOne | All | BufOneFirst (keeps the oldest waiting time, skips newer) | catchup window | `buffer.go` |
| Temporal, BufferAll | All | BufAll (max buffer 1000, `MaxBufferSize`) | catchup window | `buffer.go`, `workflow.go` |
| Temporal, TerminateOther | All | Replace (effectively newest time) | catchup window | `buffer.go` |
| Temporal, AllowAll | All | Allow | catchup window | `buffer.go` |

## Version note found during extraction (Kubernetes)
Older Kubernetes docs (e.g. v1.29) said that with more than 100 missed schedules the
controller *does not start* the Job. Current source (`utils.go`) and current docs say it
only records a `TooManyMissedTimes` warning and **still starts the most recent missed
schedule**. The paper must state the version it describes (current main, Dec 2026).

## Key behavioural contrast (confirmed on real code, see conformance results)
Outage covering nominal times 2 and 4, scheduler back at tick 5:
- Kubernetes Forbid / systemd Persistent: runs time 4 (newest), drops 2.
- Temporal Skip (default): runs time 2 (**oldest**), drops 4 — stale data.
- APScheduler defaults: drops both (grace 1 s).
- Airflow catchup + max_active_runs=1, Temporal BufferOne/All: runs both, late.
