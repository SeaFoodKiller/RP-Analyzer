# M3.1-FIX 与 M3.2 本机复验

## 先看已有证据

无需重新造数或请求模型。原机证据根为工作树旁的 `m32/proof`。首屏是[本机交接索引](../../../proof/README.zh-CN.md)，六个开发例在 cases.zh-CN.html。每例可展开原文、终版、半开引文和拒绝原因。审核规则时看 domain/MCS_LAB.reviewed.zh-CN.md、RULE_REVIEW.csv、domain/reviewer/02_review.zh-CN.md 和 domain/revision-0.1.2/mcs_lab.toml。使用 [Phoenix 复开指南](../../test/rp_analyzer_quality/m32/telemetry/README.md) 重用原实例。直接入口为 [本机 Phoenix](http://127.0.0.1:16231)。登录后看证据中的 phoenix/guide.html 和 phoenix/index.html。复开仅需对应的本地库与登录文件。不要分享密钥或将证据目录发布到网络。

## 独立检查

从干净的 T 检出执行。固定使用 Python 3.12.16，锁定的 uv 环境和 service 依赖。KIT 指向联合任务包根目录，P 指向只读复核使用的外部证据，MCS_ROOT 指向固定的独立 MCS 源码。当前完整验收检查预期退出 1，表示四项尚未收口。先比对交接回执中的清单摘要再校验文件。

~~~sh
set -eu
umask 077
T=046046eeab3efa826482a2976312c598cd64c5c1
F=b597c011764aaa159eda3961a07ab34ff30a52e3
test "$(git rev-parse HEAD)" = "$T"
test -z "$(git status --porcelain)"
git merge-base --is-ancestor "$F" "$T"
uv --offline sync --frozen --extra service
PY="$PWD/.venv/bin/python"
"$PY" -B "$KIT/tools/check_kit.py" --plan "$P/plan_ab.csv"
rc=0
"$PY" -B "$KIT/tools/check_kit.py" --results "$P" --plan "$P/plan_ab.csv" || rc=$?
test "$rc" = 1
(cd "$P" && shasum -a 256 -c SHA256SUMS)
"$PY" -B "$KIT/regression/M31_SCOPE_REVIEW.py" "$PWD"
Q=test.rp_analyzer_quality
"$PY" -B -m unittest "$Q.m31.test_scope" "$Q.m31.test_analysis" "$Q.m31.test_model" \
    "$Q.m31.test_parity" "$Q.m31.test_rp_semantics" "$Q.m31.evaluation.test_grading" \
    "$Q.m31.evaluation.test_study" "$Q.m30.worker.test_boundaries" "$Q.m30.test_service" "$Q.m30.data.test_inputs"
PYTHONPATH="$PWD/src:$PWD/test" "$PY" -B -m pytest -q test/rp_analyzer_quality/m32
"$PY" -B docs/domains/check_sources.py "$MCS_ROOT"
"$PY" -B docs/domains/render.py --review "$P/RULE_REVIEW.csv" --output "$(mktemp -d)/review-copy.zh-CN.md"
~~~

完整重建可参考 [造数说明](../../test/rp_analyzer_quality/m32/producer/README.md)、[服务试验执行器](../../test/rp_analyzer_quality/m32/harness/README.md)、[独评预登记](../../test/rp_analyzer_quality/m32/evaluation/PROTOCOL.md)及本机 commands.zh-CN.md。旧档只读。新运行须有自己的输出目录、试验身份和专用库。已揭示批次只作回归。不可用再次执行补齐正式成绩。

## 试验及授权

1. 造数进程单独检出固定 MCS，用空库生成及冷重建。业务对照通过，测试侧故意改变一项断言。公开合成内容仅在本轮专用 RP 项目写入。Ruby 3.4.2、Cucumber 12.0.1 与 reportportal-cucumber-ruby 2.0.2 产生两次失败。真实写入与普通成员读回由不同身份执行。服务进程只拿读取身份，禁止访问 MCS。
2. 服务从 API 收取原次定位。应用在 macOS 子进程中运行 FastAPI TestClient、实际 worker 和 PostgreSQL。真实链路读取本机 RP。正式对照的稳定 RP 响应来自独立回放进程。两个独立数据库使用相同原次号、标题、片段、页码、身份范围和策略上限。数据库间互不复用报告。每次对照检查 1 次发布、2 次授权 GET、重复提交、来源正文摘要和读取链。故意中断在 interpreted 后、提交前，第二个进程通过租约接管。
3. 隔离器只允许服务连接回环地址的特定 RP 和数据库端口，拒绝读测试、MCS、质量和参考目录。生产者、应用与评分者共享宿主账号，人员和工作树之间只提供逻辑隔离。审阅服务器和评分端各自使用专用本地凭据。只用受控匿名结构向 Phoenix 导出。外部应用诊断文件仅适用本轮获准的公开合成日志。
4. 实验配置为 Project.environment=m32，公开项目别名 clearing-lab，log_profile=A，lab_mode 取 live_service 或 replay_service。A 无 domain_digest，B 指向独立审核的包摘要。两组均无模型调度。fixture_mode 只用于具备该摘要的隔离回放，固定了候选失败。真实 Gemini 的凭据、额度、模型、提示和传输均未启用。新实模研究需要另行授权。
5. 运行期只看健康回执，完成后独评进程核对计划、逐份投影和独立参考，再汇总 12 个事件。Phoenix 发布只消费封存数组、匿名跨度与独立分数。上报异常时先核对完整分页，仅补可确认缺失的观测。无需重跑 RP、服务或评分。

## 本机差异与回退

Docker Desktop 的常规端口转发无响应。本机适配器使用同一台 Docker Desktop 的本地 Unix 端点。每个库单独启动禁用容器网络的 PostgreSQL 18.6，桥接只监听 127.0.0.1，按临时所有权标识清理。旧测试保留原 SQL 和权限检查，仅替换数据库启动与清理入口。核对脚本和首败保存在 install 及 harness 证据中。虚拟机时钟比 macOS 慢约 44 分 25 秒。租约使用同一个数据库时钟，业务时点取可见日志，耗时按宿主单调时钟。不要跨时钟推断提交与 RP 原次的先后。

禁用导出只需不启动独立发布端。关闭追踪时移除 RPA_TRACE_DIR。停用 LAB 同时移除 M32_AUDIT_DIR、lab_mode、domain_digest、fixture_mode，恢复默认 log_profile=off。保留现存绑定及只读历史，不在原库原地更换策略或修改报告。新策略使用新绑定和独立存储。F 可从其独立工作树复验，回到 H31 时使用独立原版环境。F 保留了旧并发锁风险，T 才包含续租锁修复。撤回规则后旧决策保留历史版本，重新调查须重新核权并按当下有效规则绑定。该步骤不授予上线或部署许可。
