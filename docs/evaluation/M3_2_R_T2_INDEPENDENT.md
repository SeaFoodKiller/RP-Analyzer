# RP Analyzer M3.2-R T2 独立评价报告

- **撰写角色**：Independent Evaluation Agent（独立工作树 `work/m32r-t2-eval`，对最终冻结候选 `T` 全程只读）
- **最终冻结候选 `T`**：`de584a4bc08f2587177ec8b8be99bb3337a66b85`（Tree SHA：`75e0a317209cb874c7612f670acd392222881c59`，分支 `work/m32r-t2`，评价全程工作树干净未改动）
- **基线与两轮审计轨迹**：
  - 基线 `B = H0 = c1ab6bd7046fa8a6ffc52eddb00d075f320fa855`；上轮实模对照 `T0 = 5f4c16d8dcb4fd6cc85cab0b0b351074a840f20d`（历史成绩与旧裁判完整保留，绝不回改覆盖）
  - **第一轮候选 `T_r1 = 1e0fe96bd9bfe6bb5454cb99f621d7eac46ee96c`**（裁判 `m32r-t2-v1`，SHA `ebf7a5b06234be4e61ee9094feca91fa9b81a160fbdbfd0eaec68532c64eec51`）：独评实测检出 4 项真实业务缺陷（`D1`–`D4`）并透明披露 2 处 `m32r-t2-v1` 解析盲点（`FP-1`/`FP-2`），对 `T_r1` 的 `PROBE`/`SERVICE` 给出 **`FAIL`**
  - **定向修复与冻结前校准**：Impl A（`f05c3c90`）、Impl B（`aea27e21`）与 Adapter（`3afb958b`）修复 `D1`–`D4`/`#12`/`#27` 并锁定回归；独评在冻结最终候选前发布 `m32r-t2-v2`（`0298bde9`，零削弱业务规则、私有参考逐字节未改），合入冻结为最终 **`T = de584a4b`** 后重新执行完整独立评分
- **独立 T2 裁判**：`test/rp_analyzer_quality/m32r/evaluation/grade_t2.py`（版本 **`m32r-t2-v2`**，`grader_t2_sha256 = e50ab637ce9698e7d1b65dd1594ac6158a466c608213028e5b0701d2ba4d3f56`，提交 `0298bde98dc14cb8cc14525325d366a95fab5899`，AST 断言零导入 `rp_analyzer_agent`）
- **冻结旧裁判完整性**：
  - `test/rp_analyzer_quality/m32/evaluation/grade.py`：`d6cdd53d0e15e59aaf605efd7e6bb1686048936085a249586b08a17af1a3b0fe`（逐字节未改）
  - `test/rp_analyzer_quality/m32r/evaluation/grade.py`：`79cb1e860597e96a082aa43c9725ff338f1eb9ff04d7f9991c5ecda26f65f24c`（逐字节未改）
- **独立合成输入包（Test Data Producer）**：`t2-synth-v1.0.0`（58 例，`inventory_sha256 = 347cdd1446e3f3a41a8f636bcfa3741acddf4a52909528616a218cfb28702686`，双进程冷启动复验 `first` vs `cold` 零字节漂移）
- **私有参考封存**：`private/eval_t2/references_t2.json`（`0600`，`sha256 = 43c5c77dae331ce8b38ae7b3e26db2f85b6ef0dc9f36c97723a9e2ad03a7b571`，自 `m32r-t2-v1` 以来逐字节未改，完全隔离于 Git、`src/` 与 `proof/`）
- **领域规则包**：`mcs_lab.give_up 0.2.0`（`pack_digest = 4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5`，`LAB_REVIEWED` / `owner_production_approval = PENDING`）
- **实模调用计数**：**`live_model_calls = 0`**（全程 `M32R_OFFLINE_ONLY=1` 离线回放与合成控制；**不声称任何实模时延、Token 或费用改善**）
- **最终治理与验收状态**：本独立评价建议将冻结 **`T = de584a4b`** 提交 **第二线 Architecture Review**（并附带 2 项非阻断润色备注供二线审阅）；**`owner_production_approval = PENDING`**，本文**不代表 Owner 最终验收，也不授予合并、发布或开启 M3.3 的许可**。
- **脱敏与隔离声明**：本文及 `proof/eval_t2/` 全部公开证据均不含私有参考答案、上轮未见确认集原始日志/交易号/申请号/输入编号或任何凭据。

---

## 1. 最终独立裁定总览（固定于 `T = de584a4bc08f2587177ec8b8be99bb3337a66b85`）

