# RP Analyzer

RP Analyzer is a Python application in development for investigating ReportPortal test failures. It aims to separate observations, possible explanations and verified causes.

**Repository status** — The v0.4 design is in draft. The repository includes an offline investigation path and quality checks. See the [M2 work orders](docs/phases/M2_TASKS.md) and [Phoenix evaluation plan](docs/evaluation/M2_PHOENIX.md) for the proposed read-only pilot.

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

Local Gemini experiments use `GEMINI_MODEL` and `GEMINI_API_KEY`. Keep credentials out of Git and use synthetic inputs. Run the existing experiments from the repository root so their prompt paths resolve.

For a network-free check, use the [public test data and replay commands](docs/evaluation/TEST_DATA_PRODUCER.md#public-starter-pack). The six cases cover attempt identity and log availability.

## Project decisions

- [M0 independent review](docs/phases/M0_REVIEW.md)
- [Software tests and evaluation](docs/evaluation/README.md)
- [Decision records](docs/adr/README.md)
- [Architecture principles](docs/architecture/principles.md)
- [Contributor responsibilities](AGENTS.md)
