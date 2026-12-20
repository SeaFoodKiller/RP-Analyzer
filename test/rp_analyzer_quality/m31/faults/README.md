# M3.1 服务故障复验

本套件使用本地 HTTP 替身提供合成 RP 响应，启动已安装的 API、独立 Worker 和一次性 PostgreSQL 18.6。它只验证服务工程行为。真实 RP、真实 Gemini 及盲评各自另行验收。

从仓库根目录运行。需要本地 Docker 已缓存 `postgres:18.6`、Python 3.12 和锁定的 uv 依赖。建议和其他数据库演练串行执行。无需配置 RP、模型或数据库凭据。

```sh
uv sync --offline --frozen --extra service
proof=$(mktemp -d)
.venv/bin/python -B -m test.rp_analyzer_quality.m31.faults --out "$proof/all"
```

结果写入新目录。先查看 `summary.json` 的受测提交、检查程序摘要、计划与各项结果，再看各同名 JSON 中的 HTTP 结果、SQL 快照、来源收据及中断记录。`source.json` 记录扩展后合成响应集的摘要。任一项失败，程序保留当次证据并返回非零。限项复验可追加一个或多个 `--case resume-body` 选项并更换输出目录。

| 要核查什么 | 控制变量与判断 |
|---|---|
| D02、D03 的读取范围和时点 | `stable` 的父级第 21 条是唯一金额表。四个嵌套步骤记录不同账户和两轮请求。日志跨过 UTC 零点，业务日另列。`tie` 只调整第二页首行的时间使它与第一页末行相同。另测同名账号、同名重试步骤、内联 JSON、损坏断言、缺页、空页、403 和超时。 |
| D05 的原始证据是否变化 | `resume-*` 在第二页落盘、图尚未记录该页时退出，待租约自然失效后接管。`publish-*` 在解读之后、发布复核之前暂停同一代 Worker。分别保持原样或只改正文金额、表头、步骤名，核对相同 ID 与时间下的摘要变化、停发原因及历史查看。 |
| D06 的调用和动作上限 | 4 个子步骤加父级共需 6 次逻辑动作。6 个子步骤刚好用满 8 次，7 个子步骤留下一个未读目标。另测物理请求预算耗尽和准入后已过期。 |
| G04 的撤权 | `denied` 撤去唯一金额来源。`conflict` 增加反证，`publish-contrary` 在最后复核时撤去该反证。另用 `resume-contrary` 验证接管时失权。检查金额、派生值、其他独立事实、项目撤权和已发布报告的当前访问权。 |
| G05 的重复调查 | `model-resume` 只用合成凭据，SDK 的 HTTP 传输由 `httpx.MockTransport` 代替。生成一次固定答复后暂停旧代，让新代接管发布，再放行旧代、重交同键并读取两次。比对传输次数、代次、报告数与响应内容。 |

## 一次走读

父级第 21 条为何能支持差额？`adapters/reportportal/logs.py::read_pages` 按原次所有者串起两页。`service/log_context.py::materialize` 把已核验的页映射回片段。`understanding/verify.py::review` 核对角色、币种和反证后计算实际减预期。对照 `stable.json` 和 `missing.json`，前者应引用父级第二页的日志 41000 并给出 −100 HKD，后者应显示已读 20 条且缺页。再看 `resume-body.json`，同一日志内容被替换时，`service/evidence.py::compare_sources` 应在恢复前阻止混合发布。