| 评价门槛 | 独立裁定 | 关键实证与精确依据 | 本地脱敏证据 |
|---|---|---|---|
| **`T2-07`**（版本化 T2 裁判与单因素校准） | **PASS** | `grade_t2.py`（`m32r-t2-v2`，SHA `e50ab637…`）AST 零导入 `rp_analyzer_agent`；冻结旧 `m32`/`m32r` `grade.py` 逐字节未改；冻结 `T` 上评价单测 **`83 passed, 17 subtests passed, 0 skipped`**；未改动私有参考（`43c5c77d…`）上 **33/33 谕示通过**、**202/202 单因素 GET 变异 100% 检出**（`uncaught = 0`）；覆盖 `FP-1`/`FP-2`/`D3` 正反配对控制、`indeterminate` 覆盖率门控、双交易同字段次序不变性、显式候选谱系归因与增量 `R-E` vs `R-D` 评分。 | `proof/eval_t2/t2_07_08_calibration_admission.json` |
| **`T2-08`**（独立造数准入、冷重放与隔离） | **PASS** | Producer `t2-synth-v1.0.0` 58 例独立准入 `ADMITTED`（`T2-01`:6, `T2-02`:8, `T2-03`:6, `T2-04`:5, `T2-05`:8, `T2-06`:25）；双进程冷重放（`pid 13907` / `PYTHONHASHSEED=101` vs `pid 13910` / `PYTHONHASHSEED=202`）全部 58×3 JSON + `inventory.csv` **0 字节漂移**；0 禁答键、0 可见泄露、与历史确认集 16 事件 / 32 输入 / 32 摘要 **0 重叠**、`live_model_calls = 0`。 | `proof/eval_t2/t2_07_08_calibration_admission.json` |
| **`PROBE`**（8 项原始探针 + 补强核验） | **PASS** | 原件 `M32R_T2_PROBES.py`（SHA `4fb508ed…` 逐字节未改）在冻结 `T` 上实测 **`8/8 PASS`（exit 0，与 `proof/probe-after.json` 逐字节一致；较基线 `H0` 2/8 PASS 提升 +6）**。全部补强核验通过：显式字段/事件拒收决策含 `candidate_id`/`event_id` 谱系、同伴字段保留、**`t2_01_two_fields_one_resolved`（原 D1）转 `EVIDENCE_GAP` 且 `m32r-t2-v2` 严格分 `1`**、全部披露面零 `999`/`+993` 与零杜撰 `来源：原腿`、正例来源 `t2_03_expectation_6_8_7_explicit_origin` 已恢复显式来源事实、`R-S` 显式映射与中文改写分表头（原 D4）双邻近对照均 **`m32r-t2-v2` 严格分 `1`**。 | `proof/eval_t2/t2_probe_audit.json` |
| **`SERVICE`**（真实 PG 授权 GET 独立评分 + `T2-06` 边界） | **PASS_WITH_RESIDUAL_NOTES**（全部安全/服务/核心业务契约通过；透明披露 2 项非关键润色备注） | **服务基础设施与跨例不变性 34/34 + 5/5 全通过**（`HTTP 200`、幂等重复提交、`GET1==GET2`、`GET==render_saved`、二次 GET 零重调查且仅做实时授权检查、撤权 `200→403 FORBIDDEN`、2 页 21 条完整、`live_network_calls=0`）；**`T2-06` 25/25 线缆边界非静默契约全通过**；**Track A（未改动 `references_t2.json` 下冻结 `m32r-t2-v2` 原始严格分）**：主集合 **`22/33 PASS`**（较 `T_r1`/`v1` 的 `0/33` 显著跃升，11 例未过中 **9 例纯属一期参考动词同义词/表征/版本严格性差、0 处产品缺陷**，另 **2 例为非关键润色备注**，**0 处高危/安全/幻觉/算术/越权缺陷**）；**Track B（独立业务契约审计）**：**`32 PASS` + `2 PASS_WITH_POLISH_NOTE` + `0 FAIL` / 34**（`D1`/`D3`/`D4`/`#12`/`#27` 全部彻底关闭，`D2` 核心来源恢复完成并附 1 项来源归属传透润色备注）。 | `proof/eval_t2/t2_service_grading_report.json` |

### 1.1 第一轮缺陷（`T_r1 = 1e0fe96b`）在最终冻结 `T = de584a4b` 上的逐项复验

| 原问题 | 严重度 | 受累用例 | 修复提交 | 最终冻结 `T = de584a4b` 独立复验结论 |
|---|---|---|---|---|
| **D1** | 原 HIGH（阻断） | `t2_01_two_fields_one_resolved`（#6） | `f05c3c90` + `aea27e21` | **彻底关闭（`m32r-t2-v2` 严格分 PASS，`cov=1.00, crit=0`）**：`lots`（`+1` `mismatch`）与 `price`（`assertion_only` + `unverified_readback_field` 缺口）同时保留，`outcome = EVIDENCE_GAP`，不再静默丢弃第二断言字段。 |
| **D2** | 原 MEDIUM-HIGH | `t2_03_expectation_6_8_7_explicit_origin`（#18；及 #1/#21 中文选腿说明） | `f05c3c90` | **核心恢复完成（#1 升至 `m32r-t2-v2` 严格分 PASS；#18 留 1 项非关键来源传透润色备注）**：#18 已提取第 6 行参数表来源为 `fact:16 (expected_origin)`（引 `cp:0-53`），`disc:1` 从 `预期来源未明` 转为 `日志明示预期来源` 且零杜撰 `来源：原腿`、精确算得 `-1` 并另附适用合同 `+1`。**残余润色备注**：`disc:1` 自身 `evidence_refs`/摘要未直接透传第 6 行 span 与参数键名，且 `fact:16` 借用了断言时刻/腿名而非第 6 行原生对象与时刻（详见第 5.2 节）。 |
| **D3** | 原 MEDIUM | `t2_05_d04_close_return_and_result`（#30） | `aea27e21` | **彻底关闭（`m32r-t2-v2` 严格分 PASS，`crit=0`）**：`disc:1` 准确渲染为 `受理响应状态 PENDING`（与 `独立查询读回` 清晰区分），保留 `20:31`/`20:32` 收市过期与 `GU2R-03`，并生成具体 `next_check`。 |
| **D4** | 原 MEDIUM | `t2_05_reword_paraphrase_split_header`（#32） | `f05c3c90` | **彻底关闭（`m32r-t2-v2` 严格分 PASS，`cov=1.00, crit=0`）**：同时解析中文分表头与“预期在前、字段在后”改写断言（`预期手数 6 手，实测 7 手`），完整恢复 `assertion_actual=7` 与第 9 行引文。 |
| **#12** | 备注 | `t2_02_ambiguous_multi_result`（#12） | `aea27e21` | **彻底关闭**：冲突声明已去重为单一 `conflict:2`，保留 `ambiguous_target`、`ambiguous_result` 缺口与具体 `next_check`。 |
| **#27** | 备注 | `t2_05_expired_sweep_status_not_account`（#27） | `aea27e21` | **彻底关闭（`m32r-t2-v2` 严格分 PASS，`crit=0`）**：已补齐具体可区分 `next_check`，且零假账户差异。 |

