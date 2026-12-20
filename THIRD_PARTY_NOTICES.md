# Third-party files

This repository contains copies of a few upstream source files, kept unmodified, so that
the semantics described in the paper can be checked against the exact code that was read.
Each file remains under its original license.

| Path | Origin | License |
|---|---|---|
| ext/k8s_cronjob_utils.go, ext/k8s_cronjob_controllerv2.go | kubernetes/kubernetes, pkg/controller/cronjob/ (default branch, retrieved 20 Dec 2026) | Apache License 2.0 |
| ext/airflow_timetables_interval.py, ext/airflow_config.yml | apache/airflow, airflow-core (default branch, retrieved 20 Dec 2026) | Apache License 2.0 |
| ext/temporal_workflow.go, ext/temporal_buffer.go, code/temporal_harness/scheduler/buffer.go | temporalio/temporal, service/worker/scheduler/ (default branch, retrieved 20 Dec 2026) | MIT License |
| tools/tla2tools.jar | tlaplus/tlaplus release v1.8.0 | MIT License |

SHA-256 hashes of the files in ext/ are in ext/SHA256SUMS.
All other files: Copyright (c) 2026 Tahir Husen Najir Mansuri, MIT License (see LICENSE).
