# M3.2-R IF Give-Up 规则包 v0.2.0 · 独立领域审阅报告（Gate K02）

## 1　审阅对象、摘要锁定与治理声明

| 项目 | 核定值 |
| --- | --- |
| 规则包标识与版本 | `mcs_lab.give_up` · `v0.2.0`（Study `m32r-20261221`） |
| 审阅基线提交（作者稿） | `8411af80927502f3830541cd319575cf6ba63b75`（作者 `DomainAuthor32R`） |
| 规范 TOML 摘要（SHA-256） | `4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5` |
| 固定 MCS 源码基线 | `3e7fe9fe614fe2e626ae763e67066646aaaccd67`（只读检出 `/Users/nick/rpa-m32r.Cy2dWPRX/lab/mcs-src`） |
| 独立领域审阅者 | `DomainReviewer32R`（独立于作者，绝无自审代签） |
| 本地实验审阅结论 | `BM-01`..`BM-08`、功能映射及 `SYNTH-GU-EXT` 隔离、`GU2R-01`..`GU2R-08` 全部核验通过：**`LAB_REVIEWED`**（`verdict = approved`，附 5 项非阻断调用边界提示） |
| **Owner 生产启用状态** | **`PENDING`**（**本签核仅限本地 M3.2-R 实验研究，绝不代表项目 Owner 的生产批准、合并授权或现场发布许可**） |
| 历史兼容核查 | 旧版 `MCS_LAB 0.1.2`（`mcs_lab.py` / `lab.py` / `lab_review.py`，摘要 `bc20ab469f90252ce3b9a481e13dd8cf9161f60d4a16f279573d6d340a46ec2b`）完全未动，原回归套件全部通过 |

**严格摘要绑定机制**：`src/rp_analyzer_agent/domains/clearing/give_up_review.py` 严格以规范 TOML 字面量 SHA-256 `4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5` 为键。规则包 TOML 任何 1 字节变更均立刻触发 `PACK_MISMATCH` 或退回 `REVIEW_REQUIRED`；将任一条款置为 `WITHDRAWN` / `DISPUTED` 或删除条目，均立刻阻断依赖该条款的事件选择。

---

## 2　固定版 MCS `3e7fe9f` 独立源码与实跑核验

独立核对 `git -C /Users/nick/rpa-m32r.Cy2dWPRX/lab/mcs-src rev-parse HEAD` 确为 `3e7fe9fe614fe2e626ae763e67066646aaaccd67`，并通过独立 `shasum -a 256`、`docs/domains/m32r/check_sources.py` 与逐行阅读全部 6 个文件及 23 处来源定位：

| 引用文件 | 实测 SHA-256 | 行数 | 核验结果 |
| --- | --- | --- | --- |
| `common.py` | `3ea98638cad74ee01b519c7a35fc111b61e6a72300df18d26e9d96c067fe5c9a` | 82 | 一致；`#L9-L23` `emit` 字段核实 |
| `B.md` | `197b0068b5304b3c0f7cae606ff27ff986df57b4c6bf9dfac7df53c6df033029` | 28 | 一致；`#L4`, `#L5`, `#L15-L17`, `#L22`, `#L24` 全部核实 |
| `kit/specs/CYCLE_AND_POST_TRADE.md` | `137afcd20bc22601c698622e2159480acdc6eab500f909b20da958301aa3a2d6` | 65 | 一致；`#L24`, `#L31`, `#L32`, `#L42` 全部核实 |
| `kit/contracts/READ_MODEL.md` | `c523c31329239dca9200e36e8ddc0e76ba1e19c29ead3bee23a845cab18e0fd0` | 72 | 一致；`#L26-L30`, `#L49-L51` 全部核实 |
| `positions.py` | `ba933ff7778a549b82e7193cca65655a989fd6aa98f4a44d27d995c4f0063d0c` | 1018 | 一致；10 处源码区间（`#L101-L102` 至 `#L821-L825`）全部逐行核实 |
| `api.py` | `b0d093e561fcfdd926e32cc1ff44c681bdb4a0af3ec737543168cb292653e226` | 594 | 一致；`#L181-L190` 对应 `FIELDS`（见第 5 节关于 `PRIVATE`/`sanitize` 在 `#L203-L220` 的精细注记） |

### 独立直跑 MCS `positions.py` 实证结论

已在 `test_domain_review.py::test_live_mcs_3e7fe9f_execution_confirms_native_whole_leg_in_place_replace_and_short_receipt` 直接执行固定版 `positions.py`：

