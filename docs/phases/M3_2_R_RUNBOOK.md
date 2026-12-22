# RP Analyzer M3.2-R 运行、复现与回退指南（Runbook）

> **安全边界**：本指南默认所有命令均在**完全离线模式**下运行，**绝不触发真实 Gemini API 调用、不修改业务 ReportPortal、不推送远端**。真实模型调用仅在显式指定授权配置文件与环境变量时执行，且禁止将 `.env`、凭据、确认集原始日志或隐藏参考答案提交至 Git 或发送至外部服务。

---

## 1. 环境前置与从空工作区安装

### 1.1 依赖清单
- **操作系统 / CPU**：macOS arm64（或兼容 Linux x86_64/arm64）
- **Python / 包管理**：Python `3.12.16`、`uv`（锁定文件 `uv.lock`）
- **数据库（用于服务与 M3.0 回归）**：PostgreSQL `18.6`（本机 Docker Desktop Unix-socket 封装 `pg32r` 或原生本地 PostgreSQL）
- **可选实链组件**：Ruby + Cucumber（本地 MCS `3e7fe9f` 造数与写入专用 RP）、本地 ReportPortal `5.15.6`、独立 Phoenix `23.0.0` 环境

### 1.2 从空工作区冷安装（零外部模型调用）

```bash
# 1. 检出本机交接分支并核实干净状态
cd "$WORK"
git rev-parse HEAD
git status --short

# 2. 按锁文件同步依赖（缓存齐全时可加 --offline）
uv sync --frozen --extra service

# 3. 核验领域规则包与冻结 MCS 来源一致（只读）
PYTHONPATH="$WORK/src" .venv/bin/python -B docs/domains/m32r/check_sources.py "$MCS_SRC"
```

---

## 2. 离线全量回归（默认零真实模型调用）

```bash
cd "$WORK"
PY="$WORK/.venv/bin/python"

# 1. M3.1 二线 19 项对照（预期：19 checks, 19 passed, 0 failed）
"$PY" -B "$KIT/regression/M31_SCOPE_REVIEW.py" "$WORK"

# 2. 历史 M3.0 / M3.1 单元测试（预期：Ran 117 tests ... OK）
QPKG=test.rp_analyzer_quality
"$PY" -B -m unittest \
  "$QPKG.m31.test_scope" "$QPKG.m31.test_analysis" "$QPKG.m31.test_model" \
  "$QPKG.m31.test_parity" "$QPKG.m31.test_rp_semantics" \
  "$QPKG.m31.evaluation.test_grading" "$QPKG.m31.evaluation.test_study" \
  "$QPKG.m30.worker.test_boundaries" "$QPKG.m30.test_service" "$QPKG.m30.data.test_inputs"

# 3. 历史 M3.2 离线回归（预期：93 passed, 17 subtests passed）
PYTHONPATH="$WORK/src:$WORK/test" "$PY" -B -m pytest -q test/rp_analyzer_quality/m32

# 4. M3.2-R 全部离线单测、领域审阅、造数、独评、遥测与 RP 契约（预期：210 passed, 55 subtests passed）
PYTHONPATH="$WORK/src:$WORK/test" "$PY" -B -m pytest -q \
  test/rp_analyzer_quality/m32r/test_domain_pack.py \
  test/rp_analyzer_quality/m32r/test_domain_review.py \
  test/rp_analyzer_quality/m32r/test_impl_a.py \
  test/rp_analyzer_quality/m32r/test_impl_b.py \
  test/rp_analyzer_quality/m32r/test_m32r_wiring.py \
  test/rp_analyzer_quality/m32r/producer \
  test/rp_analyzer_quality/m32r/evaluation \
  test/rp_analyzer_quality/m32r/telemetry \
  test/rp_analyzer_quality/m32r/rp
```

---

## 3. PostgreSQL 18.6 服务恢复、P2 对照与干净 Wheel M3.0 43 项回归

### 3.1 `V01` 行为对照、多页/删页、跨进程恢复与 P2 六项控制（零 Gemini 调用）

