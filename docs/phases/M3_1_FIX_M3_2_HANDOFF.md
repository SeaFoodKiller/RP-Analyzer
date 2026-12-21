# M3.1-FIX 与 M3.2 联合交接 · 2026-12-21

**工程未通过。保持关闭，待第二线 Architecture Review 和 Owner 决定。** 本地专用 Phoenix 已复开。下列 proof 链接从本机交接工作树进入受限证据目录，无需重新造数。[原机索引](../../../proof/README.zh-CN.md) · [复开与回退](M3_1_FIX_M3_2_RUNBOOK.md) · [提交后回执](../../../proof/HANDOFF_RECEIPT.json)

| Owner 决定 | 一线建议与复验入口 |
| --- | --- |
| FIX 能否单独收口 | 可单独审阅字段归属和分腿。先保留 F03、F04 与并发风险。看 [F 对比](../../../proof/versions/h31-f.diffstat)、[19 项](../../../proof/evaluation/scope.b597c011764aaa159eda3961a07ab34ff30a52e3.log)、[相邻例](../../../proof/evaluation/adjacent-b597c01.json)、[锁复现](../../../proof/harness-locks/README.md)。 |
| 哪些条文有依据 | [中文逐条审阅](../../../proof/domain/MCS_LAB.reviewed.zh-CN.md) · [八项意见](../../../proof/RULE_REVIEW.csv) · [异议及修订](../../../proof/domain/reviewer/02_review.zh-CN.md)。0.1.2 八项限 LAB，均待 Owner。 |
| QA 实际能看到什么 | [成交转出](../../../proof/cases.zh-CN.html#J03)和[批次](../../../proof/cases.zh-CN.html#J19)各含一条真实 RP 链路、两个证据对照及最终报告。[独立核对](../../../proof/evaluation/receipts-live-t.json)。 |
| 能否复查决策和评分 | [五分钟走读](../../../proof/phoenix/guide.html) · [逐条 Trace 与 Compare](../../../proof/phoenix/index.html) · [失联对照](../../../proof/phoenix/faults/comparison.json) · [复开命令](../../../proof/phoenix/commands.zh-CN.md)。在本机登录后使用。 |
| 是否扩大使用 | 暂缓。完整可复核 0/24 → 8/24，B 仍有关键错引。[独评报告](../evaluation/M3_2_INDEPENDENT.md) · [统计](../../../proof/confirmation/evaluation/summary.json) · [逐警报复查](../../../proof/confirmation/evaluation/alarm-review.json) · [26 项验收](../../../proof/GATES.csv)。 |

## 交付与权限

- H31 `8150da008a97691751ca8934b636be9c10e1813a` 相对 T2 `cbe63eda7ed81561c43f14f83c42635ceba866ee` 仅六份文档。[旧实验与负结果](M3_1_HANDOFF.md)原样保留。独立 MCS 为 `3e7fe9fe614fe2e626ae763e67066646aaaccd67`。
- F `b597c011764aaa159eda3961a07ab34ff30a52e3` 在 `m3/3.1-fix`，H31 至 F 共 9 个文件，+741/−34。T `046046eeab3efa826482a2976312c598cd64c5c1` 以 F 为祖先，[F 至 T](../../../proof/versions/f-t.diffstat)共 69 个文件，+6,777/−12。T 保留单独干净检出。
- H 为 T 在 `m3/3.2-domain-semantics` 上的直接文档子提交。[范围清单](../../../proof/versions/t-h.diffstat)仅含本交接、运行指引、独评、领域索引、工作状态、路线图、M3 设计状态和技术债。实际 H 由提交后回执给出。无推送、PR、合并、部署或后续阶段。
- Head 在 m31-fix 和 m32 维护 [接口](../architecture/M32_CONTRACT.md)、[正反例](../architecture/M32_EXAMPLES.json)、归属、服务与集成。m32-author 的 DomainAuthor32 只写领域相关文件。DomainReviewer32 独立读固定来源、候选和反例，意见留在证据目录。m32-producer 持有造数和后台回执，交质量端。m32-eval 独立定义参考、准入、校准、冻结及评分。m32-harness 独立核服务及默认路径。m32-phoenix 只消费获准导出和 CODE。共享宿主账号，工作树之间为逻辑隔离。服务另由子进程沙箱限制文件与网络。参考、映射和答案不进应用或 Git。
- Python 3.12.16，T 独立 wheel 摘要 `0e5466c532e1f1458038dcabc2be0b7891408fe3d01930409038363283112847`。环境差异、命令和退出码见[本机记录](../../../proof/commands.zh-CN.md)。本轮未授权新增 Gemini，E03 为 NOT_RUN。正式模型请求、重试、token、已知费用均为零。固定响应只测失败与回退。无自动 Judge、外部遥测或公司数据。

## M3.1-FIX 的四项差异

[原脚本](../../../proof/baseline/scope.log)在 H31 退出 1，11/19。F 退出 0，19/19。配合[变更前后原例](../../../proof/harness-m31-parity/history_differences.json)、[四条 T-A 授权读回](../../../proof/legacy-t/trials.json)和[新回归](../../test/rp_analyzer_quality/m31/test_scope.py)分开判断。下表路径从 `src/rp_analyzer_agent` 起算。

| 失败和最早失真处 | 修改、反例及仍需复核的范围 |
| --- | --- |
| G01 按片段取首个主体或检查号 | `understanding/scope.py::events`、`bound_events` 按子句、表头和行绑定。合行时 IF 等待与 FO 检查失败分开。同秒两轮各归其主。历史 J19 读回保留 IF 第三轮 WAITING 与 FO 第一轮 CHECKING_FAILED。见 `test_cells`、`test_two_rounds_one_second`。 |
| G02 用整笔状态代替实际腿 | `understanding/baseline.py::explicit` 与 `understanding/verify.py::review` 核交付号、腿、日期、角色和引文。J12 的 9:1 股票 SETTLED 与现金 REJECT 并存。只读到股票时不得确认现金。见 `test_receipt_date`、`test_proof_cannot_be_a_plan`。J02 仍只在同口径证据齐备时复算，两个金额不足以归因选价。 |
| G03 全文命中掩盖缺证 | `understanding/scope.py::needs`、`status_conflicts` 按对象与修订检查。同报告不同修订、不同申请和腿不能互补。见 `test_same_revision`、`test_status_conflict`。F 相邻例 14/16，漏同号过期及与接收并存的冲突。正式 A 两处过期后仍问接收，F03 暂不收口。 |
| G06 缩短展示丢掉限定 | `service/log_context.py::interpret_authorized` 与 `service/projection.py::render_saved` 只展示授权摘要或明确缺口。原长字段与超过七词的两个对照均读到限制。正式 A 仍有 52 项缺时点，F04 暂不收口。可匹配的投影损失与发布到读回差异均为零，说明需往报告生成上游查，不能用传输一致证明语义完整。 |

首个 19/19 版本在历史回放仍漏轮次和受理角色。第二版仍有 5 条中文回执误放。F 在 544 份历史原件的 4,965 个候选中，可判误放 179 → 0，误拒 754 → 939。难判 2,282、不可定位 1。历史回放只重验已有候选和摘要，未重发请求。F 和 T-A 共用的 6 个开发输入中，57 条事实、57 条引用、3 个缺口[语义一致](../../../proof/harness-m31-parity/dev-a-2.json)。该检查不涵盖所有确认输入。

## 规则、证据和授权终版

[清单与操作说明](../domains/README.md)约束 0.1.2，SHA-256 为 `bc20ab469f90252ce3b9a481e13dd8cf9161f60d4a16f279573d6d340a46ec2b`。0.1.0 先交 J03，0.1.1 加 J19，0.1.2 根据[初审](../../../proof/domain/reviewer/01_initial.zh-CN.md)限定 OPEN 全腿、短回执字段及 FO 依赖。FO 检查通过后处于 PROCESSING 仍可能阻塞，须核同修订完成。六个来源、十六处定位。八条独评 LAB_REVIEWED，Owner 全部 PENDING。CCD-03 有手工反例，确认集无跨修订验证。清单不代表生产市场规则。

真实开发例由 Ruby/Cucumber 向专用 RP 项目写入，普通成员读回 6 和 10 条消息。调查期 MCS 关闭。两次真实服务结果均可复核。以下检查以[集成用例](../../test/rp_analyzer_quality/m32/domain/test_integration.py)、[规则反例](../../test/rp_analyzer_quality/m32/domain/test_lab.py)和上方六例为依据。

| QA 问题 | 决策路径与证据变化 |
| --- | --- |
| 哪一次失败，能否继续读 | `service/worker.py::run_one`、`investigate` 与 `service/log_context.py::materialize` 固定原次、授权与快照。J19 在解释后发布前真正退出 86，由第二代租约接管，重新核权后单次提交。原中断跨度不伪造终点。撤权路径看 [30 项故障核对](../../../proof/harness-m31-parity/fault-check.json)。 |
| 哪些条文能用 | `domains/clearing/lab.py::select_rules` 先核项目、日期、产品、审阅和摘要，`supports_fact` 再限证据角色。错误绑定、撤回或恢复漂移不可沿用。见 `test_project_requires_positive_binding`、`test_approval_and_revision_do_not_drift`。 |
| G1 是否已经获接收 | `domains/clearing/rebuild.py::Investigation.give_up` 配合 `lab.py::match_receipt`、`terminal_outcome`。GU-01 指 08:00 仅提交受理。GU-02 下 08:10 接收属于 G2，作为 G1 证据被拒。09:00 G1 预期 ACCEPTED、实际 PENDING。GU-03 下 20:31 的 EXPIRED 仅说明后续观察。GU-04 要求另查持仓。删去收市行就不说过期，改为补查 G1 回执。见 `test_time_and_terminal`、`test_same_party_not_same_request`。 |
| IF 的等待能否归到 FO | `domains/clearing/rebuild.py::Investigation.batch` 与 `lab.py::explain_check` 按 CCD 的周期、修订、任务和本轮清单裁定。C2 修订 2 在 17:10 的 IF 第三轮预期 COMPLETED、实际 WAITING。FO 自身第二轮 CHECKING_FAILED。只有 IF 第三轮明列 FO 才能连接。前两轮还见时间门槛。删本轮清单保留两项观察并追问本轮，明确 none 另记。见 `test_same_clock_is_not_a_join_key`、`test_explicit_none_is_not_missing`。 |
| 最终给 QA 的内容 | `service/lab_analysis.py::attach`、`display` 控制引用、摘要和披露。`service/projection.py::read_report` 独立核权读回。`test_long_values_get_explicit_gap` 防静默截断。两例在第二次 GET 仍与发布一致。 |
| 谁核对应用结论 | 质量端 `test/rp_analyzer_quality/m32/evaluation/grade.py::score`、`check_citations` 按独立可见参考核时点、角色及每条引文。`test_grade.py::test_wrong_subject_round_time_role_or_assertion_value` 单改归属即拒。`telemetry/publish.py::deliver` 投递匿名记录并回读，服务不接触评分。 |

## 工程与可观测性

- [正常对照及冷重建](../../../proof/producer/replay-final.log)在两套空库各 614 条命令，含预期拒绝。确认与正常对照各套共 458 步。12 个新事件按结构指纹与历史及开发 28 个无交集。每事件两份输入只减一组证据。此数据反映 MCS LAB 的设计与限制，不代表生产语料。X03、X05 仍开放。
- 首次公开及相邻回放暴露计划行可见性，后续相邻例 14/16 暴露无检查号的独立 FO 被漏掉。修订后只保留 FO 局部观察。最终[公开](../../../proof/evaluation/public-kit-3.json)和[未见相邻例](../../../proof/evaluation/public-adjacent-4.json)各 16/16，合计 64 次授权 GET。开发 B 从 5/6 改为 6/6，补齐明确空清单。早期 Compare 保留原 5/6，未混入确认。
- F 默认路径首轮 41/43，late-owner 及 replaced 死锁，分别单跑通过。相邻回放也有死锁。T 在固定原次时使用 `FOR NO KEY UPDATE`，允许续租外键读，竞争写仍互斥。T 同计划同依赖[独立 wheel](../../../proof/harness-t30-install/verified.json)全量 43/43，另 48 项通过。F 故障套件业务 30/30，清理因受限 ps 退出 1，宿主另核身份清理。旧回归 107 加 10 项，新套件 69 项加 17 个子测。原安装检查首轮未带 TOML，按既有 wheel 边界改用原字节的源文件常量，摘要未变。[回归复跑](../../../proof/install/mac.json)通过。未更改共享 CI。
- Phoenix 23.0.0 本机认证实例，两条 T 实链 103 个跨度。确认集同例 A/B 共 48 次，1,246 个跨度、288 个 CODE 评分及 288 个跨度注释。[独立分页核对](../../../proof/evaluation/phoenix-confirmation.1.log)与[错配及补报检查](../../../proof/evaluation/controls-readback.1.log)均通过。关闭、正常、不可达、超时四路固定失败响应均保留确定性结果，单次发布、两次授权 GET。补报未增加业务读取、模型调用或发布。仅在本机导出匿名获准字段。

## 正式比较与处置

[冻结](../../../proof/evaluation/freeze.json)后仅跑一次 [A/B 清单](../../../proof/plan_ab.csv)。A 为 FIX，B 增加规则、确定性重建和报告集成。相同 RP 原次响应通过隔离回放服务，48 个执行各发布一次，96 次授权读回一致。[计量](../../../proof/confirmation/meter.json)与[独立核查](../../../proof/evaluation/receipts-confirmation.json)分别存档。评分器、数据和协议摘要见独评。真实 RP 开发例、固定响应和确认研究分开统计。

| 确认指标 | A | B |
| --- | ---: | ---: |
| 完整可复核 | 0/24 | 8/24 |
| J03 / J19 通过数，各 12 份 | 0 / 0 | 6 / 2 |
| 事实 F1 | 53.89% | 80.80% |
| 抽取 P50 / P95 毫秒 | 9.94 / 13.02 | 19.54 / 25.73 |
| 端到端 P50 / P95 毫秒 | 4301 / 6275 | 4205 / 6205 |

5 个事件改善、7 个持平、0 个下降。B 新增 72 项必要命中，少 0 项，24 份均不再单列可选业务日。例中 13:15 预期拒绝、实际待处理，B 看见后续过期就转查持仓，删掉后才追问接收。A 在两版都问接收。冻结警报 A 43、B 36，各涉及 12 份。独评逐项核回 78 项有据或表达等价，保留原分。B 一项将 20:31 收市查询写作断言 actual，错引 GU-01，应为独立观察及 GU-03。另漏两份终态断言的回执缺口、四份暂停或取消的实际断言，其中两份还漏取消状态。D04、D05 未通过。

**建议先修错引、缺口与时点，再校准中英同义、表头分引和非等待情形。** 已揭示数据只作回归。研究支持本批次有局部增益，尚不能归为某条规则的独立效果、Gemini 增益、生产准确率或节省工时。后续独立验证须另行决定。保留默认关闭和全部首次失败。