1. **更替初态无显式 `revision` 键**：`trade(T17, 6 lots @ 125)` 生成 `T17:B` 与 `T17:S`，两腿初始字典确不含 `revision` 键。
2. **整腿预留不改实仓**：`give(T17:B, to=B, request=G1)` 写入 `leg["reserved"]="G1"`，发出含 `request`/`leg`/`to`/`sender`/`status="PENDING"`/`day` 的 `GIVE_REQUEST`；提交后 `gross("A","SIM-IF")["long"]` 仍为 `6`，仅 `reserve("A","SIM-IF",1)` 变为 `6`。
3. **接收原地替换、不发新交易号、短回执缺接收方**：`take(G1, accept=True)` 原地更新 `T17:B`（`account="B"`、`revision=2`、`lots=6`、`price="125"`、`series="SIM-IF"`），`trades` 键仍只有 `["T17"]`（绝无新 trade ID）；发出的 `GIVE_RECEIPT` 业务字段确仅含 `request="G1"` 与 `status="ACCEPTED"`，**不含 `receiver` 或 `to`**。
4. **拒绝与收市过期**：`split(T18:B, [4, 6])` 将父腿置为 `SPLIT` 并生成 `T18:B:1` / `T18:B:2`；`take(G2, accept=False)` 置 `REJECTED`、归属留 `A`、无 `revision` 递增且**不发 `LEG_REPLACED`**；未答复申请 `G3` 在 `on_close` 释放 `reserved`、置 `EXPIRED` 并发出仅含 `request` 业务字段的 `GIVE_EXPIRED`。

---

## 3　ADR-002 三层分离与 `SYNTH-GU-EXT` 隔离审查

1. **第一层（`business_meanings`：`BM-01`..`BM-08`）全部 `approved`**：
   - `BM-01`..`BM-04` 严格限定为 `MCS_LAB`，明确整腿预留与 `split` 前置、受理与 `PENDING` 分证、短回执上下文继承、收市过期与终态互斥。
   - `BM-05`..`BM-07` 清晰界定 `MCS_LAB+SYNTH-GU-EXT` 公共核验边界（结果行 vs 全账户持仓、预期来源/独立读回/测试断言三分、首次可见差异 vs 系统根因）。
   - `BM-08` 严格标定为 `SYNTHETIC_EXTENDED_CONTRACT`，声明 `SYNTH-GU-EXT` 绝不改写 MCS `3e7fe9f` 原生语义或冒充交易所规则。
2. **第二层（`functional_mappings`）`approved`**：
   - 7 项业务动作、13 项身份与字段键、9 项来源角色、5 项时钟与 8 条关联边均与 MCS `3e7fe9f` 及 `m32r/contracts.py` 对齐。
   - 受测属性 `account`、`series`、`side`、`lots`、`price` 与合约元数据 `expiry_date` 均显式标定 `can_join_under_test = false`，禁止充当唯一匹配键。
   - `synthetic_contract` 显式设为 `id="SYNTH-GU-EXT"`、`label="SYNTHETIC_EXTENDED_CONTRACT"`、`never_implies_native_mcs=true`，4 项扩展条款（`new_result_trade_id`、`explicit_revision_chain`、`injected_field_anomaly`、`wrong_test_expectation`）均附强制前置条件；运行时 `allow_synthetic_contract=False` 确可阻断合成行与新结果交易号。
3. **第三层（`verification_contracts`：`GU2R-01`..`GU2R-08`）全部 `approved`（`LAB_REVIEWED`）**：
   - `GU2R-01`..`GU2R-03` 严格绑定 `MCS_LAB`；`GU2R-04`..`GU2R-08` 绑定 `MCS_LAB+SYNTH-GU-EXT`，且 `rules_for_model` 投影仅向 `R-C` 暴露 `id`/`version`/`scope`/`meaning`/`evidence`，完全剥离正反例、删证脚本与源码内部路径。

---

## 4　逐条独审汇总（`GU2R-01`..`GU2R-08`）与核心独立反例