```bash
cd "$WORK"
PYTHONPATH="$WORK/src:$WORK/test" .venv/bin/python -B -m pytest -v \
  test/rp_analyzer_quality/m32r/test_impl_b.py \
  test/rp_analyzer_quality/m32r/harness/test_harness_m32r.py \
  test/rp_analyzer_quality/m32r/test_p2_controls_service.py
# 预期：53 passed（全部 P2-1..P2-6、19/20/21/40/41 分页与删页、跨进程崩溃接管、撤权、禁用开关通过）
```

### 3.2 干净 `T` 非可编辑 Wheel M3.0 43 项 + 8 操作 OpenAPI 套件

> 注意：必须对干净冻结代码提交 `T` 构建 wheel 并安装到独立虚拟环境（非 editable），校验 `git rev-parse HEAD == $T_SHA` 与工作树干净。

```bash
T_SHA="5f4c16d8dcb4fd6cc85cab0b0b351074a840f20d"
uv build --wheel --out-dir "$RUN/proof/dist"
uv venv --python "$WORK/.venv/bin/python" "$RUN/lab/wheel-venv"
uv export --frozen --extra service --no-emit-project --no-hashes -o "$RUN/lab/m30_reqs.txt"
uv pip install --python "$RUN/lab/wheel-venv/bin/python" --offline -r "$RUN/lab/m30_reqs.txt"
uv pip install --python "$RUN/lab/wheel-venv/bin/python" --offline --no-deps \
  "$RUN/proof/dist/rp_analyzer_agent-0.1.0-py3-none-any.whl"

"$RUN/lab/wheel-venv/bin/python" -B -m test.rp_analyzer_quality.m32r.harness.m30_regression \
  --tested "$T_SHA" \
  --wheel "$RUN/proof/dist/rp_analyzer_agent-0.1.0-py3-none-any.whl" \
  --out "$RUN/proof/p5/m30_pg_43"
# 预期：{'PASS': 43}，输出 served.json（8 操作 OpenAPI）与 43 份独立收据
```

---

## 4. 显式授权下的实验回放与真实模型模式

### 4.1 关键环境变量说明（禁止写入 Git）

| 变量名 | 用途 | 默认值 / 边界 |
| --- | --- | --- |
| `ANALYZER_CONFIG` | 服务项目与调用方注册表路径 | 必须显式配置；默认项目不启用 `m32r` |
| `PGHOST` / `PGPORT` / `PGDATABASE` / `PGUSER` / `PGPASSWORD` | 专用 PostgreSQL 18.6 连接参数 | 仅连隔离实验库，绝不写业务库 |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | 仅 Head 调度器在**显式授权合成实验**读取（来自工作区外 `.env`） | 默认未加载；常规服务与离线测试从不读取 |
| `M32R_REPLAY_PACKET` | 离线只读回放已录制的提取数据包（`R-D0`/`R-D` `calls=0`） | 可选；带 SHA-256 校验，防篡改 |
| `M32R_REPLAY_EXPLANATION_PACKET` | 离线只读回放已录制的解释数据包（`R-E`） | 可选；校验 `facts_digest` 逐字节一致 |
| `M32_AUDIT_DIR` | 实验室阶段审计快照导出目录 | 默认关闭 |
| `RPA_TRACE_DIR` | 实验室匿名跨度日志目录（不记录原始日志文本） | 默认关闭 |

### 4.2 可断点续跑的 7 组实验驱动（仅限获准合成输入）

```bash
# 仅在明确授权真实 Gemini API 且完成 E02 冻结后执行；已封存键不会重复实发
PYTHONPATH="$WORK/src:$WORK/test" "$WORK/.venv/bin/python" -B \
  "$WORK/test/rp_analyzer_quality/m32r/harness/study_driver.py" \
  --inventory "$INVENTORY_CSV" \
  --plan "$PLAN_CSV" \
  --inputs-dir "$INPUTS_DIR" \
  --hist-root "$RUN/hist-08c0b4c" \
  --work-root "$WORK" \
  --env-file "/path/to/authorized/.env" \
  --out-dir "$OUT_DIR" \
  --kit-root "$KIT" \
  --concurrency 6 \
  --seed 3202

# 台账审计（退出 0 全 OK；退出 1 有诚实保留的非 OK；退出 2 结构违规）
python3 -B "$KIT/tools/study.py" audit \
  --inventory "$INVENTORY_CSV" \
  --plan "$PLAN_CSV" \
  --results "$OUT_DIR/results.csv"
```

