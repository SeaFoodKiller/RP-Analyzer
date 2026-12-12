# RP Analyzer

RP Analyzer is a Python application in development for investigating ReportPortal test failures. It aims to separate observations, possible explanations and verified causes.

**Repository status** — The [offline investigation](src/rp_analyzer_agent/investigation/__init__.py) and [independent evaluation](test/rp_analyzer_quality/evals/) are available for synthetic development cases. The installed console command still prints a greeting. Use the Python module below to follow a case. The [roadmap](docs/phases/README.md#delivery-evidence) records outstanding acceptance and pilot work.

[**Architecture Documentation Baseline v0.4 · Draft**](docs/README.md) · [Delivery roadmap](docs/phases/README.md) · [Research track](docs/research/README.md)

[**Architecture map · v0.4**](docs/architecture/README.md) · [Investigation flow](docs/architecture/README.md#investigation-flow) · [Independent evaluation](docs/architecture/README.md#independent-evaluation)

## Repository map

| Path | Purpose |
| --- | --- |
| [src/rp_analyzer_agent](src/rp_analyzer_agent/) | Production package, investigation contracts, reusable skills, domain packs and adapters |
| [test/rp_analyzer_quality](test/rp_analyzer_quality/) | Software tests, independent evaluation assets and optional quality reporting |
| [config/profiles](config/profiles/) and [config/projects](config/projects/) | Execution settings and project bindings |
| [labs](labs/) and [prompts](prompts/) | Existing learning experiments |
| [deploy](deploy/) | Reserved for packaging and deployment instructions |
| [artifacts](artifacts/) | Local run outputs ignored by Git |

## Local checks

Use Python 3.12 and uv. From the repository root, validate the lockfile and build the application wheel without calling a model.

```sh
uv lock --check
uv build --wheel
```

With the application installed in an activated Python 3.12 environment, compare a complete empty read with a denied read. These commands use public synthetic data and require no credentials.

```sh
python -B -m test.rp_analyzer_quality.evals.m1 prepare
python -B -m test.rp_analyzer_quality.evals.m1 demo --case C02 C03
```

The [optional M1.3 probes](test/rp_analyzer_quality/evals/experiments/m13/README.md) have separate controls for Phoenix and Gemini. Historical request allowances are exhausted.

Local Gemini experiments use `GEMINI_MODEL` and `GEMINI_API_KEY`. Keep credentials out of Git and use synthetic inputs. Run the existing experiments from the repository root so their prompt paths resolve.

For a smaller network-free input check, use the [six-case starter pack](docs/evaluation/TEST_DATA_PRODUCER.md#public-starter-pack). The six cases cover attempt identity and log availability.

## Project decisions

- [M0 independent review](docs/phases/M0_REVIEW.md)
- [Software tests and evaluation](docs/evaluation/README.md)
- [Decision records](docs/adr/README.md)
- [Architecture principles](docs/architecture/principles.md)
- [Contributor responsibilities](AGENTS.md)
