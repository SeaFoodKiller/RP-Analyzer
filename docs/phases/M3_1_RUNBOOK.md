# M3.1 本地复验指南

仅用于经准入的公开合成数据。本机实验默认关闭。应用无权调用 MCS 或访问测试答案。下文带模型凭据的步骤会产生实际请求和可能的费用。不得把公司日志、个人信息、真实项目令牌或本机实验目录提交到 Git。

## 1. 从干净的 T 开始

实际在 macOS arm64、Python 3.12.16、uv 0.13.10 上执行。需要预热的 uv 缓存、本机 Docker 的 PostgreSQL 18.6、系统 sandbox-exec 和一份独立检出。不要在含用户修改的目录切换版本。选择未使用的证据目录。以下各节沿用这些变量。使用新路径会另建实验，**复核既有调用时保留第 5 节的原台账路径**。

```sh
umask 077
T=cbe63eda7ed81561c43f14f83c42635ceba866ee
test "$(git rev-parse HEAD)" = "$T" && test -z "$(git status --porcelain)" || exit 1
D="$PWD"
Q=test.rp_analyzer_quality
M="$D/test/rp_analyzer_quality/m31"
L=/Users/nick/.codex/worktrees/m31
E="$(mktemp -d)"
LAB="$L/lab/rp"
KIT=/tmp/rpa-m31-kit.SbIMD5
if ! test -f "$KIT/tools/check_study.py"
then
  KIT="$E/task"
  unzip -q /Users/nick/Downloads/RP_ANALYZER_M3_1_AGENT_KIT.zip -d "$KIT"
fi
uv --offline build --wheel
uv --offline sync --frozen --no-build --no-dev --no-install-project --extra service
uv --offline pip install --no-index --no-deps dist/*.whl
uv --offline pip check
PY="$D/.venv/bin/python"
"$PY" -B -m unittest -v "$Q.m31.test_analysis" "$Q.m31.test_model" "$Q.m31.test_parity" "$Q.m31.test_rp_semantics" \
  "$Q.m31.evaluation.test_grading" "$Q.m31.evaluation.test_study"
"$PY" -B -m unittest -v "$Q.m30.worker.test_boundaries" "$Q.m30.test_service" "$Q.m30.data.test_inputs"
(cd "$KIT/tools" && "$PY" -BS -m unittest test_check_study)
"$PY" -IB -m rp_analyzer_agent.understanding --offline < "$KIT/examples/visible.json"
```

`-I` 适用于安装包。仓库内测试以根目录为工作目录，不加 `-I`。测试替身走真实 SDK，测试中的 function_call 警告来自故意注入的非文本答复。评分器测试包含人工造出的 544 和缺一键的 543 个结果，只验证控制逻辑。

以下三项各自创建临时数据库。按顺序执行以减少模拟架构时钟和短租约的干扰。每次选择新输出目录。旧套件的 artifacts/m2-a.json 必须尚未生成。

```sh
mkdir "$E/mac"
M2_A_WORK="$E/mac" CI_COMMIT_SHA="$T" sh ci/regression.sh all
"$PY" -B -m "$Q.m31.faults" --out "$E/faults"
"$PY" -B -m "$Q.m30.evaluation" --tested "$T" --wheel dist/*.whl --out "$E/compat"
```

[受控 HTTP 故障](../../test/rp_analyzer_quality/m31/faults/README.md) 和 [M3.0 回归](../../test/rp_analyzer_quality/m30/evaluation/README.md) 可按名称诊断。保留完整批次与限项复跑。检查首次中断的原始时间和账本，不能因重试通过而覆盖第一次记录。

## 2. 造数和上报

复核既有失败时跳到第 3 节。重新采集使用新的专用实例、普通成员和空数据目录。不能对既有实验目录再次采集。测试端依次执行下列操作。

1. 按 [造数端](../../test/rp_analyzer_quality/m31/producer/README.md) 准备 MCS 提交 `3e7fe9fe614fe2e626ae763e67066646aaaccd67` 和一份独立 MCS_HOME。只在本机 18931 监听。先做 J02 两种时序和通过对照，随后做其余三类。对照依据来自测试预期和实际回执。签收数据时核对历史、快照、配对删除与跨分区重复。保留同表象异因的额外对照并排除出统计。
2. 按 [RP 测试端](../../test/rp_analyzer_quality/m31/rp/README.md) 准备专用 18081 实例，独立测试写入者和普通读者。Ruby 依赖见该目录 Gemfile.lock。先验证普通 smoke，再在 MCS 在线时用 collect.rb 执行四类 Cucumber 断言。J02 还需首败后的同名成功重试。检查原次和重试的数字 ID、层级、分页、时间窗和附件归属。
3. 测试端完成后在本轮 MCS 检出执行 `./mcs down --preserve`，保留造数回执。严禁把运行目录、测试配置和评分目录作为调查输入。调查进程的普通成员只有 GET 客户端，不将成员资格解读为平台强制的只读角色。

