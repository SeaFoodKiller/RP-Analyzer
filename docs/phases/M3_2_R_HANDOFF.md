# RP Analyzer M3.2-R 联合交接（Give-Up 业务日志调查）· 2026-12-22

> **总状态：本机 P0–P5 全部完成，实验有效（`VALID`），但工程底线未通过（Gate `E06 = FAIL`、`D04 = FAIL`、`6/8` 本地性能/Token 目标超标）。** 所有新路径维持默认关闭（`log_profile="off"`），规则包 `mcs_lab.give_up 0.2.0` 保持 `LAB_REVIEWED / owner_production_approval=PENDING`。文档子提交 `H` 经用户明确授权推送至 `origin` 工作分支 `m3/3.2-r-business-investigation` 供第二线 Architecture Review，**未创建 PR、未合并至 `dev`/`main`、未部署、未启动 M3.3**，等待第二线评审与 Owner 决定。

- **独立评价报告**：[M3_2_R_INDEPENDENT.md](../evaluation/M3_2_R_INDEPENDENT.md)
- **运行、复开与回退指南**：[M3_2_R_RUNBOOK.md](M3_2_R_RUNBOOK.md)
- **领域规则包与中文独审**：[docs/domains/m32r/INDEPENDENT_REVIEW.zh-CN.md](../domains/m32r/INDEPENDENT_REVIEW.zh-CN.md) · [docs/domains/m32r/give_up_pack_0_2_0.md](../domains/m32r/give_up_pack_0_2_0.md)
- **本机受限证据包（不入 Git）**：`RUN/proof/README.zh-CN.md` · `RUN/proof/cases.zh-CN.html` · `RUN/proof/phoenix/index.html` · `RUN/proof/GATES.csv` · `RUN/proof/HANDOFF_RECEIPT.json`

---

## 1. 先行结论：阻断项、限制与分项裁定

### 1.1 阻断项与必须公开披露的限制
1. **Gate `E06 = FAIL`（关键工程阻断）**：拟推荐主路径 `R-D` 在 96 份确认集最终授权 GET 报告中产生 **16 项关键错误（涉及 9/96 份报告）**：
   - `WRONG_BINDING`（10 项）：(a) 被拒邻居请求被误报为第二条目标 `account` 差异（4 项，首次丢失阶段 `domain_check`）；(b) 共享同一接收账户的两笔不同申请被按账户名混并产生虚假冲突并掩盖真实价格差异（6 项，首次丢失阶段 `deterministic_parser_and_verifier`，同时波及 `R-S` 至 `R-E`）。
   - `ASSERTION_AS_READBACK`（6 项）：在删去独立读回的纯断言控制上，模型将 `08:00` 换日开盘行误提为 `result_readback` 并被校验器放行，导致 `R-D`（3/3）与 `R-D0`（2/3）退化为 `unbound_result`（而 `R-S` 正确守住纯断言边界）。
   - 正向验证：全部 500 份新组确认服务试验中 `pre_projection → final` **静默投影丢失为 `0`**，`published == readback` 且双次授权 GET 与多页收据 100% 一致。
2. **Gate `D04 = FAIL`（历史回归遗留）**：收市查询 `close_返回`/`close_结果` 已正确分离为 `observed` 并引用 `GU2R-03`，`give_up_pack 0.2.0` 单元规则（`GU2R-03/06/07`）通过；但在干净 `T` 的端到端链路仍存在两处缺陷：(a) `simple.py` 在 `close_返回`/`close_结果` 的 15:30 断言行丢弃了 `actual=PENDING`；(b) `dev-01-remove-readback` 的 `assertion_only` 声明漏引 `GU2R-06`（且 `gap:missing_readback` 未附带规则引用）。
3. **本地时延与单份 Token 实测（6/8 未达 `FREEZE.md` 目标）**：`R-C` 提取 P95 `75.2s`（目标 `<= 65s`）、PG 18.6 服务回放 P95 `4.73s`（目标 `<= 2.5s`）、复合 `R-D` E2E P95 `79.3s`（目标 `<= 68s`）、提取峰值 `19,420` tokens（含 1 次 `16,384` 上限截断）、`R-E` P95 `19,045` / 峰值 `21,237` tokens、`R-D+R-E` 合计 P95 `37,470` / 峰值 `40,612` tokens；仅 `R-E` 时延（P95 `5.98s <= 15s`）与 `R-E` 输出 Token（P95 `462 <= 1,500`）达标。
4. **费用、思维 Token 与真人偏好未知**：确认集 276 次物理调用共消耗 `2,782,785` tokens，API 未返回 `cost_usd` / `thinking_tokens` / `cached_tokens`（全部如实记 `UNKNOWN`）；未进行独立真人盲评，不声称真人偏好或排障省时。
5. **双轨裁判透明披露**：冻结静态裁判 `grade.py`（Track 1 原样执行，未改 1 字节）因 `T` 输出 15–105 条带有效引文的原子 `fact:*`/`link:*` 观察而录得 `0/544`（20,972 次 `UNSUPPORTED`）；独立评价在同一 544 键冻结分母与 32 份业务契约下执行契约忠实裁决（Track 2）并双轨完整披露。