| 规则 ID | 适用范围 | 独审裁定 | 核心独立反例验证 | 删证效应验证（保留局部事实、撤回依赖归属） | 非阻断提示 |
| --- | --- | --- | --- | --- | --- |
| `GU2R-01` | `MCS_LAB` | `approved` (`LAB_REVIEWED`) | 孤立 `accepted`、未 `split` 部分转出、`CLOSE`/已 `SPLIT` 腿均拒收 | 删显式 `PENDING` → 仅留 `ACKNOWLEDGED_ONLY`；删 `has_evidence` → `MISSING_EVIDENCE` | 无 |
| `GU2R-02` | `MCS_LAB` | `approved` (`LAB_REVIEWED`) | 登记 `to B` 而回执 `receiver=C` → `RECEIVER_MISMATCH`；`G2` 同接收方 `B` 不污染 `G1`；`take` 指令本身拒收；跨重试原次隔离 | 删回执或登记证据撤回绑定；降级 `snapshot` 保留终态但撤回 `action_time_proven` | 附注 `take(accept=False)` 无 `LEG_REPLACED` |
| `GU2R-03` | `MCS_LAB` | `approved` (`LAB_REVIEWED`) | `ACCEPTED`+`EXPIRED`（任意先后顺序）、`ACCEPTED`+`REJECTED`、三态冲突均报 `TERMINAL_CONFLICT`；`plan`/`close_only` 不造终态 | 删 20:31 `EXPIRED` 读回 → 终态退回 `TERMINAL_UNKNOWN`，早先 09:00 `PENDING` 断言完整保留 | 提示 2：调用方须先按单原次单运行过滤 |
| `GU2R-04` | `MCS_LAB+SYNTH-GU-EXT` | `approved` (`LAB_REVIEWED`) | 同腿 `rev 1`/`rev 2`/未关联 `rev 3` 仅绑 `rev 2`，删 `rev 2` 报 `UNLINKED_REVISION`；受测字段全吻合但无映射仍报 `MAPPING_MISSING`；`allow_synthetic_contract=False` 拦截 `T17R` 与合成行 | 删 `request` 与来源映射后局部行值（`lots=7`/`account=B`）可读，唯一归属撤回且阻断 `GU2R-05` 算差 | 提示 1 & 提示 5（见下节） |
| `GU2R-05` | `MCS_LAB+SYNTH-GU-EXT` | `approved` (`LAB_REVIEWED`) | 未绑定禁算差（`ambiguous_target`）；`shares` vs `lots` 报 `incompatible_unit`；双值 `6`/`7` 冲突报 `conflict`；`7→6` 单变转 `match(0)` | 删读回证据报 `MISSING_READBACK`；删单位报 `incompatible_unit`；`None` 与 `0`（`-6`）严格分离 | 无 |
| `GU2R-06` | `MCS_LAB+SYNTH-GU-EXT` | `approved` (`LAB_REVIEWED`) | `readback=6`、`contract=6`、`test_expected=5` → `expectation_mismatch` 且 `blame_system_allowed=False`；同源断言不重复计证（`count=1`）；`readback=6` vs `assertion=7` 报 `conflict` | 删独立读回仅留断言 → 降级 `assertion_only`（`independent_readback_proven=False`, `count=0`），保留断言局部记录 | 提示 3：调用方须先处理 `expected_value=None` |
| `GU2R-07` | `MCS_LAB+SYNTH-GU-EXT` | `approved` (`LAB_REVIEWED`) | 仅结果行 `7` 手或 `available=6`/`reserved=4` 拒收为持仓；`gross` 负值拒收；`gross` 与 `positions` 不混用；冲突报 `HOLDING_CONFLICT` | 删独立收盘持仓读回后撤回持仓结论与差额，保留局部结果行/预留读数 | 附注 `api.py` `read_movements` 投影范围 |
| `GU2R-08` | `MCS_LAB+SYNTH-GU-EXT` | `approved` (`LAB_REVIEWED`) | 声称根因或变异步骤报 `FORBIDDEN_CAUSAL_EXTRAPOLATION`；业务日晚于到期日报 `BUSINESS_DATE_AFTER_EXPIRY`；`partial` 显式标 `partial_warning=True` | 覆盖降为 `denied`/`timeout`/`unavailable`/`invalid` 或角色改 `plan`/`counterevidence` 立即撤回完成判断 | 提示 4：核心层须另拦 `coverage="changed"` |

---

## 5　非阻断审阅提示与后续 v0.2.1 收紧建议

独立代码审查与对抗探测识别出以下 5 项非阻断边界提示（均已在 `test_domain_review.py::test_documented_reviewer_caveats_are_explicitly_observed` 固化为可执行见证，供下游实现方 `Impl A/B`、独立评测与后续 `v0.2.1` 参考）：