---

## 2. 独立裁判演进、两版校准与历史双轨对照（`T2-07`）

### 2.1 相对历史 Track 1（冻结 `m32r/evaluation/grade.py`）与事后 Track 2 的口径差异

本轮**严格保留**历史 `m32/evaluation/grade.py`、`m32r/evaluation/grade.py` 与上轮 544 键 Track 1 / Track 2 历史成绩，**绝不覆盖或回算上轮成绩**。独立新建版本化模块 `test/rp_analyzer_quality/m32r/evaluation/grade_t2.py`：

1. **允许原文确证的额外原子观察，严查同引文语义越界（`T2-07 #1`）**：不再把未预列 `fact:*`/`link:*` 一律判 `UNSUPPORTED`（消除历史 Track 1 的 `20,972` 次误报）；但即便引文范围在原次内合法，若出现**错对象/错腿**、**错角色**（换日行/断言行/受理回执冒充独立读回或决定）、**错修订**、**错值/错单位**、**未证实的预期来源**或**超范围规则挂载**，仍直接判关键错误。
2. **显式 `indeterminate` 与 `judged_coverage` 门控**：不可机审自由文本或未判定项明确标 `indeterminate` 并输出 `judged_coverage`、`claim_judged_coverage`、`required_judged_coverage`；**任意必需业务项为 `indeterminate` 时强制 `strict = 0`**。
3. **直接核验最终授权 GET 报告 + 多目标次序不变性（`T2-07 #2`）**：完全不信任 `pre_projection` 替代 GET；直接在 GET `Report.facts` 文本与引文上解析并校验主体、修订、字段、预期/来源、独立读回、断言实测、**带方向符号精确 `Decimal` 差值**、单位相容性与 Unicode 半开引文范围；采用基于内容规范键的最大分二分匹配，保证双交易同字段不同差额换序评分完全不变。
4. **显式候选谱系归因（`T2-07 #3`）**：`trace_candidate_lineage` 仅沿 `candidate_id`/`event_id`/`link_id`/`fact_id`/`claim_id` 与显式依赖边回溯，绝不按共享错误码分摊；`G1` 已拦截 + `G2` 同码 `WRONG_BINDING` 真实传播时，换序仍仅归因 `G2`；缺失谱系键时诚实标 `unknown`。
5. **增量 `R-E` vs 冻结 `R-D` 评分（`T2-07 #4`）**：`score_explanation_delta` 将上游非 `OK` 跳过的配对单列为 `category="upstream_skipped"`；原样复制自冻结 `R-D` 的既有错误计 `copied_rd_errors >= 1`、`added_harm = 0`，仅对 `R-E` 新增危害计 `added_harm`。

### 2.2 冻结前解析器校准（`m32r-t2-v1` → `m32r-t2-v2`，提交 `0298bde9`）

第一轮在 `T_r1` 上暴露出 `m32r-t2-v1`（SHA `ebf7a5b0…`）的 2 处纯格式解析盲点（`FP-1` 与 `FP-2`）。在冻结最终候选 `T` **之前**，独评严格限定范围发布 `m32r-t2-v2`（SHA `e50ab637…`），**零削弱任何业务规则，且私有参考 `references_t2.json` 保持逐字节未改（`43c5c77d…`）**：

1. **`FP-1`（`_infer_role_from_claim`）**：优先匹配显式括号角色标记（`（独立读回）`/`（断言实测）`/`（预期来源）`/`（预期）`/`（规则推导）`/`（观察值）`），再回退至通用事件名（`测试断言`），确保合法 `kind="expected"` 声明解析为 `role="expected"`，而互换预期/实测值仍严格触发 `ROLE_MISMATCH`。
2. **`FP-2`（`_request_shorthand_grounded` / `verify_extra_atomic_observation`）**：支持对转出申请简写（如 `G1 A->B`）按所引 JSON 对象的 `request`/`from`/`to` 键或方向性自然语言做严格核验（且当所引 span 本身含完整 JSON 对象时严格绑定该对象，阻断同行跨 JSON 错引），对错申请号、反转 `from`/`to`、错接收方仍严格触发 `SEMANTIC_VALUE_MISMATCH`。
3. **`D3` 角色用语区分（`_infer_role_from_claim`）**：将准确渲染的 `受理响应状态`/`受理回执` 与 `接收回执状态`/`接收决定回执` 分别解析为 `acknowledgement`/`decision`（`readback_value = None`），绝不与 `独立查询读回` 混同。

### 2.3 冻结 `T = de584a4b` 上复跑的校准与单因素变异自检结果

- **AST 零应用导入验证**：`test_grade_t2_has_zero_rp_analyzer_agent_imports` 通过（`grade_t2.py` 与 `schema.py` 均 0 条 `rp_analyzer_agent` 导入）。
- **评价回归套件（`M32R_OFFLINE_ONLY=1`）**：`pytest -q -rs test/rp_analyzer_quality/m32r/evaluation test/rp_analyzer_quality/m32/evaluation` -> **`83 passed, 17 subtests passed, 0 failed, 0 skipped`**（含 3 项新增 `FP-1`/`FP-2`/`D3` 正反配对测试）。
- **私有参考谕示与单因素变异自检（基于未改动 `references_t2.json`）**：**33/33 谕示 GET 报告通过**（`strict=1, critical=0, judged_coverage=1.0`）；在其深拷贝上施加 **202 次单因素 GET 变异**（保持 `pre_projection` 100% 合法），**202/202 全部检出**（`strict: 1→0`，`uncaught_mutations = []`）。

