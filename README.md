# RP Analyzer

RP Analyzer is a Python application in development for investigating ReportPortal test failures. It aims to separate observations, possible explanations and verified causes.

**M1 Core · Accepted for offline investigation.** The [LangGraph workflow](src/rp_analyzer_agent/investigation/__init__.py) investigates synthetic failures with deterministic checks. The [independent evaluator](test/rp_analyzer_quality/evals/) grades the decisions and report. See the [review and acceptance scope](docs/phases/M1_REVIEW.md) and [delivery evidence](docs/phases/README.md#delivery-evidence).

The v0.4 design remains Draft. The [M2 work orders](docs/phases/M2_TASKS.md) and [Phoenix evaluation plan](docs/evaluation/M2_PHOENIX.md) cover core and evaluation readiness. The [integrated service and live pilot](docs/phases/TECHNICAL_DEBT.md#m2-carryover) remain deferred.

[**Architecture Documentation Baseline v0.4 · Draft**](docs/README.md) · [Delivery roadmap](docs/phases/README.md) · [Research track](docs/research/README.md)

[**Architecture map · v0.4**](docs/architecture/README.md) · [Investigation flow](docs/architecture/README.md#investigation-flow) · [Independent evaluation](docs/architecture/README.md#independent-evaluation)

## Repository map

| Path | Purpose |
| --- | --- |
| [src/rp_analyzer_agent](src/rp_analyzer_agent/) | Production package, investigation contracts, reusable skills, domain packs and adapters |
| [test/rp_analyzer_quality](test/rp_analyzer_quality/) | Software tests, independent evaluation assets and optional quality reporting |
| [config/profiles](config/profiles/) and [config/projects](config/projects/) | Execution settings and project bindings |
| [labs](labs/) and [prompts](prompts/) | Historical [M0 probes](docs/phases/M0_REVIEW.md) and development experiments |
| [deploy](deploy/) | Reserved for packaging and deployment instructions |
| [artifacts](artifacts/) | Local run outputs ignored by Git |

## Local checks

Use Python 3.12 and uv. From the repository root, validate the lockfile and build the application wheel without calling a model.

```sh
uv lock --check
uv build --wheel
```

With the wheel installed in an activated Python 3.12 environment, run these modules from the repository root. The console script still prints a greeting. C02 proves the query returned zero logs. C03 shows why a denied read leaves the total unknown.

```sh
python -B -m test.rp_analyzer_quality.evals.m1 prepare
python -B -m test.rp_analyzer_quality.evals.m1 demo --case C02 C03
python -B -m test.rp_analyzer_quality.evals.checks
```

These public checks require no credentials. The [M1.3 probes](test/rp_analyzer_quality/evals/experiments/m13/README.md) have separate controls for Phoenix and Gemini. Prior authorizations applied only to the recorded runs.

Local Gemini experiments use `GEMINI_MODEL` and `GEMINI_API_KEY`. Keep credentials out of Git and use synthetic inputs. Run the existing experiments from the repository root so their prompt paths resolve.

For a smaller input-only check, use the [six-case starter pack](docs/evaluation/TEST_DATA_PRODUCER.md#public-starter-pack). The six cases cover attempt identity and log availability.

## Project decisions

- [M0 independent review](docs/phases/M0_REVIEW.md)
- [Software tests and evaluation](docs/evaluation/README.md)
- [Decision records](docs/adr/README.md)
- [Architecture principles](docs/architecture/principles.md)
- [Contributor responsibilities](AGENTS.md)