受限参数和独立参考均在版本库外。造数方可用同一私有计划与两个新库重建，不能用 Git 里的开发配方替代留出。当前批次由造数方在无 MCS 的情况下再核对一次，可在本机运行 `/bin/sh "$L/proof/cbe63eda7ed8/producer/recheck.sh"`，按脚本中的固定提交读取存档，输出另行重定向。

## 3. 不接触 MCS 的调查

```sh
(
  cd "$M/rp"
  export PATH="/opt/homebrew/opt/ruby@3.4/bin:$PATH"
  for f in J02 J03 J19 J12
  do ruby audit.rb --live "$LAB"/"$f"-* "$L/public/dev/inputs"
  done
  ruby controls.rb "$LAB"/J02-*
)
env -i PATH=/usr/bin:/bin /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' \
  "$PY" -B -m "$Q.m31.test_rp_semantics" --lab "$LAB"
"$PY" -B -m "$Q.m31.drill" --lab "$LAB" --out "$E/live"
env -i PATH=/usr/bin:/bin /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' \
  "$PY" -B -m "$Q.m31.parity" --lab "$LAB" --live "$E/live"
```

`drill` 先确认 18931 不可连，用临时数据库、独立 API 与 Worker 和 M3.0 的 CI、Dashboard 客户端，检查提交、恢复和历史查看。macOS 沙箱对调查进程拒绝本轮 MCS、测试代码、RP 采集目录、独立评价和开发材料的文件访问。完整离线单例可将最后一条命令的 `--live "$E/live"` 替换为 `--archive-only --family J02`。回放从保存的 RP 响应重建授权范围，比较业务投影和证据坐标。固定提取由测试替身提供。实链使用 A，实模评测使用独立准入的回放，不会把实际 RP 请求、项目或账号发往模型。

## 4. 实验边界与开发小试

M3.0 的原 API、默认绑定和 CI 保持关闭模型。新建独立绑定时限定 `environment=m31` 和 `log_profile=A`。登录口令和密钥从不写入绑定。原项目不原地切换策略。用 8 次逻辑操作及读取、图递归上限 29、220 次 HTTP、240 秒和 4 秒租约完成本机实链。二次读取、身份请求和恢复都扣账，查看报告独立核权。多于父级加六个步骤时，列出未读步骤。模型付费额度和这些运行限制各自独立。

B/C 服务路径仅用于专门授权的实验绑定。它要求 `approved_study` 对应独立清单摘要，清单经 `M31_GRANT` 指定，记录 arm、模型配置摘要和逐条允许的绑定、Launch、原次、选段摘要。发送前重新检查本地权限、当前代次和项目成员资格。凭据只给需要发送的进程。该路径在受控替身中验证。实际 Gemini 研究走下面的隔离调度器。

```sh
"$PY" -B -m "$Q.m31.smoke" --public "$L/public/dev" --out "$E/dev"
```

只运行 A 时不要传入 profile。需要另做付费开发试验时，在同一输出上设置 `M31_EXPERIMENT=public-synthetic` 并追加 `--profile "$PROFILE"`。只接受预先核准的四个公开文件。PROFILE 指向本机受控文件，含已配置的 GEMINI_MODEL 和 GEMINI_API_KEY。禁止在命令行展开或输出密钥。该开发试验不能冒充正式研究。

## 5. 冻结、断点和对账

在原受测目录使用原 wheel 和原账本。以下状态查询不发送请求。研究标签不放入模型上下文。读取私有材料与核准凭据的工作分别由评价者、Head 负责。

```sh
ST="$Q.m31.study"
ROOT="$L/private/evaluation"
STUDY="$L/private/study-cbe63eda7ed8"
INPUTS=254f69449c2322b6a78c590dd20465181e176fe86ffa8d73b63cf83d9b4ed696
CONFIG=b5e3caf0bf7d88283785434fc8652f745bcf7b4463d1e948ebf8015142804bd5
MODEL=gemini-3.8-flash
"$PY" -B -m "$ST" status --out "$STUDY"
```