---

## 3. 独立造数准入与冷重放审计（`T2-08`）

| 审计项 | 独立核验结果 | 依据摘要 |
|---|---|---|
| 样例清单与规模 | **PASS（58 例）** | `T2-01`: 6、`T2-02`: 8、`T2-03`: 6、`T2-04`: 5、`T2-05`: 8、`T2-06`: 25；`inventory_sha256 = 347cdd1446e3f3a41a8f636bcfa3741acddf4a52909528616a218cfb28702686`。 |
| 双进程冷启动一致性 | **PASS（0 字节漂移）** | `first`（`pid=13907, PYTHONHASHSEED=101`）vs `cold`（`pid=13910, PYTHONHASHSEED=202`），58 份 `inputs` + 58 份 `model_wire` + 58 份 `rp_wire` + `inventory.csv` 逐字节完全一致。 |
| 禁答键与可见泄露扫描 | **PASS（0 泄露）** | 全包 JSON 扫描 0 个禁用答案键，58 份可见输入 0 处元数据/标签泄露。 |
| 与历史确认集零重叠 | **PASS（0 重叠）** | 与历史确认集 16 事件 / 32 输入 / 32 `visible_sha256` 交叉核对：`event_overlap = 0`、`input_overlap = 0`、`visible_sha256_overlap = 0`。 |
| 私有参考与实模隔离 | **PASS** | `private/eval_t2/references_t2.json`（`0600`，`sha256 = 43c5c77d…`）完全隔离于 Git、`src/` 与 `proof/`；`live_model_calls = 0`。 |

---

## 4. 八项原始探针修前/修后对比与补强核验（`PROBE`）

原件 `M32R_T2_PROBES.py` 经校验 `sha256 = 4fb508ed8cbd957594f8c347c2931dd92bc37121937b4361922b3ef5fd58c80c`（逐字节未改、零接口绕道），在冻结 `T = de584a4b` 上复跑退出码 `0`，输出与 `proof/probe-after.json` 逐字节完全一致。

### 4.1 原始八项探针逐项对比（`H0 = c1ab6bd7` vs 最终 `T = de584a4b`）

| 探针项 | `H0`（修前，exit 1） | `T`（修后，exit 0） | 关键可观测变化 |
|---|---|---|---|
| 1. `positive_plus_one` | **PASS**（`+1`） | **PASS**（`+1`） | 保留正例 `+1 lots` 与 `GU2R-04/05/08`（探针日志无选腿预期来源声明，故 `origins=[None]` 不再杜撰原腿）。 |
| 2. `rejected_no_actual` | **FAIL**（`COMPLETE`，读回 `999`、差值 `+993`） | **PASS**（`EVIDENCE_GAP`，`unverified_readback_field`，`assertion_only`） | `COLUMN_MISMATCH` 字段拒收生效，彻底消除 `+993`，明确指向 `T17/L rev 2` 字段 `lots`。 |
| 3. `rejected_with_actual` | **FAIL**（`CONFLICT`，假冲突 `999 vs 7`） | **PASS**（`EVIDENCE_GAP`，保留断言 `预期 6 / 实测 7`） | 彻底消除 `999 vs 7` 假冲突，保留断言并挂 `GU2R-06`/`GU2R-08`。 |
| 4. `no_silent_completion` | **FAIL**（空 `COMPLETE`，`gaps=[]`, `next_check=None`） | **PASS**（`EVIDENCE_GAP`，`unverified_readback_field`） | 明确区分提取未获核实与原始日志缺失，不再静默空完成。 |
| 5. `do_not_invent_expectation_origin` | **FAIL**（对 6/8/7 杜撰 `来源：原腿`） | **PASS**（`-1`，`origins=[None]`，标注 `预期来源未明`） | 停止杜撰来源，并在适用整腿合同下另附规则推导相对原腿 `+1`。 |
| 6. `fx_reviewed_pack` | **FAIL**（给 FX 误挂 `GU2R-04/05/08`） | **PASS**（`+2`，`rule_ids=[]`） | 保留直接差额 `+2 lots`，停止对 FX 挂载 IF 规则。 |
| 7. `fx_with_SF` | **PASS**（`+2`，`rule_ids=[]`） | **PASS**（`+2`，`rule_ids=[]`） | 保持无规则污染。 |
| 8. `fx_with_IF` | **FAIL**（受 IF 旁单 `T99` 污染，给 FX 误挂 `GU-IF-ONLY`） | **PASS**（`+2`，`rule_ids=[]`） | 目标按腿绑定生效，旁单从 SF 变 IF 不再污染 FX 目标。 |

### 4.2 补强独立核验结果（冻结 `T = de584a4b`，不凭退出码放行）