### 1.2 六项独立分项裁定

| 维度 | 结论 | 核心依据 |
| --- | --- | --- |
| **工程验收** | **不通过（需 `T2` 修复）** | `V01` 53/53、`V02`（含干净 `T` wheel M3.0 PG 43/43）全过，`F03/F04/D05` 通过，`O01/O02` Phoenix 512 运行全过；但 `E06=FAIL`、`D04=FAIL`、6/8 性能目标超标。 |
| **实验有效性** | **有效（`VALID`）** | `E02` 冻结封存、`E03` 27/27 全过、`E04` 544 键与 276 次物理调用 100% 对账（43 次真实回退与 12 次依赖 `NO_REPORT` 如实保留在分母中、零隐藏重试、响应复用 192/192 与事实锁 84/84 逐字节一致）。 |
| **`R-D` 相对 `R-S`** | **阻止正面推荐** | Track 2 主表 `R-D - R-S = +31.25%`（8 胜 0 负，`95% CI [+14.58%, +47.92%]`），确有可追溯增益；但存在 `E06` 关键错误阻断，且在 `reword` 变体全组跌至 `0%`、在 `remove` 变体反输 `R-S`（`-25.0%`）；同时 **无规则 `R-D0`（45.83%）显著优于带规则 `R-D`（31.25%），`R-D - R-D0 = -14.58%`（`95% CI [-27.08%, -2.08%]`）**。 |
| **`R-E` 相对 `R-D` 模板** | **优先保留确定性模板** | `R-E` 84/84 保持 `facts_sha256` 不变且在 CCD 回归 `E16` 全部 6 次有效点名阻塞上游（`helpful=9`, `indeterminate=4`）；但 88.1% 空假设且产生 **12 例 `harmful`**（含 6 例对真实失败输出“无需进一步检查”）。 |
| **下一步 `T2` 优先级** | **先修确定性边界，再做精简无规则提取** | P0：修 `simple.py` 映射行与按 `request_id/leg_id` 分键、修 `domain_tools.py` 邻居/终态门控、修 `verify.py` 禁换日行充读回与币种归一化、修 `D04`；P1：取消提取侧整包规则注入，专攻 `reword` 异构叙述，压缩 `R-E` 上下文并硬拦截“无需进一步检查”。 |
| **生产权限与默认状态** | **保持关闭，待 Owner 决定** | `log_profile="off"`，`mcs_lab.give_up 0.2.0` 为 `LAB_REVIEWED / PENDING`；历史 `H01/H02`、`M2-CO-10` 继续开放。 |

---

## 2. 真实可读案例概览（摘自公开开发 7 组端到端实跑）

1. **可读的 Give-Up 调查（`dev-01-qty-mismatch`）**：`R-D` 经真实 PG 18.6 服务输出 `目标 T17:B rev 2 数量差异：独立查询读回 7 lots，测试预期 6 lots（来源：选中腿 T17:B rev 1 预期来源 = 6 lots），相差 +1 lots，断言实测 7 lots，首次可见于 10:10 独立结果查询，无法确认变化发生在哪一步。` 同批 `dev-02-wrong-expectation` 正确识别测试预期写错（`expectation_mismatch`），不归罪系统。
2. **证据不足的合理停止（`dev-01-remove-mapping` / `dev-01-remove-readback`）**：删映射后 `R-D` 降级为 `EVIDENCE_GAP (unbound_result)` 保留 5 条局部读数且停止算差（对比历史 `R-A` 仍盲目输出 `derived`）；删独立读回后降级为 `EVIDENCE_GAP (missing_readback)`，拒绝将断言冒充独立读回。
3. **真实失败反例（`dev-04-reword-prose`）**：中文异构叙述 + 拆分表头下，`R-S` 漏报差异且无缺口提示；本轮单次实跑中 `R-D0` 降级 `unbound_result`、`R-D` 未稳定产出差值（对比 P3 预试曾命中），忠实呈现异构改写场景的提取方差（与确认集 `reword` 全组 `0.00%` 一致）。