---

## 5. 本机专用 Phoenix `16331` 复开、只读分页核对与离线走读

```bash
# 1. 启动或检查本轮专用 Phoenix 23.0.0（端口 16331 / 16332，与旧 16231 完全隔离）
"$PHOENIX_PY" -B "$WORK/test/rp_analyzer_quality/m32r/telemetry/serve.py" \
  "$RUN/lab/phoenix" --http-port 16331 --grpc-port 16332

# 2. 只读分页回读核验（零写入，验证 512 运行 / 9,191 spans / 3,072 CODE / 276 物理调用）
cd "$WORK"
PYTHONPATH="$WORK/src:$WORK/test:$WORK" .venv/bin/python -B \
  -m rp_analyzer_quality.m32r.telemetry.publish \
  --trials "$RUN/private/phoenix/confirm_trials_512.json" \
  --scores "$RUN/private/phoenix/confirm_scores_512.json" \
  --stages "$RUN/private/phoenix/confirm_stages_512.json" \
  --receipts "$RUN/private/phoenix/receipts_confirm" \
  --key "$RUN/lab/phoenix/evaluator.key" \
  --lane confirmation \
  --candidate "5f4c16d8dcb4fd6cc85cab0b0b351074a840f20d" \
  --pack "4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5" \
  --mode verify
# 预期输出：status="verified", runs=512, spans=9191, model_calls=276, writes=0, continuations=97

# 3. 浏览器打开离线/在线走读页
#    file:///Users/nick/rpa-m32r.Cy2dWPRX/proof/phoenix/index.html
#    登录 http://127.0.0.1:16331 后可点击同例 R-B/R-C、R-C/R-D、R-D0/R-D、R-S/R-D、R-D/R-E 对比链接
```

- **停止专用 Phoenix**：`"$PHOENIX_PY" -B "$WORK/test/rp_analyzer_quality/m32r/telemetry/serve.py" "$RUN/lab/phoenix" --stop`

---

## 6. 禁用实验开关、恢复与回退

### 6.1 运行期零停机禁用 M3.2-R
1. 在项目注册表（`ANALYZER_CONFIG`）中将目标项目的 `lab_mode` 移除或置为 `null`，并将 `log_profile` 维持默认 `"off"`（且移除 `environment: "m32r"`）。
2. 重启服务 worker 后，所有新调查自动回到 M3.0 确定性主路径，已提交的历史报告仍可通过授权 `GET /api/v1/reports/{report_id}` 正常只读复开；若调用方权限被撤回，服务立即返回 `403 FORBIDDEN`。

### 6.2 故障恢复与异常处理
- **Worker 崩溃恢复**：PostgreSQL 租约过期后第二代 worker 自动接管并校验原次快照与权限；若在 `interpreted` 后、`publish` 前崩溃，接管后完成单次提交且无重复发布、无额外模型请求（见 `test_pg_cross_process_recovery_after_interpreted_before_publish`）。
- **Phoenix 不可达或超时**：质量端外置推送遵循失败即止（无重试、`writes=0`），业务服务不依赖 Phoenix，离线 `business_sha256` 逐字节不变（见 `RUN/proof/phoenix/faults_receipt.json`）。
- **Provider 故障 / 429**：`GeminiDispatcher` 遇 401/403/模型身份错配/连续故障立即熔断停发；遇 429 冷却后仅恢复**未发送**键，绝不静默重试已发送键，且已登记的首次失败永不覆盖。

### 6.3 代码与版本回退
```bash
# 完全回退至继承基线 B（34fc33c），不触碰任何共享远端分支
git -C "$WORK" checkout 34fc33c119a0cc40292e9111319da89a46809626
```