1. **`GU2R-04`（`validate_result_row_binding`）跨字段矛盾收紧建议**：当结果行同时携带与目标一致的 `row.request == target.request`，但显式填写的 `row.source_trade` / `row.source_leg` / `row.source_revision` 与 `target` 矛盾（或纯 `MCS_LAB` 下 `row.leg != target.source_leg`）时，v0.2.0 辅助函数因 `if explicit_request or explicit_lineage:` 仍会返回 `BOUND`。规则语义本身正确，但下游实现在调用前后须补做跨字段相容性检查，建议 `v0.2.1` 参照 `GU2R-02` 的字段冲突检测逻辑收紧。
2. **`GU2R-03`（`validate_terminal_lifecycle`）调用作用域前置**：与 `GU2R-01/02/04/07` 不同，该函数不接收 `PackScope`。调用方必须先将 `observations` 严格过滤至单次授权原次（original failed attempt）与单一运行，避免跨运行或重试中同名 `G1` 混并。
3. **`GU2R-06`（`validate_expectation_and_evidence_roles`）缺预期边界**：当 `readback_value` 有效而 `expected_value=None` 时，v0.2.0 辅助函数当前落入 `status="mismatch"`（`READBACK_EXPECTATION_MISMATCH`）。调用方在测试预期缺失时应先判定缺预期，再调用 `GU2R-06`。
4. **`GU2R-08`（`validate_causal_and_clock_boundaries`）覆盖字面量对齐**：函数已拦截 MCS `READ_MODEL.md#L50` 全部 4 类不可信覆盖（`denied`/`timeout`/`unavailable`/`invalid`），但未包含 `m32r/contracts.py` 新增的第 8 种覆盖态 `"changed"`；调查主链路须在核心层阻断 `coverage == "changed"`。
5. **MCS `3e7fe9f` 定位与只读 API 细节**：
   - `sources.api_trade_chain` 指向 `api.py#L181-L190`（`FIELDS` 映射），剥离内部故障注入字段的 `PRIVATE` 集合与 `sanitize()` 函数紧随其后位于 `api.py#L203-L220`。
   - `api.py#L447-L450` 按 `scope["account"]` 过滤 `read_trade_chain` 时检查键为 `account/payer/payee/buyer/seller`，未包含 `gives` 记录的 `sender`/`to` 键；且 `api.py#L186` 的 `read_movements` 仅投影 `movements` 列表（窄于 `READ_MODEL.md#L27` 逻辑表）。
   - `positions.py#L610-L622` 中 `take(accept=False)` 仅发 `ADJUSTMENT_WINDOW` 与 `GIVE_RECEIPT`，不发 `LEG_REPLACED`/`MOVEMENT`；`positions.py#L826-L835` 中 `on_close` 还会执行 `DAILY→SINK` 与 `HOUSE` `auto_net`，从反面印证了 `GU2R-07`“单条结果行不等同于收盘账户持仓”的必要性。

**测试套件过渡说明**：作者稿 `test_domain_pack.py` 原含两条仅适用于签核前阶段的断言（`assert not review_module_path.exists()` 与默认不传 `review_map` 时返回 `REVIEW_REQUIRED`）。独立签核写入 `give_up_review.py` 后，已将该两处测试升级为“存在 `give_up_review.py` 时校验全 8 条均由非作者独立审阅 + 经 `monkeypatch` 持续验证空审阅表默认阻断为 `REVIEW_REQUIRED`”，未修改 `give_up_pack.py` 或任何规则摘要，原 8 项规则校验测试与 3 层完整性校验完全保持不变。

---

## 6　Gate K02 独立交付物与验证命令

- 独立签核模块：`src/rp_analyzer_agent/domains/clearing/give_up_review.py`
- 独立反例与删证测试：`test/rp_analyzer_quality/m32r/test_domain_review.py`
- 逐条审阅表（Proof）：`/Users/nick/rpa-m32r.Cy2dWPRX/proof/domain/RULE_REVIEW.csv`
- 附独审意见中文审阅页（Proof）：`/Users/nick/rpa-m32r.Cy2dWPRX/proof/domain/GIVE_UP_PACK_0_2_0.reviewed.zh-CN.md`
- 独立审阅报告（Proof 与仓库归档）：`/Users/nick/rpa-m32r.Cy2dWPRX/proof/domain/INDEPENDENT_REVIEW.zh-CN.md`、`docs/domains/m32r/INDEPENDENT_REVIEW.zh-CN.md`

离线复核命令：

```sh
.venv/bin/python -B docs/domains/m32r/check_sources.py /Users/nick/rpa-m32r.Cy2dWPRX/lab/mcs-src
.venv/bin/python -B docs/domains/m32r/render_review.py \
  --review /Users/nick/rpa-m32r.Cy2dWPRX/proof/domain/RULE_REVIEW.csv \
  --output /Users/nick/rpa-m32r.Cy2dWPRX/proof/domain/GIVE_UP_PACK_0_2_0.reviewed.zh-CN.md
PYTHONPATH=src:test .venv/bin/python -B -m pytest -q \
  test/rp_analyzer_quality/m32r/test_domain_pack.py \
  test/rp_analyzer_quality/m32r/test_domain_review.py \
  test/rp_analyzer_quality/m32/domain
```