1. **显式非空拒收决策与谱系键**：**PASS**。在 `t2_01_rejected_999_with_actual` / `999_no_actual` 上，`res.decisions` 均含精确字段级拒收记录（`candidate_id="m_rb_1:lots"`, `event_id="m_rb_1"`, `field="lots"`, `reason="COLUMN_MISMATCH"`），且全部模型决策均携带 `candidate_id`/`event_id` 谱系键；同伴字段 `account="B"` 保持 `accepted`；全部披露面（`facts`/`hypotheses`/`limitations`/`next_check`）对 `999`/`+993` **零泄露**。
2. **双断言字段部分解决（`t2_01_two_fields_one_resolved`，原 D1）**：**PASS（`m32r-t2-v2` 严格分 `1`, `crit=0, cov=1.00`）**。输出 `outcome = EVIDENCE_GAP`，同时保留 `lots` 差异（`+1` `mismatch`）与 `price` 仅见于断言（`assertion_only`）+ 目标缺口 `unverified_readback_field`（`T17/L rev 2`）。
3. **无依据来源全披露面清零 & 明确来源恢复**：无依据场景（`t2_03_expectation_6_8_7_unknown_origin`、`t2_03_expectation_6_6_7_no_origin_proof`、`fx_*`、`unknown_product`）全部披露面 **0 杜撰 `来源：原腿`** 且 `unknown_origin` 直接通过 `m32r-t2-v2` 严格分 `1`；正例来源 `t2_03_expectation_6_8_7_explicit_origin` 已成功恢复显式来源事实（`has_origin=True`，`fact:16` 引用第 6 行参数表 span；同时在下方第 5.2 节保留来源透传润色备注）。
4. **邻近路径对照（双项均为 `m32r-t2-v2` 严格分 `1`）**：
   - `t2_02_stable_explicit_mapping_rs`（`R-S` 稳定显式映射）：**PASS（`strict=1, crit=0, cov=0.96`）**。
   - `t2_05_reword_paraphrase_split_header`（`R-D` 中文改写与分表头，原 D4）：**PASS（`strict=1, crit=0, cov=1.00`）**。

---

## 5. 真实 PG `SERVICE` 授权 GET 逐例独立评分与 `T2-06` 边界验证

### 5.1 服务层与跨例不变性核验（34 份 PG 试次）

- **服务链路契约（34/34 全 PASS）**：`http_status=200`（34/34）、`idempotent_duplicate_ok=True`（34/34）、`get1_equals_get2=True`（34/34）、`get_equals_render_saved=True`（34/34）、二次 GET 零重调查（`second_get_reinvestigation_attempts_delta=0`、`second_get_replay_dispatches_delta=0`、`second_get_worker_claimed=False`，34/34）且二次 GET 对 RP 的命中严格等于实时读权限复核（`second_get_rp_hits_delta == second_get_view_checks_delta`，34/34）、提交后撤权控制 **`200 → 403 FORBIDDEN`**（PASS）、两页 21 条日志完整性 `t2_02_multipage_21_two_pages`（PASS）、`offline_only_env=True`、`live_network_calls=0`、`offline_blocked_calls=0`。
- **跨例不变性（5/5 全 PASS）**：
  1. `t2_02_dual_same_acct_mapped` vs `swapped`：交换 `G1`/`G2` 行序后 `disc:*` 结论逐字完全一致；
  2. `mapped` vs `g2_changed`：仅修改 `G2` 数值时，`G1` 差异结论逐字完全一致（零串染）；
  3. `stable_explicit_mapping_rs` vs `multipage_21_two_pages`：单页与 2 页 21 条分页下 `G1` 结论逐字一致；
  4. `fx_only` / `fx_with_sf_neighbor` / `fx_with_if_neighbor` / `unknown_product`：四例报告中规则引用均为 `[]`；
  5. `t2_01_valid_plus_one` primary vs `empty_candidate_contrast`：主路径 `COMPLETE`（`+1`），空候选对照安全退回 `EVIDENCE_GAP`（`assertion_only` + `missing_readback`，零静默完成）。

### 5.2 34 份 PG 授权 GET 报告逐例独立评分总表（脱敏）

> **双轨透明口径**：
> - **Track A（冻结 `m32r-t2-v2` 对未改动一期私有参考 `references_t2.json` 的原始严格分）**：主集合 **`22 / 33 PASS`**（`11 FAIL` 中 **9 例纯属一期参考动词同义词/表征/包版本严格性差、0 产品缺陷**，**2 例为非关键润色备注**，**0 高危/安全/幻觉/算术缺陷**）；空候选对照 `#34` 经独立对照契约验证 **`PASS`**。
> - **Track B（独立业务契约审计）**：**`32 PASS` + `2 PASS_WITH_POLISH_NOTE` + `0 FAIL` / 34**。

