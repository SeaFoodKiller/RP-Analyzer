# M3.0 public service replay

Use a clean checkout at the tested revision, the Python 3.12 environment containing its non-editable service wheel, and the preloaded local PostgreSQL 18.6 Docker image. Run from the root with an unused output directory. Run each attempt in a different folder. Never point this runner at a live database. It provisions and removes only its own disposable Docker container via [postgres.sh](../postgres.sh).

```sh
python -B -m test.rp_analyzer_quality.m30.evaluation \
  --tested "$(git rev-parse HEAD)" --wheel "$WHEEL" --out "$NEW_OUTPUT"
```

[Assignments](__main__.py) select the controls and resource limits. Add `--only contract projects page-one` for a partial diagnostic. A partial replay cannot replace complete acceptance. The harness checks the wheel against the clean sources and the installed Python package, reconstructs the admitted [source](../data/README.md), then uses distinct child processes for the API, Workers, source and consumer examples. Only generated credentials are supplied. Test controls temporarily hold admission using a heartbeat in this isolated store so the Worker cannot claim a queued job before the fault schedule starts. The operational case uses actual daemon heartbeats. The [interrupt launcher](fault.py) only exits or stops on matching Worker events. It neither creates graph output nor controls the successor.

Review `plan.json` before comparing attempts. In each trial file, inspect requests, interrupt points, the independent source journal and snapshots of committed SQL rows. [Reconciliation](reconcile.py) counts separate report checks and compares the admitted source response digests, physical charges, graph steps and projections. The service does not receive test names, references or grades. `results.json` indexes the public test observations. A test receipt or matching hash alone never establishes a matrix pass. See the independent evaluation handoff for additional controls, separate live prerequisites and historical regressions.
