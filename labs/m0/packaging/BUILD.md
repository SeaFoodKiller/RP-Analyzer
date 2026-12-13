# M0-04 · Offline build on macOS arm64

The [M0](../../../docs/phases/M0.md) trial used project sources at `cbdb5cd9b5aacf040d1fec5fb1ca7889c1290f53`, macOS 26.6 arm64, CPython 3.12.16, uv 0.13.10 and Python's bundled pip 26.3 for preparation. The site target remains untested.

## Reproduce from the repository root

First verify the existing lock. Only `prepare` needs PyPI access. It stores about 16 MiB under ignored `artifacts/m0/build-macos-arm64/wheels/`. Skip it when the verified wheel set is already present.

```sh
uv lock --check --python 3.12 --offline --no-cache --no-python-downloads
"$(uv python find --offline --no-cache 3.12)" -I -S labs/m0/packaging/probe.py prepare
```

Run acceptance separately on a host that permits `/usr/bin/sandbox-exec`. A denied sandbox launch is a failed run.

```sh
"$(uv python find --offline --no-cache 3.12)" -I -S labs/m0/packaging/probe.py
```

[Locked runtime](locked.txt) records the 26 wheels selected from `uv export --frozen --no-dev --no-emit-project`. The [candidate](candidate.txt) adds 21 wheels resolved by `uv pip compile` against those pins, including LangGraph 1.3.3, LangChain Core 1.9.4 and langchain-google-genai 4.5.4. The [build backend](backend.txt) pins uv-build 0.13.10 separately. Each pin carries the selected wheel's SHA-256. The root manifest and lock stay unchanged.

## Local results

| Check | Observed on 2026-12-12 |
| --- | --- |
| M0-04-NET | The macOS profile applied `(deny network*)`. A loopback connect returned `EPERM`. The child used a clean environment, temporary home and uv offline with caches disabled. |
| M0-04-LOCK / ARTIFACTS | Lock check passed, SHA-256 `5bd58e8edf6d1d43eae8032e6d743c75354096ba2c28605432cfbe9cd2567789`. All 48 wheels matched. |
| M0-04-WHEEL | Forced isolated PEP 517 build with no index and hashed backend produced `rp_analyzer_agent-0.1.0-py3-none-any.whl`, SHA-256 `a851b85a635224d01fd3df40f23019e8c48bc99b47d046dbfaffd0b3b33ad0ee`, identical across runs. |
| M0-04-BASE / GRAPH | Separate fresh installations passed `uv pip check`. Both imported the installed project and google-genai 3.6.1 from outside the checkout. The candidate imported `ChatGoogleGenerativeAI` and compiled a one-node graph. Two invocations on [settle-1](../../../test/rp_analyzer_quality/evals/datasets/dev/clearing/evidence/m0-v1.json) each returned `50.00` for expected minus actual. |
| M0-04-NEG | A third fresh install used a copy excluding only `langgraph-1.3.3-py3-none-any.whl`. uv exited 1 as expected. |

```text
error: No solution found when resolving dependencies
  cause: Because langgraph was not found in the provided package locations and you require langgraph==1.3.3, we can conclude that your requirements are unsatisfiable.
```

The candidate also runs [M0-02 local conversions](provider_shapes.py). Inspect the SDK and adapter ID checks separately. A successful installation does not establish end-to-end call correlation. No provider was contacted. Site packaging, live behavior and checkpoint recovery need separate checks. To roll back, remove the ignored trial wheel directory. Temporary environments and project wheels expire at process exit.