---

## 3. 版本、角色分离与 Diff 边界

| 角色 / 资产 | 分支 / 固定提交 SHA | 职责与隔离边界 |
| --- | --- | --- |
| 继承开发基线 `B` | `origin/m3/3.2-r-business-investigation` · `34fc33c119a0cc40292e9111319da89a46809626` | 远端只读核验未移动 |
| 历史对照 `R-A` | `08c0b4ca9b114534e76102fa3934ca3195c68112` | 独立只读检出，保留旧缺陷与原 `m32/evaluation/grade.py` |
| 固定清算模拟器 `MCS` | `3e7fe9fe614fe2e626ae763e67066646aaaccd67` | 独立只读检出，采集后停机且验证端口 `18932` 关闭 |
| Domain Author | `work/m32r-domain-author` · `8411af80927502f3830541cd319575cf6ba63b75` | `mcs_lab.give_up 0.2.0` 三层规则包与 `check_sources.py` |
| Domain Reviewer | `work/m32r-domain-reviewer` · `b1b33da7c0d763d394d6b612a633d3d9d63bc790` | 逐条中文独立审阅与删证/冲突控制（Gate `K02 = PASS`） |
| Implementation A | `work/m32r-impl-a` · `6395a6a` | `m32r/{context,prompts,provider}.py`（唯一计量 `GeminiDispatcher`，B/C 等价提示） |
| Implementation B | `work/m32r-impl-b` · `be0193b` | `m32r/{simple,verify,domain_tools,workflow,render}.py` 与默认关闭服务接入 |
| Independent Producer | `work/m32r-producer` · `49018d98e01ec3703eb17dcd6baac28e8d301de7` | 12 公开开发例 + 16 未见主事件 × 2 版 = 32 确认输入，冷启动 100% 逐字节一致（`I01 = PASS`） |
| Integration & Phoenix | `work/m32r-integ` · `0a91ce4` | 专用 RP 项目 `m32rclear_e6caec94`（普通 `MEMBER`）、PG 18.6 测试台、Phoenix 16331 |
| Independent Evaluator | `work/m32r-eval` · `682354a05e7568bcfbf472b17fb266be4794bfed` | 独立裁判（AST 零业务导入）、准入、预登记冻结 `E02`、544 键揭盲评分与 `F03/F04/D04/D05` |
| 冻结候选 `T` | `work/m32r-head` · `5f4c16d8dcb4fd6cc85cab0b0b351074a840f20d` | 全部代码、测试、规则包与裁判冻结点；Wheel SHA-256 `3dfaab52eaa01d759897dab086414c66b577b2c7f3308c18ccea045cf22dda62` |
| 文档交接 `H` | `work/m32r-head` · 见 `RUN/proof/HANDOFF_RECEIPT.json` | 相对 `T` 仅含 7 份文档文件，零代码/测试/规则/裁判变更 |

- **宿主机隔离说明**：各角色使用独立分支、独立目录（`RUN/private/{producer,eval,confirm,phoenix}` `0700`）与独立 PostgreSQL 18.6 Unix-socket 实例（`pg32r`）；仅有 Head Agent 持有 `.env` 并调用 `GeminiDispatcher`，实现方确认前零接触确认集与隐藏答案。

---

## 4. 关键实现路径与评审导览