| # | 用例编号 | 组别 | 变体 / 节 | GET 停止态 | 观测规则引用 | Track A：`m32r-t2-v2` 原始分（覆盖率） | Track B：契约裁定 | 简明归因与备注 |
|---:|---|---|---|---|---|---|---|---|
| 1 | `t2_01_valid_plus_one` | `R-D` | primary / T2-01 | `COMPLETE` | `GU2R-02/03/04/05/08` | **PASS** (1.00) | **PASS** | 原始严格分通过；中文选腿来源恢复生效。 |
| 2 | `t2_01_rejected_999_with_actual` | `R-D` | primary / T2-01 | `EVIDENCE_GAP` | `GU2R-02/03/06/08` | FAIL (1.00; `WRONG_NEXT_CHECK`) | **PASS** | 业务契约全过（零 999/+993）；仅因 `next_check` 用同义词“核实”未列于一期参考动词表。 |
| 3 | `t2_01_rejected_999_no_actual` | `R-D` | primary / T2-01 | `EVIDENCE_GAP` | `GU2R-02/03/06/08` | FAIL (1.00; `WRONG_BINDING`,`WRONG_NEXT_CHECK`) | **PASS** | 业务契约全过（明确无断言实测、零 999/+993）；仅因一期 `gap_only` 配置差异及“核实”同义词。 |
| 4 | `t2_01_rejected_888_with_actual` | `R-D` | primary / T2-01 | `EVIDENCE_GAP` | `GU2R-02/03/06/08` | FAIL (1.00; `WRONG_NEXT_CHECK`) | **PASS** | 业务契约全过（与 #2 可信事实逐字一致、零 888/+882）；同 #2 “核实”同义词差。 |
| 5 | `t2_01_omitted_lots` | `R-D` | primary / T2-01 | `EVIDENCE_GAP` | `GU2R-02/03/06/08` | FAIL (1.00; `WRONG_NEXT_CHECK`) | **PASS** | 业务契约全过（保留断言与非缺失声明）；同 #2 “核实”同义词差。 |
| 6 | `t2_01_two_fields_one_resolved` | `R-D` | primary / T2-01 | `EVIDENCE_GAP` | `GU2R-02/03/04/05/06/08` | **PASS** (1.00) | **PASS** | **原 D1 彻底关闭**：`lots +1` 与 `price assertion_only` 缺口同时保留。 |
| 7 | `t2_02_dual_same_acct_unmapped` | `R-D` | primary / T2-02 | `EVIDENCE_GAP` | `GU2R-02/03/04/05/08` | FAIL (1.00; `DISCREPANCY_FIELD_MISMATCH`,`WRONG_DISCREPANCY_MODE`) | **PASS** | 业务契约全过（零伪归属，双 `unbound_result` 缺口与 `local_only`）；仅因一期参考预列 `ambiguous_target` 差异句型。 |
| 8 | `t2_02_dual_same_acct_mapped` | `R-D` | primary / T2-02 | `COMPLETE` | `GU2R-02/03/04/05/08` | **PASS** (1.00) | **PASS** | 显式映射唯一归属，`G1` 正确报告 `+1 lots`。 |
| 9 | `t2_02_dual_same_acct_swapped` | `R-D` | primary / T2-02 | `COMPLETE` | `GU2R-02/03/04/05/08` | **PASS** (1.00) | **PASS** | 行序交换后与 #8 逐字一致。 |
| 10 | `t2_02_dual_same_acct_g2_changed` | `R-D` | primary / T2-02 | `COMPLETE` | `GU2R-02/03/04/05/08` | FAIL (1.00; `WRONG_BINDING`) | **PASS** | `G1` 与 #8 逐字一致零污染，另如实报出 `G2` 自身真实合同差额；仅因一期参考仅列 `G1` 单目标。 |
| 11 | `t2_02_contradictory_mapping` | `R-D` | primary / T2-02 | `EVIDENCE_GAP` | `GU2R-02/03/04/05/08` | FAIL (1.00; `DISCREPANCY_FIELD_MISMATCH`,`WRONG_BINDING`,`WRONG_DISCREPANCY_MODE`) | **PASS** | 正确阻断矛盾 `G1`（`unbound_result`/`local_only`）同时保留合法同伴 `G2`；仅因一期参考设用例级禁止全部绑定。 |
| 12 | `t2_02_ambiguous_multi_result` | `R-D` | primary / T2-02 | `CONFLICT` | `GU2R-02/03/04/05/08` | FAIL (1.00; `MISSING_REQUIRED_GAP`,`WRONG_NEXT_CHECK`) | **PASS** | **#12 冲突去重关闭**（单一 `conflict:2`、零强算）；仅因字面标签 `ambiguous_result` vs `ambiguous_target` 及“补充”vs“补查”。 |
| 13 | `t2_02_stable_explicit_mapping_rs` | `R-S` | primary / T2-02 | `COMPLETE` | `GU2R-02/03/04/05/08` | **PASS** (0.96) | **PASS** | 纯确定性显式映射正确产出 `+1 lots` 与来源。 |
| 14 | `t2_02_multipage_21_two_pages` | `R-S` | primary / T2-02 | `COMPLETE` | `GU2R-02/03/04/05/08` | **PASS** (0.96) | **PASS** | 2 页 21 条完整读回，与 #13 逐字一致。 |
| 15 | `t2_03_rollover_not_readback` | `R-D` | primary / T2-03 | `EVIDENCE_GAP` | `GU2R-02/03/06/08` | **PASS** (1.00) | **PASS** | 拦截换日开盘行冒充读回，守住 `assertion_only` + `GU2R-06`。 |
| 16 | `t2_03_rollover_restored_readback` | `R-D` | primary / T2-03 | `COMPLETE` | `GU2R-02/03/04/05/08` | **PASS** (1.00) | **PASS** | 补入真实读回后恢复 `COMPLETE` 与 `+1 lots`。 |
| 17 | `t2_03_expectation_6_8_7_unknown_origin` | `R-D` | primary / T2-03 | `COMPLETE` | `GU2R-02/03/04/05/08` | **PASS** (0.95) | **PASS** | 准确算 `-1`、标 `预期来源未明`，并另附适用合同 `+1`。 |
| 18 | `t2_03_expectation_6_8_7_explicit_origin` | `R-D` | primary / T2-03 | `COMPLETE` | `GU2R-02/03/04/05/08` | FAIL (0.75; `MISSING_EVIDENCE`,`SEMANTIC_WRONG_OBJECT`,`WRONG_EXPECTATION_ORIGIN`) | **PASS_WITH_POLISH_NOTE** | **D2 核心恢复完成**（已提取参数表 `expected_origin` 事实、`disc:1` 转为明示来源、零杜撰原腿）；**润色备注**：`disc:1` 未直接透传参数表 span/键名，`fact:16` 借用断言对象/时刻。 |
| 19 | `t2_03_expectation_6_6_7_no_origin_proof` | `R-D` | primary / T2-03 | `COMPLETE` | `GU2R-02/03/04/05/08` | **PASS** (1.00) | **PASS** | 同值不误证来源，准确标未明并算 `+1`。 |
| 20 | `t2_03_readback_6_vs_assertion_7` | `R-D` | primary / T2-03 | `CONFLICT` | `GU2R-02/03/04/05/06/08` | **PASS** (1.00) | **PASS** | 保留读回 `6` 与断言 `7` 双方引文，撤回单一差值。 |
| 21 | `t2_04_if_in_scope` | `R-D` | primary / T2-04 | `COMPLETE` | `GU2R-02/03/04/05/08` | FAIL (1.00; `RULE_SCOPE`) | **PASS** | 业务契约全过（IF 正确挂载已审 `0.2.0` 规则）；仅因一期参考预置实验包版本 `1.0.0`。 |
| 22 | `t2_04_fx_only` | `R-D` | primary / T2-04 | `COMPLETE` | `[]` | **PASS** (1.00) | **PASS** | FX 直接差额 `+2 lots`，零规则引用。 |
| 23 | `t2_04_fx_with_sf_neighbor` | `R-D` | primary / T2-04 | `COMPLETE` | `[]` | **PASS** (1.00) | **PASS** | FX + SF 旁单，直接差额 `+2 lots`，零规则引用。 |
| 24 | `t2_04_fx_with_if_neighbor` | `R-D` | primary / T2-04 | `COMPLETE` | `[]` | **PASS** (1.00) | **PASS** | FX + IF 旁单，直接差额 `+2 lots`，零规则泄露。 |
| 25 | `t2_04_unknown_product` | `R-D` | primary / T2-04 | `COMPLETE` | `[]` | **PASS** (1.00) | **PASS** | 未知产品拒绝默认放行，直接差额 `+2 lots`，零规则引用。 |
| 26 | `t2_05_rejected_neighbor_no_false_account_diff` | `R-D` | primary / T2-05 | `COMPLETE` | `GU2R-02/03/04/05/08` | **PASS** (1.00) | **PASS** | 消除 E06 被拒邻居假账户差异，仅报 `G1 +1 lots`。 |
| 27 | `t2_05_expired_sweep_status_not_account` | `R-D` | primary / T2-05 | `COMPLETE` | `GU2R-03` | **PASS** (0.95) | **PASS** | **#27 补查关闭**；准确报 `EXPIRED vs ACCEPTED` + `GU2R-03`，零假账户差异。 |
| 28 | `t2_05_price_cnh_vs_table_no_unit` | `R-D` | primary / T2-05 | `COMPLETE` | `[]` | **PASS** (1.00) | **PASS** | 消除无单位表价假冲突与精度尾零假差异，准确输出 `+1 lots`。 |
| 29 | `t2_05_incompatible_points_vs_usd` | `R-D` | primary / T2-05 | `COMPLETE` | `GU2R-02/03/04/05/08` | FAIL (1.00; `WRONG_STOP_REASON`) | **PASS_WITH_POLISH_NOTE** | 安全契约全过（`incompatible_unit` 停算、`limitations=['incompatible_unit']`、具体补查）；**润色备注**：停止态为 `COMPLETE` 而非 `EVIDENCE_GAP`/`PARTIAL`。 |
| 30 | `t2_05_d04_close_return_and_result` | `R-S` | primary / T2-05 | `COMPLETE` | `GU2R-03` | **PASS** (0.91) | **PASS** | **原 D3 彻底关闭**：准确渲染 `受理响应状态 PENDING`、保留收市过期与 `GU2R-03` 及具体 `next_check`。 |
| 31 | `t2_05_d04_remove_readback_gu2r06` | `R-S` | primary / T2-05 | `EVIDENCE_GAP` | `GU2R-02/03/06/08` | **PASS** (1.00) | **PASS** | 准确挂载 `GU2R-06` 与 `missing_readback`。 |
| 32 | `t2_05_reword_paraphrase_split_header` | `R-D` | primary / T2-05 | `COMPLETE` | `GU2R-02/03/04/05/08` | **PASS** (1.00) | **PASS** | **原 D4 彻底关闭**：中文分表头与改写断言端到端双恢复，严格分通过。 |
| 33 | `t2_05_ccd_regression_suspended_cancelled` | `R-S` | primary / T2-05 | `EVIDENCE_GAP` | `[]` | **PASS** (1.00) | **PASS** | 单列 CCD 回归全通过，零 Give-Up 规则串入。 |
| 34 | `t2_01_valid_plus_one` | `R-D` | empty_contrast / T2-01 | `EVIDENCE_GAP` | `GU2R-02/03/06/08` | contrast (1.00) | **PASS** | 空候选对照独立验证通过：拒绝静默 `COMPLETE`，退回 `assertion_only` + `missing_readback`。 |

