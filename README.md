# What Happens to a Missed Run? Replication package (v1.1.0)

Missed-run and overlap semantics of cron, systemd timers, Kubernetes CronJob, APScheduler,
Apache Airflow and Temporal, as one TLA+ model, with conformance checks against real code.

## Requirements
Java 11+ (TLC jar in tools/), Python 3.11+ with numpy and matplotlib, `pip install "apscheduler<4"`,
Go 1.22+ (Temporal harness), and a separate virtualenv with `apache-airflow-core` (Airflow check).

## Reproduce
    python3 tla/run_matrix.py small        # 270 TLC runs, small bounds  -> tla/results_matrix.json
    python3 tla/run_matrix.py main         # 270 TLC runs, main bounds   -> tla/results_matrix_main.json
    python3 tla/run_fullgraph.py main      # full state graphs           -> tla/results_fullgraph_main.json
    python3 code/conformance_tlc.py        # mirror vs TLC, small bounds
    python3 code/conformance_tlc_main.py   # mirror vs TLC, main bounds (state counts)
    python3 code/conformance_states.py small   # mirror vs TLC: identical state SETS (TLC -dump)
    python3 code/conformance_states.py main
    python3 code/negative_control_states.py    # equal counts, different sets -> detected
    python3 code/conformance_apscheduler.py
    (cd code/temporal_harness && GOFLAGS=-mod=mod GOPROXY=off go build -o harness . && ./harness > temporal_traces.jsonl)
    python3 code/conformance_temporal.py
    <airflow-venv>/bin/python code/conformance_airflow.py
    python3 code/sim.py                    # Monte-Carlo study + AB-NFB age-threshold sweep
    python3 code/analysis.py && python3 code/gen_tables.py   # figures, tables, numbers for the paper

## Layout
- tla/MissedRuns.tla — the specification; tla/run_*.py — TLC drivers; results_*.json — raw results
- code/model.py — executable mirror; code/sim.py — simulator; code/conformance_*.py — checks
- code/temporal_harness/ — Go harness around Temporal's unmodified buffer.go (sha256 file included)
- ext/ — source files read for the semantics (with SHA256SUMS); semantics.md — evidence table
- paper/ — LaTeX sources of the manuscript

License: MIT

## v1.1.0
Adds the proposed age-bounded newest-first backfill policy (AB-NFB, overlap rule `BufAllAged`,
constant `AGE`) to the specification, the model and the simulator; adds exact state-set
conformance against TLC state dumps and a negative control.