完整“业务问题 → `path::symbol` → 技术机制 → 反例 → 测试”导览见 [M3_2_R_INDEPENDENT.md §8.2](../evaluation/M3_2_R_INDEPENDENT.md#82-公开开发样例评审导览agentsmd-要求仅使用公开开发包)，以下索引核心边界变化：

| 边界 | 关键模块与符号 | 设计与验证要点 |
| --- | --- | --- |
| 默认关闭与显式启用 | `src/rp_analyzer_agent/service/config.py` · `service/log_context.py::interpret_authorized` | 仅当项目配置显式设置 `environment="m32r"` 且 `lab_mode` 启用时路由至 `m32r.workflow.attach_m32r`；默认 `log_profile="off"` 与 M3.0 43 项回归零改动。 |
| 授权原次上下文与多页防删 | `src/rp_analyzer_agent/m32r/context.py::build_context_from_ledger` | 覆盖 19/20/21/40/41 全页；支持 RP `ASC`/`DESC` 单调序并拦截乱序、篡改快照、删页与限制文本。 |
| 独立提议与校验分层 | `src/rp_analyzer_agent/m32r/provider.py::GeminiDispatcher` · `m32r/verify.py::verify_bundle` | 唯一计量调度（SQLite WAL、零隐式重试、429 冷却停发）；校验器独立检查引文、角色、对象、修订、收方与时序；`R-B`/`R-C` 止步于核验，`R-D0`/`R-D` 只读复用同原答并进入 `domain_tools.py`。 |
| 冻结事实解释锁 | `src/rp_analyzer_agent/m32r/workflow.py::build_frozen_facts_payload` · `m32r/verify.py::verify_explanation` | `R-E` 严格以 `R-D` 冻结 `facts_digest` 为输入，确认集 84/84 `facts_sha256` 零漂移，拦阻无效 ID 与无据确定归因。 |
| 可观测与脱敏边界 | `test/rp_analyzer_quality/m32r/telemetry/{project,publish,walkthrough}.py` | 512 条确认服务运行（含 12 条 `NO_REPORT` 停止记录）+ 9,191 spans + 3,072 CODE 评分已发布本机 Phoenix `16331`；分页回读 `writes=0, continuations=97`；幂等重推 `writes=0`；`off/normal/unreachable/timeout` 四态故障矩阵 `business_sha256` 逐字节一致。 |

---

## 5. 回归与验收门控总览

- **离线与数据库回归（干净 `T = 5f4c16d8`）**：
  - `M31_SCOPE_REVIEW.py`：**19/19 PASS**
  - 历史 `m30/m31` `unittest`：**117/117 PASS**
  - 历史 `m32` `pytest`：**93 passed, 17 subtests passed**
  - 新增 `m32r` 离线 `pytest`：**210 passed, 55 subtests passed**
  - `docs/domains/m32r/check_sources.py`：**6 files / 23 sources / 8 rules OK**
  - `V01`（`test_impl_b.py` + `test_harness_m32r.py` + `test_p2_controls_service.py`）：**53/53 PASS**（含收方空格/`=`/`:`/JSON、多日并存、合并 IF/FO、同秒异轮、19/20/21/40/41 分页与删页、跨进程崩溃接管、发布前后撤权、禁用开关与 `409`）
  - `V02` 干净 `T` 非可编辑 wheel M3.0 默认服务 PostgreSQL 18.6 + 8 操作 OpenAPI 套件：**43/43 首轮全通过**
- **历史缺陷独立复验**：`F03 = PASS`、`F04 = PASS`、`D05 = PASS`、**`D04 = FAIL`**（2 处端到端遗留已定位并登记至 [TECHNICAL_DEBT.md](TECHNICAL_DEBT.md#m32-r-local-evidence--22-december-2026)）。
- **全表 36 项门槛（`RUN/proof/GATES.csv`）**：**34 `PASS` / 2 `FAIL`（`E06`, `D04`） / 0 `BLOCKED` / 0 `NOT_RUN`**，`check_kit.py` 退出 `1`（零结构违规）。

---

## 6. 关闭方式与回退

1. **立即停用 M3.2-R 实验路径**：将项目配置中的 `lab_mode` 置空/删除或移除 `environment: "m32r"`（默认 `log_profile="off"`），服务即刻回退至已验证的 M3.0 确定性主链路，无需迁移数据库且保留历史报告只读访问（已由 `test_pg_disable_switch_and_idempotency_conflict` 实证）。
2. **代码回退**：本轮全部变更隔离在本地分支 `work/m32r-head`，基线 `34fc33c119a0cc40292e9111319da89a46809626` 及远端 `origin/m3/3.2-r-business-investigation` 均未改动，直接检出 `34fc33c` 即可完全回退。