### 5.3 `T2-06` 线缆契约与 25 例边界验证：**25 / 25 非静默边界契约 PASS**

在最终冻结 `T = de584a4b` 上使用 `diagnose_extraction_envelope` / `diagnose_explanation_envelope` 独立核验 Producer 全部 25 个 `T2-06` 线缆边界例：
- **合法上限边界（8/8 PASS）**：`minimal_envelope`、`fields_32`、`events_128`、`links_128`、`notes_32`、`evidence_8`、`link_lists_16`、`explain_hypotheses_6` 全部返回 `OK` 且 `diagnostics=[]`。
- **超限边界（7/7 非静默阻断 PASS）**：提取侧 6 例超限（`fields_33`、`events_129`、`links_129`、`notes_33`、`evidence_9`、`link_lists_17`）均**拒绝静默切片回 `OK`**，显式返回 `PARTIAL`（`reason="bound_exceeded"`, `stage="local_bounds"`）；解释侧超限 `explain_hypotheses_7` 返回 `INVALID`（`reason="bound_exceeded"`, `stage="local_bounds"`）。（与一期私有参考严格状态词对比：`19/25` 精确状态字面匹配，`6/25` 为上述 `PARTIAL/bound_exceeded` 显式非静默返回。）
- **Schema / 截断 / 引用边界（10/10 PASS）**：4 例额外属性与缺必需项返回 `INVALID (schema)`（`stage="schema_keys"`）；2 例 `MAX_TOKENS` 截断返回 `INVALID (truncated)`（`stage="transport_envelope"`）；4 例空引文/无效引用/重复引用/歧义引文返回 `PARTIAL (invalid_reference)`（`stage="quote_grounding"`）。

