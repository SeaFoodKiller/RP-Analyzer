# RP Analyzer M3.2-R T2 · 信任边界修复一线联合交接报告

> **状态声明**：本机 M3.2-R T2 信任边界修复、多角色独立审计与全量离线/真实 PostgreSQL 验证均已完成并锁定于唯一冻结候选提交 **`T = de584a4bc08f2587177ec8b8be99bb3337a66b85`**。**默认继续保持关闭（`log_profile="off"`），仅本地提交，未推送、未创建 PR、未合并至共享分支、未部署、未启动 M3.3。** 本报告建议将冻结候选 `T` 提请 **第二线 Architecture Review**，**不代表 Owner 最终验收或生产批准**（`mcs_lab.give_up 0.2.0` 仍保持 `LAB_REVIEWED / owner_production_approval = PENDING`）。

[独立评价报告](../evaluation/M3_2_R_T2_INDEPENDENT.md) · [M3.2-R 运行与回退手册](M3_2_R_RUNBOOK.md) · [上轮 M3.2-R 交接](M3_2_R_HANDOFF.md) · [中文领域规则包 0.2.0](../domains/m32r/GIVE_UP_PACK_0_2_0.zh-CN.md) · [技术债更新](TECHNICAL_DEBT.md#m32-r-t2-local-evidence--26-december-2026)

---

## 1. 冻结版本、隔离基线与核心摘要

| 项目 | 精确核定值 |
| --- | --- |
| **来源仓库与开发分支** | `SeaFoodKiller/RP-Analyzer` · 来源分支 `m3/3.2-r-business-investigation` · 本地工作分支 `work/m32r-t2`（未推送） |
| **核定起点基线 `B`（= 上轮交接 `H0`）** | `c1ab6bd7046fa8a6ffc52eddb00d075f320fa855`（较钉死基线新增 `0` 提交） |
| **上轮实模实验冻结提交 `T0`** | `5f4c16d8dcb4fd6cc85cab0b0b351074a840f20d`（历史结论、旧评分、失败性能目标完整保留） |
| **T2 第一轮候选中转 `T_r1`（透明审计记录）** | `1e0fe96bd9bfe6bb5454cb99f621d7eac46ee96c`（独立领域审阅 `PASS`，但独立评价在真实 PG GET 报告上实测检出 `D1`–`D4` 并拒收，促使完成二次收紧修复与 `grade_t2 v2` 预冻结校准） |
| **本轮最终冻结受测候选 `T`** | **`de584a4bc08f2587177ec8b8be99bb3337a66b85`**（Tree SHA：`75e0a317209cb874c7612f670acd392222881c59`） |
| **干净非可编辑 `T` Wheel** | `rp_analyzer_agent-0.1.0-py3-none-any.whl`（SHA-256 `184234bc147f9ef07bc10b18f927e07415dc7b8127b7e7a8457578f172c3eb1d`） |
| **锁定依赖清单 `uv.lock`** | SHA-256 `d7ac1a9980ba67b3b712ba197b63b6eedb6d02b7e9eca54af92b6c61d28d9807`（Python `3.12.16`） |
| **文档交接提交 `H1`** | `T` 的直接仅文档子提交（仅含 4 份文档更新，精确 SHA 记于仓库外本地回执 `RUN/proof/HANDOFF_RECEIPT_T2.json`，避免文档自引用） |
| **领域规则包（逐字节未动）** | `mcs_lab.give_up 0.2.0`（SHA-256 `4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5`，`LAB_REVIEWED / owner_production_approval = PENDING`）；旧版 `MCS_LAB 0.1.2`（`bc20ab46…`）逐字节未动 |
| **独立合成输入包（Producer）** | `t2-synth-v1.0.0`（58 例，`inventory_sha256 = 347cdd1446e3f3a41a8f636bcfa3741acddf4a52909528616a218cfb28702686`，双进程冷启动 0 字节漂移） |
| **独立版本化 T2 裁判** | `test/rp_analyzer_quality/m32r/evaluation/grade_t2.py`（版本 `m32r-t2-v2`，SHA-256 `e50ab637ce9698e7d1b65dd1594ac6158a466c608213028e5b0701d2ba4d3f56`，AST 零导入 `rp_analyzer_agent`）；旧 `m32`/`m32r` `grade.py` 逐字节未动 |
| **新增真实模型 API 请求** | **`0` 次**（全程 `M32R_OFFLINE_ONLY=1` + 发送入口硬拦截 `DispatchOfflineError` + 运行期计数 `get_provider_dispatch_stats()["live_network_calls"] == 0` + 回放包记录四重交叉验证） |
| **13 项门控索引（`RUN/proof/GATES.csv`）** | **13 / 13 `PASS`**（`check_handoff.py --tested de584a4bc08f2587177ec8b8be99bb3337a66b85` 退出 `0`；其中 `SERVICE` 附 2 项透明披露的非关键润色备注、`T2-04` 附非阻断运行时边界说明） |

---

## 2. 独立分工与角色隔离登记

所有一线实施、造数、适配集成、独立领域审阅与独立评价均在隔离工作树中分角色执行，私有参考答案仅封存于 Git 与 `src/` 之外的本地受限目录（`RUN/private/eval_t2/references_t2.json`，`0600`）：

| 角色 | 独立分支与主要提交 | 职责边界 |
| --- | --- | --- |
| **Head Agent（总控）** | `work/m32r-t2` · 最终冻结 `T = de584a4b` | P0 基线与隔离 PG 18.6 环境准备、修前探针留证、子任务协调合并、冻结 `T`、构建非可编辑 wheel、运行全量回归与 M3.0 43 项套件、整理仅文档交接 `H1` 与 13 项清单 |
| **Independent Test Data Producer** | `work/m32r-t2-producer` · `ee23c55f` | `test/rp_analyzer_quality/m32r/producer/{t2_pack.py,test_t2_producer.py}`；生成 58 例独立合成输入包（`T2-01..T2-06` + CCD 回归，0 答案键、0 历史确认集重叠、双进程冷重放 0 漂移） |
| **Implementation Agent A** | `work/m32r-t2-impl-a` · `b8a17e32` → `20686225`（`B6`）→ `f05c3c90`（`D1`/`D2`/`D4`） | `contracts.py`、`verify.py`、`simple.py`、`test_t2_impl_a.py`；字段级可信投影与拒收血缘、防拼接与矛盾映射、修订失配阻断、换日/预期来源与中文多子句/改写解析 |
| **Implementation Agent B** | `work/m32r-t2-impl-b` · `d742c016` → `81a13968`（`B1`–`B5`/`O3`–`O5`）→ `aea27e21`（`D3`/`#12`/`#27`） | `domain_tools.py`、`workflow.py`、`render.py`、`test_t2_impl_b.py`；按目标腿选包与省规门控、不可读覆盖与 CCD 隔离、E06 邻居/单位/D04 修复、受理角色渲染、冲突去重与 `next_check` |
| **Adapter & Integration Agent** | `work/m32r-t2-adapter` · `759ceb9f` → `93106e21`（`B3b` + `SERVICE`）→ `3afb958b`（锁紧 `D1`–`D4`） | `provider.py`、`prompts.py`、`harness/service_runner.py`、`harness/run_historical_ra.py`、`test_t2_adapter.py`、`test_t2_service_acceptance.py`；消除 9 处静默切片、结构化边界诊断、`M32R_OFFLINE_ONLY=1` 与调用统计、按上下文计算回放规则摘要、37 项真实 PG 服务验收套件 |
| **Independent Domain Reviewer** | `work/m32r-t2-domain-review` · `672ff77a`（测试锁定未改） | 不参与规则编写与生产代码修改；首轮在 `2c877f77` 实测拦下 `B1`–`B6`（`FAIL`，107/117），复审 `1e0fe96b` 与最终 `de584a4b` 均全绿 `117/117 PASS`，签发 Gate **`T2-04 = PASS`** |
| **Independent Evaluation Agent** | `work/m32r-t2-eval` · `582a3239`（`v1`）→ `0298bde9`（`v2` 预冻结校准） | 独立准入 58 例输入包、私有参考封存、33 谕示 + 202 单因素 GET 变异校准、只读审计历史 276 份实模保存响应；首轮在 `T_r1 = 1e0fe96b` 检出 `D1`–`D4`（`FAIL`），最终在冻结 `T = de584a4b` 签发 `T2-07 = PASS`、`T2-08 = PASS`、`PROBE = PASS`、`SERVICE = PASS_WITH_RESIDUAL_NOTES`（Track B 32 PASS + 2 非关键润色备注 + 0 FAIL / 34） |

---

## 3. 核心业务走查（Worked Business Walkthroughs）

按 `AGENTS.md` 与任务书第 6 节要求，以下给出三笔覆盖正例、缺口保留与修前典型失败的可复核端到端业务走查（全部摘自最终冻结 `T = de584a4b` 的真实 PG 授权 GET 报告与探针实测）：

### 3.1 一笔可读 Give-Up 正例：`t2_02_stable_explicit_mapping_rs`（对比反例 `t2_04_fx_with_if_neighbor`）

| 业务问题 | 追踪代码（`path::symbol`） | 机制与可观测结果 |
| --- | --- | --- |
| 确定性路径 `R-S` 能否在不依赖模型猜解的情况下，仅凭稳定映射行把原腿与结果腿唯一绑定？ | [simple.py](../../src/rp_analyzer_agent/m32r/simple.py) · `_parse_explicit_line` → [verify.py](../../src/rp_analyzer_agent/m32r/verify.py) · `_evaluate_link_constraints` | 识别稳定显式映射行 `request G1 \| source T17:B rev 1 -> result T17:B rev 2`，建立 `result_for_request` 与 `result_revision_of` 唯一已核验关联，并同时核对任何已接受回执的修订钉死。 |
| 规则包是否仅对已授权范围内的目标腿（`IF` `trade_give_up`）生效，而不在同日志含 `IF` 旁单时污染 `FX` 目标？ | [workflow.py](../../src/rp_analyzer_agent/m32r/workflow.py) · `resolve_pack_rules` → [domain_tools.py](../../src/rp_analyzer_agent/m32r/domain_tools.py) · `_resolve_target_product_scope` / `_select_target_pack` / `_run_give_up_checks` | 对 `IF` 目标 `G1` 动态选中 `mcs_lab.give_up 0.2.0` 对应条文；同日志存在 `SIM-IF` 旁单但目标为 `FX`（`t2_04_fx_with_if_neighbor`）时，仅保留直接观察差额 `+2 lots` 且 `rule_ids = []`。 |
| 真实 PostgreSQL 两次授权 GET 读回的最终报告是否业务可读、与库内 `render_saved` 一致且零二次重调查？ | [render.py](../../src/rp_analyzer_agent/m32r/render.py) · `project_to_business` → [test_t2_service_acceptance.py](../../test/rp_analyzer_quality/m32r/test_t2_service_acceptance.py) · `test_t2_service_business_case_end_to_end_over_real_pg` | **真实 PG GET（`arm=R-S, outcome=COMPLETE`）**：`disc:1` 输出 `目标 T17:B rev 2 数量差异：独立查询读回 7 lots，测试预期 6 lots（来源：选中腿 T17:B rev 1 预期来源 = 6 lots），相差 +1 lots，断言实测 7 lots，首次可见于 10:10 独立结果查询，无法确认变化发生在哪一步。`，精确附着 `GU2R-04/05/08` 与可区分 `next_check`；对比 `t2_04_fx_with_if_neighbor` 输出 `目标 T88/L rev 2 ... 相差 +2 lots` 且 `rule:*` 引文为 `0` 条。证据：`RUN/proof/service_t2/service_t2_cases.json`、`RUN/proof/eval_t2/t2_service_grading_report.json`（均 `m32r-t2-v2` `strict=1`）。 |

### 3.2 一个正确保留缺口例：`t2_01_two_fields_one_resolved`（并列对照 `t2_01_rejected_999_with_actual`）

| 业务问题 | 追踪代码（`path::symbol`） | 机制与可观测结果 |
| --- | --- | --- |
| 同一行断言同时失败两个字段（`数量应为 6 手，实测 7 手；价格应为 125 点，实测 130 点`），而读回表缺 `price` 列时，系统是否拒绝“静默丢弃第二字段后报空缺口 `COMPLETE`”？ | [simple.py](../../src/rp_analyzer_agent/m32r/simple.py) · `_parse_explicit_line`（`.finditer()`）→ [verify.py](../../src/rp_analyzer_agent/m32r/verify.py) · `_extract_assertion_pairs` → [domain_tools.py](../../src/rp_analyzer_agent/m32r/domain_tools.py) · `_run_give_up_checks` | 第一轮候选 `T_r1 = 1e0fe96b` 因 `.search()` 仅匹配首个子句而静默丢弃 `price`（被独评拦下为高危 `D1`）。修复后（`f05c3c90` + `aea27e21`）保留全部子句级 span，逐字段独立比对且禁止跨字段借值或预期/实测互换。 |
| 最终 PG GET 报告是否同时呈现已核实差异与未核实字段的具体缺口，而绝不把断言实测充当独立读回？ | [render.py](../../src/rp_analyzer_agent/m32r/render.py) · `project_to_business` → [test_t2_impl_a.py](../../test/rp_analyzer_quality/m32r/test_t2_impl_a.py) · `test_d1_multi_clause_chinese_and_english_assertions_extract_and_verify_all_fields` + [test_t2_impl_b.py](../../test/rp_analyzer_quality/m32r/test_t2_impl_b.py) · `test_d1_two_fields_one_resolved_downstream_surfaces_both_mismatch_and_unresolved_price_gap` | **真实 PG GET（`arm=R-D, outcome=EVIDENCE_GAP, limitations=['unverified_readback_field']`）**：同时输出 `disc:1`（`lots +1`，`GU2R-04/05/08`）、`disc:2`（`目标 T17/L rev 2 价格仅见于测试断言（独立读回未获核实）：预期 125 点，断言实测 130 点，不可将断言充当独立读回。`，`GU2R-06/08`）、`gap:26`（明确区分“未能从已核验读回中提取 `price`，不代表原始日志缺失”）以及覆盖两字段的 `next_check`；`m32r-t2-v2` 严格分 `1`。并列对照 `t2_01_rejected_999_with_actual` 拒收 `candidate_id="m_rb_1:lots"`（`COLUMN_MISMATCH`），保留同事件同伴 `account=B` 与断言 `6 vs 7`，全披露面零 `999`/`+993` 泄露。 |

### 3.3 一个最有价值的修前失败例：`H0` 下的 `rejected_with_actual` 与 `fx_with_IF`（`probe-before` 2/8 → `probe-after` 8/8）

| 对比维度 | 修前基线 `H0 = c1ab6bd7`（`RUN/proof/probe-before.json`, exit `1`） | 最终冻结 `T = de584a4b`（`RUN/proof/probe-after.json` + PG GET, exit `0`） | 对应修复代码与回归测试 |
| --- | --- | --- | --- |
| **`rejected_with_actual`**（候选 `lots=999` 拒收且断言带 `actual=7`） | 虽在校验层标 `COLUMN_MISMATCH`，但下游直接读取 `ev.fields`，使未核实 `999` 回流并制造 **`outcome = CONFLICT`（假冲突 `999 vs 7`）**。 | 仅通过 [contracts.py](../../src/rp_analyzer_agent/m32r/contracts.py) · `VerifiedEventRecord.trusted_field_facts()` 消费已核验事实，输出 **`outcome = EVIDENCE_GAP`**、非空字段级拒收决策 `("rejected", "COLUMN_MISMATCH")`、保留断言 `预期 6 / 断言实测 7` 与 `GU2R-06/08`、`gap:unverified_readback_field`；`999` 与 `888` 换值后可信 GET 报告逐字一致。 | [contracts.py](../../src/rp_analyzer_agent/m32r/contracts.py) · `VerifiedEventRecord`、[verify.py](../../src/rp_analyzer_agent/m32r/verify.py) · `verify_proposals`、[test_t2_impl_a.py](../../test/rp_analyzer_quality/m32r/test_t2_impl_a.py) |
| **`fx_with_IF`**（FX 目标 `T88/L` 伴随同日志 `T99 SIM-IF` 旁单） | 规则选择器按整日志默认/并集放行 `IF`，导致旁单由 `SIM-SF` 变为 `SIM-IF` 后向 FX 目标越权挂载 `GU-IF-ONLY`（并在 `provider.py` 回放侧仍按 IF 规则摘要校验）。 | 按目标腿解析产品并禁用多行片段兜底、大小写兼容英文 `FX Give-Up`、`provider.py::fetch_proposals` 透传 `context=context` 计算省规后 `canonical_digest({})`；无论旁单为 `SF` 还是 `IF`，`T88/L` 均输出 **`+2 lots`、`rule_ids = []`**。 | [workflow.py](../../src/rp_analyzer_agent/m32r/workflow.py) · `resolve_pack_rules` / `rules_payload_for_arm`、[domain_tools.py](../../src/rp_analyzer_agent/m32r/domain_tools.py) · `_resolve_target_product_scope`、[provider.py](../../src/rp_analyzer_agent/m32r/provider.py) · `fetch_proposals`、[test_t2_domain_review.py](../../test/rp_analyzer_quality/m32r/test_t2_domain_review.py)（17/17 未改动通过） |

---

## 4. 13 项验收门槛总表（全部锁定于最终冻结 `T = de584a4bc08f2587177ec8b8be99bb3337a66b85`）

完整可机检清单位于 `RUN/proof/GATES.csv`（经 `check_handoff.py "$RUN/proof/GATES.csv" --tested de584a4bc08f2587177ec8b8be99bb3337a66b85` 校验 `index_complete: true`、`all_marked_pass: true`、退出码 `0`）：

| 编号 | 责任角色 | 状态 | 实测摘要（`T = de584a4b`） | 本地证明路径（相对 `RUN/proof/`） |
| --- | --- | --- | --- | --- |
| **`BASE`** | Head | **PASS** | 核定 `B = H0 = c1ab6bd7`、`T0 = 5f4c16d8`；留存修前 `probe-before.json`（2/8）与修后 `probe-after.json`（8/8）；全部独立角色与工作树已登记隔离 | `base_and_scope_receipt.json` |
| **`T2-01`** | Implementation A | **PASS** | 字段级拒收血缘（`event_id:field`）、同伴字段保留、遗漏数量不空完成、双字段部分解决（`D1` 关闭，`strict=1`）、正例 `+1` 保持；`test_t2_impl_a.py` 20/20 | `pytest_m32r_non_pg_T.log` |
| **`T2-02`** | Implementation A | **PASS** | 禁止跨行拼接、矛盾映射阻断、`result_revision_of` 与 `result_for_request` 双检 `REVISION_MISMATCH`（`B6` 关闭）、同账户跨请求隔离、`R-S` 显式映射与 2 页 21 条分页通过 | `pytest_m32r_non_pg_T.log` |
| **`T2-03`** | Implementation A | **PASS** | 拦截换日开盘行冒充读回（`OPENING_RECORD_NOT_READBACK`）、禁止无依据杜撰预期来源（`UNGROUNDED_EXPECTATION_ORIGIN`）、区分三类数值来源与首见时点、正例来源恢复（`D2` 核心恢复，附 1 项来源传透润色备注） | `pytest_m32r_non_pg_T.log` |
| **`T2-04`** | Domain Reviewer | **PASS** | 未改动 `test_t2_domain_review.py`（`672ff77a`）+ 既有领域测试 **117/117 PASS**；`B1`–`B6` 全部闭环修复；`give_up_pack 0.2.0` 与 `MCS_LAB 0.1.2` 逐字节未动（`LAB_REVIEWED / owner_production_approval=PENDING`） | `domain_t2/t2_04_domain_review_receipt.json` |
| **`T2-05`** | Implementation B | **PASS** | 消除 E06 被拒/过期邻单假账户差异、修复无单位表价与 `CNH` 假冲突及 `points vs USD` 停算、修复历史 `D04` 两错 + `D3`/`#27`/`#12`/`D4`（均 `strict=1`），保留 `F03`/`F04`/`D05` 与 CCD 回归；`test_t2_impl_b.py` 23/23 | `pytest_m32r_non_pg_T.log` |
| **`T2-06`** | Adapter | **PASS** | 消除 9 处静默切片、25/25 线缆边界非静默精确定位、`B3b` 上下文省规回放、`M32R_OFFLINE_ONLY=1` 拦截；只读核清历史 276 份实模保存响应（如实标明 21 例 `INVALID/schema` 原文未归档） | `eval_t2/t2_06_prior_packets_diagnosis.json` |
| **`T2-07`** | Independent Evaluation | **PASS** | `grade_t2.py`（`m32r-t2-v2`，`e50ab637…`）AST 零导入应用代码、冻结旧裁判逐字节未动、评价单测 **83 passed / 17 subtests**、私有参考 **33/33 谕示 + 202/202 单因素 GET 变异 100% 检出** | `eval_t2/t2_07_08_calibration_admission.json` |
| **`T2-08`** | Independent Evaluation | **PASS** | Producer 58 例 `t2-synth-v1.0.0` `ADMITTED`、双进程冷重放 0 漂移、0 禁答键、0 可见泄露、0 历史确认集重叠、私有参考隔离且 `live_model_calls = 0` | `eval_t2/t2_07_08_calibration_admission.json` |
| **`PROBE`** | Independent Evaluation | **PASS** | 原件 `M32R_T2_PROBES.py`（未改）`2/8 → 8/8 PASS`（exit 0）；全部补强核验（显式拒收决策、同伴保留、`D1` 双字段部分解决、零杜撰来源、正例恢复、`R-S` 显式映射与中文改写分表头）全通过 | `eval_t2/t2_probe_audit.json` |
| **`SERVICE`** | Integration | **PASS** | 真实 PG 18.6 `test_t2_service_acceptance.py` **37/37 PASS**（34 例幂等提交 + 两次授权 GET 与 `render_saved` 一致 + 二次 GET 零重跑 + 发布后撤权 `200→403` + `live_network_calls=0`）；独评 Track B **32 PASS + 2 非关键润色备注 + 0 FAIL / 34**（Track A `22/33`，9 例为参考同义词/表征严格性、2 例为非关键润色备注） | `eval_t2/t2_service_grading_report.json` |
| **`DEFAULT`** | Integration | **PASS** | 全量 `m32r` **398/398**（含 `harness + P21–P26` **22/22**）、`M31_SCOPE_REVIEW` **19/19**、`m30/m31` **117/117**、`m32` **93/93**、`check_sources.py` OK；干净非可编辑 `T` wheel 下 M3.0 43 项 PG 回归 **`{'PASS': 43}`** + **8 个 OpenAPI 操作** 全部通过；默认 `log_profile="off"` | `p2_verification_summary_T.json` |
| **`SCOPE`** | Head | **PASS** | 离线环境变量 + 发送入口拦截 + 运行期 `live_network_calls == 0` + 回放记录四重交叉核验新增实模零请求；上轮目录只读未改；`T..H1` 仅文档差异；未推送/未合并/未部署/未启动 M3.3 | `base_and_scope_receipt.json` |

---

## 5. 复跑、核验与默认停用/回退步骤

### 5.1 完全离线复跑入口（`M32R_OFFLINE_ONLY=1`，零真实模型调用）

```bash
cd "$WORK"
PY="$WORK/.venv/bin/python"
T="de584a4bc08f2587177ec8b8be99bb3337a66b85"

# 1. 核对 T 与 H1 仅文档差异
git diff --name-only "$T"..HEAD

# 2. 原件 8 项定向探针（预期 exit 0，8/8 true）
M32R_OFFLINE_ONLY=1 "$PY" -B "$KIT/checks/M32R_T2_PROBES.py" "$WORK"

# 3. 领域规则包源码只读核验与独立领域测试（预期 117 passed）
M32R_OFFLINE_ONLY=1 PYTHONPATH="$WORK/src" "$PY" -B docs/domains/m32r/check_sources.py "$MCS_SRC"
M32R_OFFLINE_ONLY=1 PYTHONPATH="$WORK/src:$WORK/test" "$PY" -B -m pytest -q -rs \
  test/rp_analyzer_quality/m32r/test_t2_domain_review.py \
  test/rp_analyzer_quality/m32r/test_domain_pack.py \
  test/rp_analyzer_quality/m32r/test_domain_review.py \
  test/rp_analyzer_quality/m32/domain

# 4. 全量 m32r 套件（含真实 PG 18.6 服务验收 37 项与 harness/P2 22 项，预期 398 passed, 55 subtests passed）
M32R_OFFLINE_ONLY=1 M32R_LAB_DIR="$RUN/lab" M32R_PG32R="$RUN/lab/bin/pg32r" \
  PYTHONPATH="$WORK/src:$WORK/test" "$PY" -B -m pytest -q -rs test/rp_analyzer_quality/m32r

# 5. 干净非可编辑 T wheel 上 M3.0 43 项 PG + 8 操作 OpenAPI 回归（预期 {'PASS': 43}）
env -u PYTHONPATH M32R_OFFLINE_ONLY=1 "$RUN/lab/wheel-venv/bin/python" -B \
  -m test.rp_analyzer_quality.m32r.harness.m30_regression \
  --tested "$T" --wheel "$RUN/proof/dist/rp_analyzer_agent-0.1.0-py3-none-any.whl" \
  --lab-dir "$RUN/lab" --pg32r "$RUN/lab/bin/pg32r" --out "$RUN/proof/m30-recheck"

# 6. 核对 13 项门控索引完整性（预期 exit 0，13/13 PASS）
python3 -B "$KIT/tools/check_handoff.py" "$RUN/proof/GATES.csv" --tested "$T"
```

### 5.2 默认停用与回退边界
- **默认关闭**：生产与普通服务项目默认配置保持 `log_profile = "off"`（不进入 `m32r` 实验链路、不加载 `mcs_lab.give_up 0.2.0`、不加载 `.env` 中的任何外部模型凭据）；关闭或回退只需在项目注册表中保持/恢复 `log_profile = "off"`（并由 `test_pg_disable_switch_and_idempotency_conflict` 实测验证）。
- **代码回退**：本轮全部改动严格隔离在本地分支 `work/m32r-t2` 上，未改动远端分支或历史提交；需要回退到修前基线时直接检出 `H0 = c1ab6bd7046fa8a6ffc52eddb00d075f320fa855` 即可。

---

## 6. 影响边界、未验证项与诚实残余风险

1. **零实模调用边界（未验证真实在线模型表现）**：本轮 T2 严格在 `M32R_OFFLINE_ONLY=1` 离线模式下完成（`live_model_calls = 0`）。所有耗时（如 `test_t2_service_acceptance.py` 34 例合成 PG 回放共 `177.0s`）仅反映离线合成 RP + 录制包回放开销，**绝不代表真实 Gemini API 时延、Token 用量或费用改善**；历史实模确认实验 `m32r-20261221` 的负向规则注入结论（`R-D - R-D0 = -14.58%`）、6/8 本地性能/Token 超标项、`R-E` 12 例有害改写与未开展真人盲评均原样保留。
2. **规则包与授权边界**：`mcs_lab.give_up 0.2.0`（`4c71bd13…`）仍仅处于 `LAB_REVIEWED / owner_production_approval = PENDING`，仅覆盖合成 MCS `3e7fe9f` 实验场景。独立领域审阅同时登记的非阻断运行时边界仍待未来版本决策：`GU2R-01`（`give_up_request`）未挂于请求/受理事实且 `m32r/` 未直调 `give_up_pack.validate_*`；`GU2R-07`（`give_up_holding`）在 T2 范围内无账户持仓提取路径；`allow_synthetic_contract=False` 尚未在 `verify.py` 阻断 `T17R`；`business_date > expiry_date` 仅在 `give_up_pack.validate_causal_and_clock_boundaries` 校验。
3. **独立评价透明披露的 2 项非关键润色备注（零安全/算术/越权缺陷）**：
   - `#18 t2_03_expectation_6_8_7_explicit_origin`：`D2` 核心来源恢复已生效（`fact:16` 提取第 6 行参数表来源、`disc:1` 消除 `预期来源未明` 且精确输出 `-1`），但 `disc:1` 自身 `evidence_refs`/摘要尚未直接透传第 6 行 span 与参数键名 `CASE_QTY_EXPECT`，且 `fact:16` 借用了断言时刻/腿名。
   - `#29 t2_05_incompatible_points_vs_usd`：单位不兼容停算（`incompatible_unit`）与具体补查均正确，但顶层 `outcome` 当前为 `COMPLETE`（附 `limitations=['incompatible_unit']`）而非 `EVIDENCE_GAP`/`PARTIAL`。
4. **历史保存响应原答复验边界（`T2-06`）**：上轮 276 份实模保存响应均未归档原始线缆 JSON 全文（仅存 `raw_sha256`/回执/解析结果），21 次 `INVALID/schema` 已通过 Token 分布（`6,311–10,871 < 16,384`）排除截断并诚实标为 `raw_text_unarchived_receipt_only`，由本轮 25 例合成线缆边界补齐可复现验证；后续若再获准开展实模实验，建议先归档脱敏后的原始线缆片段以便事后精确归因。
5. **环境时钟观察（与 `M2-CO-10` 相关）**：本轮在宿主机 Docker Desktop 高负载（309% CPU、电池供电）期间观察到一次因虚拟化时钟短时回拨触发的 `CLOCK_UNCERTAIN`（严格保护生效，未伪发布报告）；清理无关容器恢复负载后，`test_t2_service_acceptance.py` 37/37（`187s`）与 `m30_regression` 43/43 均一次稳定通过。保留 `M2-CO-10`、`H01/H02` 及全部既有 M2/M3 开放债项，等待第二线 Architecture Review 与 Owner 最终决定。