从零建立新实验时，先由独立评价者按 [准入指南](../../test/rp_analyzer_quality/m31/evaluation/README.md) 重验来源和答案，再设未使用的 STUDY，重新核对 INPUTS。下面第一条命令会校验干净检出、安装包、选择策略、身份和计划，并打印新的研究摘要。已有实验上该命令只核对原冻结内容。不同的 wheel 字节或配置不能混用。只有实际启动已授权研究才运行第二条命令，CONFIG 必须来自此次冻结。**已完成的原研究无需再次启动**。

```sh
"$PY" -B -m "$ST" freeze --admitted "$ROOT/admitted" --out "$STUDY" --tested "$T" --inventory "$INPUTS"
M31_EXPERIMENT=public-synthetic "$PY" -B -m "$ST" run --admitted "$ROOT/admitted" --out "$STUDY" \
  --tested "$T" --inventory "$INPUTS" --study "$CONFIG" --profile "$PROFILE"
```

只有一个调度者，最多 6 个并发。SQLite 保留 reserved、sent、complete 和停发记录。完成结果按原摘要复用，发送后回执不明禁止重发。恢复时先核对状态、版本、权限、已扣账和等待要求。可恢复的传输中断或限流，在调度者复核且至少等待 60 秒及服务指示间隔后，用原命令把 run 换成 resume。身份、鉴权、用量等异常不能用此方法解除。保留失败与未发键，不能补抽至成功。

独立评价方只在整轮结束后执行下列命令。错误告警必须逐条复核，保留原始评分。模型不参与评分。

```sh
NEW="$E/evaluation"
"$PY" -BS -m "$Q.m31.evaluation" inventory "$ROOT" "$INPUTS"
"$PY" -BS -m "$Q.m31.evaluation" score "$ROOT" "$STUDY" "$NEW" --tested "$T" --study-sha256 "$CONFIG"
"$PY" -IB "$KIT/tools/check_study.py" score "$ROOT/admitted/inputs.csv" "$NEW/trials.csv" \
  --tested "$T" --study "$CONFIG" --model "$MODEL" --inventory-sha256 "$INPUTS"
"$PY" -IB "$KIT/tools/check_study.py" gates "$L/proof/cbe63eda7ed8/RESULTS.csv" --tested "$T"
```

首轮 T1 的受测检出为 `/Users/nick/.codex/worktrees/m31-tested/rp-analyzer-agent`，对应 `$L/private/study-b3eb4061299b` 和 `$L/proof/b3eb4061299b/pins.json`。只读审计时使用对应 T、CONFIG、wheel 和独立输出目录。不能把首轮的回复或评分写入 T2。两轮受测版本、前置修订记录与结果在 [联合交接](M3_1_HANDOFF.md) 分列。

## 6. Phoenix、停用与回退

对已完成的 T2 可以只读复核。项目、端口和实验目录须与本轮一致。T1 复核时把 REV 设为 b3eb4061299b，并使用相应检出。

```sh
REV=cbe63eda7ed8
PX="$L/lab/phoenix"
LEDGER="$L/proof/$REV/evaluation/ledger.ndjson"
"$L/lab/phoenix-env/bin/python" -IB "$M/telemetry/publish.py" --mode verify --formal \
  --key-file "$PX/evaluator.key" --receipts "$PX/formal-$REV" "$LEDGER"
```

[Phoenix 回读指南](../../test/rp_analyzer_quality/m31/telemetry/README.md) 说明独立环境、导出字段、发布、回读、控制组和停用。评价端只使用匿名键、研究版本、组、终态、物理尝试数和已保存的校验层 F1。核对写入回执不确定时先 verify，不能重新向模型或 RP 取数。关闭观察端不会改变报告或触发补发。

实验结束即停止调度并移除实验变量。正常服务继续使用原绑定，不为现有报告补做新语义推断。恢复旧版时用基线 wheel、原版配置与原数据库，单独保留实验绑定、数据库和证据，禁止把实验任务交给旧 Worker。临时 Analyzer 与 PostgreSQL 由脚本退出清理。保留本轮隔离的 RP 和 Phoenix 供二线复核，复核后仅停止本轮专用服务，保留卷及受限试验材料。