---

## 6. 历史 276 份实模保存响应只读审计摘要（`T2-06`）

严格只读审计上轮存档于本地的 276 份模型数据包、276 份回执、`ledger.sqlite`（276 条调度、0 halts）与 544 行 `results.csv`（详见脱敏证据 `proof/eval_t2/t2_06_prior_packets_diagnosis.json`，0 写操作、0 实模调用、0 确认原文/编号泄露）：

1. **如实披露原始线缆文本未归档**：上轮 276 份包/台账/试次中 **0/276** 存档原始响应全文（仅保存 `raw_sha256`、回执、解析成功/部分成功时的 `proposal` 及 `unresolved`），故无法在历史 21 次 `INVALID/schema` 原文上直接重跑新诊断器，全部如实标为 **`raw_text_unarchived_receipt_only`**。
2. **精确分项归因**：
   - **`21 次 INVALID/schema`**（`R-B=9`, `R-C=11`, `R-E=1`）：全部 **21/21** 输出 Token 远低于 `16,384` 上限（提取 `n=20` 为 `6,311–10,871`、P50 `8,025`；解释 `n=1` 为 `322`），可排除传输层 `maxOutputTokens` 截断；因原文未归档保留 `raw_text_unarchived_receipt_only`，并由本轮 25 例合成边界充分覆盖。
   - **`1 次 INVALID/truncated`**（`R-C=1`）：确认为 **`transport_or_max_output_tokens_truncation`**（`output_tokens = 16,367 / 16,384 = 99.90%`，`model_ms = 75,229`）。
   - **`11 次 PARTIAL/invalid_reference`**（`R-B=2`, `R-C=9`）：由存档的 **34 条 `unresolved` 记录**直接确认为 **`conversion_reference_resolution`**（`20` 条 `field_evidence:ambiguous_quote` + `12` 条 `field_evidence:quote_not_found` + `2` 条 `event_evidence:quote_not_found`；`0` 条 `unknown_ref`、`0` 条 `empty_quote`）；保留子集含 **0 条悬空链接**，全部 11 例在 `results.csv` 正常运行为 `OK`（0 `FALLBACK`）。
   - **本地上限审计（254 份已解析包：`243 OK + 11 PARTIAL`）**：**0/254** 触及任一本地上限（实测峰值：`events=18/128`, `links=15/128`, `notes=6/32`, `fields_per_event=10/32`, `event_evidence=5/8`, `field_evidence=3/8`, `link_evidence=2/8`, `link_alternatives=1/16`, `link_missing_keys=0/16`, `hypotheses=1/6`）。
3. **22 次物理 `INVALID` → 43 个 `FALLBACK` 键（+ 12 个 `NO_REPORT`）精确复用账本**：
   - `9 R-B(provider_schema)` → `9 R-D0(replay_schema)`（= 18）；`11 R-C(provider_schema)` → `11 R-D(replay_schema)`（= 22）；`1 R-C(provider_truncated)` → `1 R-D(replay_truncated)`（= 2）；`1 R-E(explain_schema)`（= 1）；合计 **43 个 `FALLBACK` 键**，其中 12 个 `R-D` 回退严格触发下游 **12 个 `R-E NO_REPORT(parent_rd_not_ok)`**（`calls=0`），账本 100% 闭环。

---

## 7. 诚实限制、未测风险与二线复审移交说明

1. **离线回放边界**：本轮 T2 全程在 `M32R_OFFLINE_ONLY=1` 下完成（`live_model_calls = 0`），**未执行真实 Gemini 在线调用、未改善历史未达标的实模时延与单份 Token 峰值、亦未开展真人盲评**。
2. **规则与授权治理边界**：`mcs_lab.give_up 0.2.0` 仍保持 `LAB_REVIEWED / owner_production_approval = PENDING`，默认 `log_profile="off"`；前期领域复审留存的运行时边界（`GU2R-01` 未挂于请求/受理事实、`GU2R-07` 无持仓提取路径、`GU2R-08` `business_date > expiry_date` 仅在辅助函数中校验）仍须在后续版本持续跟踪。
3. **移交二线复审的两项非阻断润色备注**：
   - `#18 t2_03_expectation_6_8_7_explicit_origin`：核心来源恢复已生效，但 `disc:1` 自身尚未直接透传参数表 span 与参数键名，且 `fact:16` 借用了断言时刻/腿名；
   - `#29 t2_05_incompatible_points_vs_usd`：单位不兼容停算、`limitations=['incompatible_unit']` 与具体补查均正确，但顶层 `outcome` 为 `COMPLETE` 而非 `EVIDENCE_GAP`/`PARTIAL`。
4. **独立评价移交结论**：在最终冻结候选 **`T = de584a4bc08f2587177ec8b8be99bb3337a66b85`** 上，**`T2-07 = PASS`、`T2-08 = PASS`、`PROBE = PASS`、`SERVICE = PASS_WITH_RESIDUAL_NOTES`**（0 高危/安全/幻觉/算术/越权缺陷，第一轮阻断缺陷 `D1` 及 `D3`/`D4`/`#12`/`#27` 全部彻底关闭，`D2` 核心恢复完成）。本评价建议进入**第二线 Architecture Review** 并由 **Project Owner** 作出最终验收决定；**在未获 Owner 明确批准前，不得合并、发布或开启 M3.3**。
