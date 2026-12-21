# IF Give-Up 规则包 v0.2.0 · 中文业务审阅稿（M3.2-R）

**状态：`PENDING_INDEPENDENT_REVIEW`**（作者草案，尚未经独立 Domain Reviewer 签核；`give_up_review.py` 未由作者创建，默认阻断为 `REVIEW_REQUIRED`，严禁作者自审代签。）

## 1　审阅基线与版本隔离

- **规则包标识**：`mcs_lab.give_up` · 版本 `0.2.0` · Study `m32r-20261221`
- **规则包摘要（SHA-256）**：`4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5`
- **作者与初始状态**：`DomainAuthor32R` · `PENDING_INDEPENDENT_REVIEW`（各条规则均为 `DRAFT`）
- **固定模拟基线**：`MCS_LAB` · 修订 `3e7fe9fe614fe2e626ae763e67066646aaaccd67` · 产品 `IF` · 操作 `trade_give_up`
- **独立合成扩展合同**：`SYNTH-GU-EXT`（`SYNTHETIC_EXTENDED_CONTRACT`，与原生 `MCS_LAB` 严格分离）
- **历史兼容声明**：旧版 `MCS_LAB 0.1.2`（`mcs_lab.py` / `lab.py` / `lab_review.py`，摘要 `bc20ab469f90252ce3b9a481e13dd8cf9161f60d4a16f279573d6d340a46ec2b`）与历史成绩原样保留，未作任何修改。
- **适用范围**：仅限授权项目原次（original failed attempt）及截止点内可证明的单一模拟运行。核心业务含义严格限定于固定修订 3e7fe9f 的 MCS_LAB 合同；扩展结果行、显式修订链、注入异常与错误预期场景仅在日志明示且满足适用条件时适用独立标注的合成合同 SYNTH-GU-EXT。显式业务日按香港时间（HKT）解释，跨日与跨运行不自动串联。
- **排除边界**：严禁外推至交易所（HKEX/HKCC/SEOCH）或公司生产现场规则；不覆盖持仓转移（position transfer）、净减（net_down）、均价组合（APT）、移仓（roll）、期权冻结截止推导、后台系统根因确认或跨项目关联。旧 MCS_LAB 0.1.2（mcs_lab.py / lab.py / lab_review.py）与历史成绩原样保留，不作任何修改。

## 2　固定版 MCS `3e7fe9f` 实跑核对结论

在编写规则包前，已直接检视并实跑固定提交 `3e7fe9fe614fe2e626ae763e67066646aaaccd67` 的 `positions.py`、`common.py`、`B.md`、`kit/specs/CYCLE_AND_POST_TRADE.md`、`kit/contracts/READ_MODEL.md` 与 `api.py`，核实以下原生行为：

1. **整腿预留、无原生部分转出**：`give`（`positions.py#L588-L607`）仅接收一整条 `ACTIVE` 且 `flag='OPEN'` 的成交腿，写入 `leg['reserved']=request` 并发出含 `request`/`leg`/`to`/`sender`/`status='PENDING'`/`day` 的 `GIVE_REQUEST`；提交后 `positions` 与 `gross` 仍归转出方，仅 `reserve` 增加、`available` 减少。若要部分转出，必须先经 `split`（`positions.py#L571-L585`）将父腿标为 `SPLIT` 并生成 `TRADEID:B:1` 等子腿。
2. **接收确认原地替换、不发新交易号**：`take(accept=True)`（`positions.py#L610-L622`）仅受理 `PENDING` 请求，释放 `reserved` 后调用 `replace`（`positions.py#L538-L560`），发出 `LEG_REPLACED`、追加不可变 `replacements` 快照，并在**原地更新原腿**的 `account`/`flag`/`source` 且递增 `revision`（初建腿不含显式 `revision` 键，首次替换由隐含 `1` 增至 `2`）。**固定版 MCS 不生成新 trade ID，也不改变原腿的 `lots`、`price` 或 `series`。**
3. **短回执缺接收方字段**：`take` 发出的 `GIVE_RECEIPT` 业务字段仅含 `request` 与 `status`（`common.py#L9-L23` 追加 `id`/`day`/`key`/`kind`/`event_at`/`seq`/`rule`），不包含 `receiver`；`on_close`（`positions.py#L821-L825`）释放未答复腿的 `reserved`，将状态置为 `EXPIRED` 并发出仅含 `request` 业务字段的 `GIVE_EXPIRED`。
4. **扩展场景另立合成合同**：因此，涉及新结果交易号、显式 `rev 1 → rev 2` 查询映射、接收成功后注入字段偏差（如 `6 → 7` 手）或错误测试预期（如预期 `5` 手对实测/合同 `6` 手）的场景，全部独立归入 `SYNTH-GU-EXT` 合成合同，绝不冒充 MCS 原生行为或交易所现场规则。

## 3　公开开发例演示：每条规则能改变什么

### 3.1　主教学例（`SYNTH-GU-EXT` 公开合成例，业务日 `2026-09-11`，合约 `SIM-IF`，到期日 `2026-10-29`）

| 同一原次与运行的可见观察 | 规则约束下可向 QA 说明的内容 | 涉及规则 |
| --- | --- | --- |
| ① 08:02 更替返回 `T17/L rev 1`（A、BUY、6 手、125 点）；08:04 选中该整腿并据以设预期 6 手 | 记录来源腿与预期构造来源（`expected_origin = T17/L rev 1`），业务日 `2026-09-11` 与到期日 `2026-10-29` 独立保存 | GU2R-01、GU2R-06、GU2R-08 |
| ② 08:05 提交 G1（A→B），响应 `G1 accepted for processing`，状态 `PENDING` | 分别报告 G1 已获受理且处于 `PENDING`；接收确认前归属仍在 A | GU2R-01 |
| ③ 09:11 B 发起 Take-Up；09:12 决定回执 `G1 / receiver B / ACCEPTED` | 唯一绑定至 G1，确认 B 已接受；仅命令本身不算确认 | GU2R-02 |
| ④ 10:10 查询 G1 结果返回 1 行：`来源 T17/L rev 1 → 结果 T17/L rev 2`（B、SIM-IF、BUY、7 lots、125 points） | 依显式映射唯一绑定结果行；账户/合约/方向/价格相符，数量实测 7 手 − 预期 6 手 = `+1` 手；全账户持仓未证实 | GU2R-04、GU2R-05、GU2R-07 |
| ⑤ 10:11 断言核对 `T17/L rev 2`：预期 6 手、实测 7 手 | 标明由 10:10 查询派生，不重复计为第二份独立读回；报告**接收成功与数量 +1 手并存**，首次可见差异在 10:10 查询，**不可确认变异步骤或系统根因**，建议核对预期来源与修订记录 | GU2R-06、GU2R-08 |

### 3.2　只改一个因素：逐条演示每条规则如何改变结论

| 规则 | 单因素变化（反例或删证） | 没有该规则的风险 | 启用该规则后的可复核变化 |
| --- | --- | --- | --- |
| `GU2R-01` | 删除显式 `status=PENDING` 或仅留孤立词 `accepted` / 未 `split` 直接申报部分转出 | 把受理或孤立词误判为接收成功，或误认 MCS 支持直接部分转出 | 仅留“提交获受理”；孤立 `accepted` 与未拆分部分转出直接拒收 |
| `GU2R-02` | 将回执号 `G1` 改为 `G2`（接收方仍为 B），或删掉回执仅留 `take` 指令 | 按同接收方或命令文本错绑给 `G1` | `G1` 决定退回未知；`G2` 回执只归 `G2`，不污染 `G1` |
| `GU2R-03` | 09:00 断言 `PENDING` + 20:31 读到 `G1 EXPIRED`；再加一条同号 `ACCEPTED` 回执 | 用晚到状态抹去早先断言，或按时间选一个终态覆盖冲突 | 无冲突时并存保留早先差异与后续过期；冲突时标 `TERMINAL_CONFLICT` 并留全引文 |
| `GU2R-04` | 删除 `G1 → T17/L rev 2` 映射，或回执指 `rev 2` 而读回仅见未关联 `rev 3` | 按数量/账户或行序强行匹配，导致错绑 | 保留局部读数，标记 `MAPPING_MISSING` / `UNLINKED_REVISION`，撤回绑定与差值 |
| `GU2R-05` | 结果行 `7 → 6`（同步改断言），或将单位改为不兼容 `shares` / 缺单位 / 双值冲突 | 忽略单位口径差异或吞掉矛盾读回 | `7→6` 变为 `match`（差值 `0`）；单位不兼容报 `incompatible_unit`；矛盾报 `conflict` |
| `GU2R-06` | (a) 结果与合同均为 `6`、测试预期为 `5`；(b) 删除 10:10 独立查询只留 10:11 断言 | (a) 错怪清算系统；(b) 把断言伪造为独立系统读回 | (a) 报 `expectation_mismatch` 查测试预期；(b) 降级为 `assertion_only` 测试记录 |
| `GU2R-07` | 仅有结果行 7 手或原仓 10 预留 4 可用 6，删掉收盘独立持仓读回 | 把可用量或单条结果行误当作全账户实仓 | 拒收为持仓证据（`AVAILABLE_OR_RESERVED_NOT_HOLDING` / `RESULT_ROW_NOT_HOLDING`），持仓差额未知 |
| `GU2R-08` | 声称 take 步骤改坏了数量、或读取覆盖为 `denied`、或角色为 `plan` | 从现象猜根因、把拒读当缺记录、把计划当事实 | 阻断根因外推（`FORBIDDEN_CAUSAL_EXTRAPOLATION`）、拒读（`COVERAGE_DENIED`）与未完成角色（`NON_COMPLETED_ROLE`） |

## 4　中文审阅总览表（规则包摘要 `4c71bd13910ebfcc…`）

| 规则 ID | 适用范围 | 业务含义摘要 | 功能映射动作 | 可执行校验与测试 | 删证/单变效应 | 审阅状态 |
| --- | --- | --- | --- | --- | --- | --- |
| `GU2R-01` (v0.2.0) | `MCS_LAB` | 在 MCS_LAB 中，give 只对整条有效开仓腿（或经 split 产生的子腿）生效；受理响应只表明系统接下了申请并预留该腿，接收方确认前归属仍在原方。只有明确状态记录才可报告 PENDING。 | `novation, split, give` | `give_up_pack.py::validate_request_acknowledgement` · `test_domain_pack.py::test_gu2r_01_request_acknowledgement_and_whole_leg_selection` | 删掉显式 status=PENDING 记录后，只保留 G1 提交获受理，不再报告 PENDING 状态。 | PENDING_INDEPENDENT_REVIEW |
| `GU2R-02` (v0.2.0) | `MCS_LAB` | take 指令仅表示尝试；匹配的决定回执才能证明接收方已接受或拒绝。状态快照只证明读回时点见到该终态，不能还原接收方操作时刻。 | `give, take` | `give_up_pack.py::validate_receiver_decision` · `test_domain_pack.py::test_gu2r_02_receiver_decision_and_short_receipt_binding` | 将回执中的请求号由 G1 改为 G2，即使接收方仍是 B，G1 的接收决定立即退回未知，G2 的回执不污染 G1。 | PENDING_INDEPENDENT_REVIEW |
| `GU2R-03` (v0.2.0) | `MCS_LAB` | 早先待处理断言失败与收市后读到过期可以同时成立；过期说明申请未经接受而结束且归属留原方。同一申请的 ACCEPTED、REJECTED、EXPIRED 彼此互斥。 | `take, close, assertion` | `give_up_pack.py::validate_terminal_lifecycle` · `test_domain_pack.py::test_gu2r_03_close_expiry_retains_earlier_assertion_and_flags_conflict` | 删掉 20:31 的 EXPIRED 读回，即使保留收市操作记录，也只剩 09:00 的 PENDING 断言差异，G1 终态未知。 | PENDING_INDEPENDENT_REVIEW |
| `GU2R-04` (v0.2.0) | `MCS_LAB+SYNTH-GU-EXT` | 必须先以稳定身份键与显式映射唯一绑定结果行（MCS 原地替换 rev N→N+1，或 SYNTH-GU-EXT 显式声明的申请/修订/新交易号映射）；禁止拿正在检验的数量、账户或价格作唯一匹配键。 | `take, result_query` | `give_up_pack.py::validate_result_row_binding` · `test_domain_pack.py::test_gu2r_04_result_row_identity_and_revision_binding` | 删掉结果行中的来源/请求映射后，保留该行局部字段读数，但撤回对 G1 的唯一归属与基于该绑定的差值结论。 | PENDING_INDEPENDENT_REVIEW |
| `GU2R-05` (v0.2.0) | `MCS_LAB+SYNTH-GU-EXT` | 仅在目标结果行已唯一绑定、字段口径与单位明确兼容时，逐项核对账户、合约、方向、数量与价格，并用精确 Decimal 计算实际减预期；零值与缺失必须严格区分。 | `result_query, assertion` | `give_up_pack.py::validate_field_comparison` · `test_domain_pack.py::test_gu2r_05_exact_field_comparison_and_unit_compatibility` | 将结果行数量由 7 改回 6（及对应断言同步为 6），差异由 +1 手变为相符；删掉单位则差值计算中止并报 incompatible_unit。 | PENDING_INDEPENDENT_REVIEW |
| `GU2R-06` (v0.2.0) | `MCS_LAB+SYNTH-GU-EXT` | 分别保存测试预期、预期构造来源、独立结果读回与断言实际值；同一查询派生的断言不重复计证；仅存断言时限定为测试记录；实测与适用合同一致而预期不同时须指出预期错配，不得归罪系统。 | `result_query, assertion` | `give_up_pack.py::validate_expectation_and_evidence_roles` · `test_domain_pack.py::test_gu2r_06_expectation_mismatch_and_assertion_only_boundary` | 删掉 10:10 独立查询只留 10:11 断言后，独立读回结论撤回并降级为 assertion_only 测试记录。 | PENDING_INDEPENDENT_REVIEW |
| `GU2R-07` (v0.2.0) | `MCS_LAB+SYNTH-GU-EXT` | 预留只减少可用量，结果行只反映该笔合约记录；全账户持仓必须另查同一账户、合约、方向、单位、口径与观察时点的独立持仓读回，且其他交易也可能改变持仓。 | `give, result_query` | `give_up_pack.py::validate_holding_vs_result_boundary` · `test_domain_pack.py::test_gu2r_07_result_row_and_available_lots_cannot_prove_holding` | 删掉独立持仓读回后，仅保留结果行/预留观察，全账户持仓实际值与差额均退回未知。 | PENDING_INDEPENDENT_REVIEW |
| `GU2R-08` (v0.2.0) | `MCS_LAB+SYNTH-GU-EXT` | 接收成功与结果字段不符可以同时成立；可见日志只能定位首次可见差异并提出补查方向，不能确认异常发生步骤或系统根因。业务日与合约到期日、事件时刻与观察时刻、计划/否定与已完成事实必须严格分离。 | `novation, give, take, close, result_query, assertion` | `give_up_pack.py::validate_causal_and_clock_boundaries` · `test_domain_pack.py::test_gu2r_08_first_visible_discrepancy_clock_and_causal_boundary` | 将读取覆盖由 complete 改为 denied，或将观察角色由 readback 改为 plan，对应完成判断立即撤回并报阻断原因。 | PENDING_INDEPENDENT_REVIEW |

## 5　第一层：业务含义层（`business_meanings`）

| 编号 | 术语键 | 主题 | 适用范围 | 业务含义 | 严格边界（禁止外推） |
| --- | --- | --- | --- | --- | --- |
| `BM-01` | `whole_leg_transfer` | 整腿转出与拆分前置 | `MCS_LAB` | 在固定修订 3e7fe9f 的 MCS_LAB 中，give 操作以一整条有效开仓腿（ACTIVE 且 flag=OPEN）为单位提交预留和转出，不支持在单次 give 命令中直接转出部分张数；若需部分转出，必须先经 split 消耗父腿（置为 SPLIT）并生成明确子腿（如 TRADE:B:1），再对整条子腿发起 give。接收确认（take accept=True）在原地通过 replace 变更该腿归属并递增 revision（默认 1→2），发出 LEG_REPLACED 与 GIVE_RECEIPT，不生成新交易号，也不改动原腿张数、价格或合约。 | 仅适用于 MCS_LAB 3e7fe9f。不得假定模拟系统原生支持任意部分转出或必然生成新交易号，也不得外推至交易所/公司现场 Give-Up 机制。 |
| `BM-02` | `request_submission_and_acknowledgement` | 请求提交与系统受理 | `MCS_LAB` | 提交 Give-Up 请求并获系统受理（如 accepted for processing 或 GIVE_REQUEST）仅表示系统接下了该笔申请并预留对应整条活跃开仓腿；在接收方作出明确接受决定前，成交腿归属仍留原方。只有见到针对该请求号的显式状态记录，才可报告其处于 PENDING。 | 孤立的 accepted 词句、HTTP 200 成功码、测试步骤名或测试预期均不证明系统受理，更不能据此推定接收方已接受、状态枚举或实仓已变动。 |
| `BM-03` | `receiver_decision` | 接收方决定（接受与拒绝） | `MCS_LAB` | take 请求命令仅表达接收方发起了一次决定尝试；只有可唯一归属到该申请的独立决定回执（GIVE_RECEIPT 或明确标明请求号、接收方与决定的回执）才能证明 ACCEPTED 或 REJECTED 已发生。状态快照只证明在 observed_at 读到该终态，不能还原接收方点击或系统生效的精确时刻。拒绝保留原方归属，且与过期语义不同。 | MCS 固定版发出的 GIVE_RECEIPT 业务字段仅含 request 与 status，不含 receiver；短回执仅在同原次、同运行内唯一对应一笔兼容登记申请时才可继承参与方与成交腿上下文。 |
| `BM-04` | `close_expiry_and_terminal_exclusivity` | 收市过期与终态互斥 | `MCS_LAB` | 未在收市前获答复的 PENDING 转出申请在 on_close 时释放预留、状态置为 EXPIRED 并发出 GIVE_EXPIRED，成交腿归属保留原方。早先时刻观察到的 PENDING（及当时断言失败）与收市后观察到的 EXPIRED 可以同时成立。同一申请生命周期内，ACCEPTED、REJECTED、EXPIRED 三者互斥；若同号申请同时出现两种不同终态，构成明确冲突，须并列保留各自引文并暂停终态判定。 | 仅见到收市日志、未见接收回执或其他申请过期，不能推断本笔已过期；不得按时间先后覆盖互斥终态，也不得推导 IF 的固定截止钟点或接收方动机。 |
| `BM-05` | `result_row_vs_position_holding` | 结果行观察与账户持仓区分 | `MCS_LAB+SYNTH-GU-EXT` | Give-Up 接收后查询到的单条结果交易/成交腿行（无论是 MCS 原地替换后的 rev 2 腿，还是 SYNTH-GU-EXT 扩展结果行）反映的是该笔转出产生或更新的合约行属性；账户持仓（分向毛仓 gross 的 long/short 或带符号净仓 positions）反映的是账户在某系列上的汇总持仓。预留（reserved）只减少可用量（available），不改变实际持仓。 | 单条结果行读回、ACCEPTED 终态、预留量或剩余可用张数均不能替代独立账户持仓读回；即便持仓数值变化与转出张数吻合，也不能证明账户内无其他成交或净仓变动。 |
| `BM-06` | `expectation_vs_readback_vs_assertion` | 预期来源、独立读回与测试断言三分 | `MCS_LAB+SYNTH-GU-EXT` | 调查中必须严格区分三类证据角色：（1）测试预期及其构造来源（如取自被选原腿 6 手，或测试侧写错的预期 5 手）；（2）独立结果查询读回（系统返回的实际结果行与字段值）；（3）测试断言文本（测试对预期与实际值的比对记录）。同一结果查询派生的断言不是第二份独立证据；当结果读回与适用合同一致而测试预期不符时，属于预期与合同不一致而非系统错误。 | 删除独立结果查询、仅保留断言文本时，只能陈述测试断言记录到的数值，禁止伪造独立查询读回；预期错配时禁止直接归罪清算系统。 |
| `BM-07` | `first_visible_discrepancy_vs_root_cause` | 首次可见差异与系统根因分离 | `MCS_LAB+SYNTH-GU-EXT` | 接收回执成功（ACCEPTED）与目标结果行字段不符（如预期 6 手、实测 7 手）可以同时成立。基于原次授权测试日志，分析器最多能够确立首次可见差异的位置（哪一条结果行、哪一个字段、在哪一观察环节首次暴露、精确差值多少）并给出有区分度的补查建议，而不能确认异常是在哪一个内部步骤产生、是否波及全账户持仓或系统根因。 | 绝不允许将首次观察到差异的查询或断言时刻偷换为故障发生时刻，也不允许基于日志现象下达确定性系统根因结论。 |
| `BM-08` | `synthetic_extended_contract_boundary` | 合成扩展合同适用边界（SYNTH-GU-EXT） | `SYNTHETIC_EXTENDED_CONTRACT` | 当开发或评测场景为了考察结果行定位与字段核对能力，在日志中显式呈现新结果交易号、显式修订链（如 rev 1→rev 2）、故意注入的数量/字段异常（如 6→7）或故意写错的测试预期时，这些扩展语义隶属于单独标注的合成合同 SYNTH-GU-EXT，仅在该运行日志明确给出对应字段与映射依据时适用。 | SYNTH-GU-EXT 绝不改写 MCS_LAB 3e7fe9f 原生语义，也绝不代表任何交易所或生产系统规则。若日志缺失 SYNTH-GU-EXT 所需的显式映射或修订依据，必须退回局部观察并保留缺口。 |

## 6　第二层：功能映射层（`functional_mappings`）

### 6.1　动作与字段路径映射（`actions`）

| 业务动作 | MCS 命令/接口 | 契约事件类 | 发出事件 | 核心字段路径 | 效果说明 |
| --- | --- | --- | --- | --- | --- |
| `novation` | `trade` | `novation` | `MATCH_CAPTURED`, `REGISTERED`, `REGISTRATION_EFFECTIVE`, `MOVEMENT` | `trades.<trade_id>`, `legs.<trade_id>:B`, `legs.<trade_id>:S` | 生成原成交与买/卖两条清算腿（sign=+1/-1），初始无显式 revision 键（隐含第 1 版）。 |
| `split` | `split` | `selection` | `ADJUSTMENT_WINDOW`, `SPLIT` | `legs.<parent_leg>.status=SPLIT`, `legs.<parent_leg>:1..N` | 仅支持 OPEN 活跃腿拆分；父腿置为 SPLIT，子腿继承属性且张数之和等于父腿；MCS 部分转出须先执行 split。 |
| `give` | `give` | `request` | `ADJUSTMENT_WINDOW`, `GIVE_REQUEST` | `gives.<request>`, `legs.<leg>.reserved=<request>` | 预留整条活跃 OPEN 腿，登记 request/leg/to/sender/status='PENDING'/day；不移动 positions 或 gross。 |
| `take` | `take` | `decision` | `ADJUSTMENT_WINDOW`, `LEG_REPLACED`, `MOVEMENT`, `GIVE_RECEIPT` | `gives.<request>.status`, `legs.<leg>.account`, `legs.<leg>.revision`, `replacements[]` | 仅受理 PENDING；释放 reserved；accept=True 时原地 replace 变更 account 并递增 revision（1→2）；发出仅含 request 与 status 的 GIVE_RECEIPT。 |
| `close` | `close` | `expiry` | `GIVE_EXPIRED` | `gives.<request>.status=EXPIRED`, `legs.<leg>.reserved(deleted)` | 释放所有 PENDING 转出腿的 reserved，写入 EXPIRED 并发出仅含 request 业务字段的 GIVE_EXPIRED。 |
| `result_query` | `read_trade_chain / read_movements` | `readback` | （无） | `read_trade_chain.{trades,legs,gives,replacements}`, `read_movements.{movements}`, `SYNTH-GU-EXT.result_rows[]` | 只读获取目标结果行（及映射、修订、字段值）或账户持仓读回，携带显式 observed_at 与 coverage。 |
| `assertion` | `test_assertion` | `assertion` | （无） | `read_test_build.{expected,expected_origin,actual,assertion}` | 测试侧记录预期、预期来源与实际断言值；由同一 result_query 派生时不计作第二份独立读回。 |

### 6.2　身份键与受测字段（`identity_keys`）

| 键名 | 分类 | 可作受测绑定键 | MCS 路径 | 扩展合成路径 | 类型 | 规则说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `trade` | `stable_identity` | 是 | `trades.<id>.trade / legs.<lid>.trade` | `trade / result_trade` | `string` | 固定版 MCS 的 take 原地替换原腿，不产生新 trade ID；新结果交易号仅在 SYNTH-GU-EXT 显式映射下允许。 |
| `leg` | `stable_identity` | 是 | `legs.<lid>.id (TRADEID:B, TRADEID:S, TRADEID:B:1)` | `leg (L/R 或 TRADE/L)` | `string` | 稳定成交腿键；与 trade 及 revision 共同定位具体腿版本。 |
| `revision` | `version_identity` | 是 | `legs.<lid>.revision (初始缺省隐含 1，首次 replace 写入 2)` | `rev / revision (显式 1→2 映射链)` | `positive_integer_string` | 区分更替前原腿与替换后结果腿；回执指向修订 2 而读回仅有未关联修订 3 时不得绑定。 |
| `request` | `stable_identity` | 是 | `gives.<k>.request / GIVE_REQUEST.request / GIVE_RECEIPT.request / GIVE_EXPIRED.request` | `request (如 G1、K7)` | `string` | 同一运行内唯一关联申请、受理、回执、过期与结果映射的核心键；同号冲突时禁止按邻近挑选。 |
| `sender` | `party_identity` | 是 | `gives.<k>.sender / LEG_REPLACED.before` | `from / sender` | `string` | 转出方账户；与申请记录和腿原归属相容校验。 |
| `receiver` | `party_identity` | 是 | `gives.<k>.to / LEG_REPLACED.after (注意：GIVE_RECEIPT 业务字段不含 receiver)` | `to / receiver` | `string` | 接收方账户；不可用同接收方替代请求号去匹配不同申请。 |
| `account` | `tested_attribute` | **否（严禁作唯一匹配键）** | `legs.<lid>.account / movements[].account` | `result_row.account` | `string` | 结果行归属账户；作为受测目标字段时严禁当作唯一匹配键强行过滤结果行。 |
| `series` | `instrument_attribute` | **否（严禁作唯一匹配键）** | `legs.<lid>.series / trades.<id>.series` | `series (如 SIM-IF)` | `string` | 合约系列标识；用于相容性核验与字段比对，单靠 series 不足以在多腿/多申请中唯一绑定行。 |
| `side` | `tested_attribute` | **否（严禁作唯一匹配键）** | `legs.<lid>.sign (+1=BUY/long, -1=SELL/short) & flag (OPEN/CLOSE)` | `side (BUY/SELL)` | `enum_string` | 买卖方向；受测字段，禁止作为唯一匹配键。 |
| `lots` | `tested_numeric_attribute` | **否（严禁作唯一匹配键）** | `legs.<lid>.lots (int>0) / gross.<acct>.<series>.{long,short} / positions.<acct>.<series>` | `lots (精确 Decimal，带单位 lot/lots/手/张)` | `decimal_with_unit` | 严禁拿正在核验的数量作唯一匹配键；计算实际减预期须先唯一绑定并核验单位与口径兼容，使用 Decimal，0 与缺失严格分开。 |
| `price` | `tested_numeric_attribute` | **否（严禁作唯一匹配键）** | `legs.<lid>.price (十进制字符串) / movements[].price` | `price (精确 Decimal，带单位 points/点/币种)` | `decimal_with_unit` | 成交价格；使用精确 Decimal 字符串，单位或币种不兼容时停止差值计算。 |
| `business_date` | `clock_date` | 是 | `state.day / legs.<lid>.day / gives.<k>.day / event.day (HKT YYYY-MM-DD)` | `business_date (如 2026-09-11)` | `iso_date` | 业务日/清算日；必须与合约到期日 expiry_date 严格区分，跨日不自动串联。 |
| `expiry_date` | `instrument_metadata_date` | **否（严禁作唯一匹配键）** | `series.<sid>.expiry (YYYY-MM-DD)` | `expiry_date (如 2026-10-29)` | `iso_date` | 合约系列到期日；严禁与业务日或 Give-Up 收市过期时刻混淆。 |

### 6.3　来源角色（`source_roles`）与时钟语义（`clocks`）

| 来源角色 | 语义边界 |
| --- | --- |
| `request` | 调用方发出的操作请求（如 give 或 take 指令），只证明尝试，不证明系统受理或对方决定生效。 |
| `acknowledgement` | 系统受理提交请求的响应（如 accepted for processing / GIVE_REQUEST），只证明登记与预留，不证明接收方决定。 |
| `decision` | 接收方决定回执（GIVE_RECEIPT 或明确标明请求与接收方的决定回报），在唯一绑定后证明 ACCEPTED 或 REJECTED。 |
| `readback` | 独立结果查询或状态/持仓读回（带明确查询范围、覆盖状态与 observed_at），反映观察时刻的系统返回值。 |
| `assertion` | 测试框架的比对断言记录（含预期与断言实际值）；若派生自同一 readback 不得重复计证，缺 readback 时仅限作测试记录。 |
| `expected_origin` | 测试预期值的构造依据（如取自原腿 T17/L rev 1 的 6 手），与测试预期本身和独立读回分别保存。 |
| `rule_derived` | 仅在适用 LAB 合同与输入齐全时按确定性规则推导出的参考值，不得替代独立读回。 |
| `plan` | 测试计划、意图或待执行步骤描述；可用于识别意图，绝不可当作已完成事件或结果读回。 |
| `counterevidence` | 否定陈述、互斥终态或冲突读回；必须先独立核验，验证成立后撤回受影响结论并保留原文。 |

| 时钟字段 | 时区 | 格式 | 约束 |
| --- | --- | --- | --- |
| `business_date` | HKT (Asia/Hong_Kong) | `YYYY-MM-DD` | 显式业务日；同运行内核对一致性，跨日不自动关联，绝不与合约到期日 expiry_date 混同。 |
| `expiry_date` | HKT (Asia/Hong_Kong) | `YYYY-MM-DD` | 合约系列到期日元数据；不是业务日，也不是 Give-Up 收市过期时间。 |
| `event_time` | HKT (Asia/Hong_Kong) | `HH:MM or HH:MM:SS` | 事件发生或模拟收件时刻（command at / event_at）；同秒不能定序，也不能充当对象匹配键。 |
| `observed_at` | HKT or UTC ISO-8601 | `HH:MM / HH:MM:SS / ISO-8601` | 查询读回或断言观察时刻；与事件生效时刻分开，用于区分早先 PENDING 与较晚 EXPIRED。 |
| `ingested_at` | UTC ISO-8601 | `ISO-8601` | ReportPortal 日志摄取时间；仅用于审计与原次截止核对，不得替代业务事件时刻。 |

### 6.4　允许的关联边（`link_relations`）

| 关系边 | 起点事件 | 终点事件 | 必备键 | 可选键 | 核验条件 |
| --- | --- | --- | --- | --- | --- |
| `selected_leg` | `novation` | `selection` | `trade`, `leg` | `revision`, `series`, `account` | 将转出前选中的整条活跃腿（或拆分后子腿）唯一绑定至更替产生的腿记录。 |
| `request_for_leg` | `selection` | `request` | `request`, `leg`, `sender`, `receiver` | `trade`, `revision`, `business_date` | 将 Give-Up 请求号唯一绑定到被选整腿及买卖/转出接收双方。 |
| `receipt_for_request` | `request` | `decision` | `request` | `leg`, `series`, `sender`, `receiver`, `business_date` | 按同原次、同运行内唯一 request ID 绑定回执或过期事件，所有已知上下文须相容。 |
| `result_for_request` | `request` | `readback` | `request` | `trade`, `leg`, `revision` | 需要结果查询显式声明与该申请的对应关系；严禁凭数量、账户或邻近行序猜测。 |
| `result_revision_of` | `selection` | `readback` | `trade`, `leg`, `revision` | `request` | 确立来源腿版本与结果腿版本的演化链（MCS 原地 rev N→N+1，或 SYNTH-GU-EXT 显式映射）；跳版未关联（如回执 rev 2、读回未关联 rev 3）禁止绑定。 |
| `expectation_from_leg` | `selection` | `assertion` | `trade`, `leg` | `revision`, `lots`, `price` | 记录测试预期值来源于哪一条原腿或规则，以区分预期错误与结果错误。 |
| `assertion_for_result` | `readback` | `assertion` | `trade`, `leg` | `revision`, `request` | 显式标记测试断言派生自哪次结果查询，防止单次查询被重复计为两份独立证据。 |
| `assertion_for_request` | `request` | `assertion` | `request` | `observed_at` | 将针对申请状态的断言（如 09:00 预期 ACCEPTED 实测 PENDING）绑定至请求号，同时保留后续终态读回。 |

### 6.5　独立合成扩展合同：`SYNTH-GU-EXT`（`SYNTHETIC_EXTENDED_CONTRACT` · v0.2.0）

- **不代表原生 MCS**：`never_implies_native_mcs = true`
- **适用前提**：仅在授权原次日志显式呈现扩展结果行映射、显式修订号、注入字段异常或构造的错误预期时适用；禁止据此推断 MCS 3e7fe9f 原生实现或交易所现场规则。
- **与 MCS 3e7fe9f 原生差异**：固定版 MCS 3e7fe9f 的 take/replace 原地更新原腿（递增 revision、仅改 account/flag/source），不发放新 trade ID，不支持不经 split 的部分转出，也不会改动 lots/price/series。

| 扩展条款 | 场景描述 | 强制前置条件 |
| --- | --- | --- |
| `new_result_trade_id` | 结果查询返回与原交易号不同的新结果交易号（如 T17 → T17R）。 | 日志必须显式给出由请求号（如 G1）或来源腿（如 T17/L）指向该新结果交易号的唯一映射；缺映射时仅保留局部读数，禁止绑定。 |
| `explicit_revision_chain` | 更替日志显式打印 rev 1，结果查询显式打印来源 rev 1 → 结果 rev 2 等修订映射链。 | 来源与结果修订映射须在同原次日志中明示；若回执对应 rev 2 而读回仅见未关联的 rev 3，必须暂停唯一绑定并列出候选。 |
| `injected_field_anomaly` | 在接收方 ACCEPTED 保持不变的前提下，结果行出现注入的字段不符（如 lots 6→7，或 account/series/side/price 偏差）。 | 必须经稳定身份键唯一绑定结果行，且数值字段单位与口径兼容后，才用精确 Decimal 计算 actual - expected；仅可报告首次可见差异，不可归因到内部故障步骤。 |
| `wrong_test_expectation` | 结果行读回与适用独立合同/原腿一致（如均为 6 手），但测试预期断言了另一数值（如 5 手）。 | 须同时具备独立结果读回、适用合同/原腿依据及测试预期记录；须标记为 expectation_mismatch 并建议复核测试预期与合同适用性，禁止直接归罪系统。 |

## 7　第三层：可执行核验合同逐条审阅（`GU2R-01` 至 `GU2R-08`）

### GU2R-01　提交转出获受理后，哪条腿被选中并预留，成交归属变了吗？

**在 MCS_LAB 中，give 只对整条有效开仓腿（或经 split 产生的子腿）生效；受理响应只表明系统接下了申请并预留该腿，接收方确认前归属仍在原方。只有明确状态记录才可报告 PENDING。**

整腿转出 Whole-Leg Give-Up · 拆分 split · 受理 accepted for processing · 待处理 PENDING

| 核对项 | 内容 |
| --- | --- |
| 版本与适用范围 | `v0.2.0` · 范围 `MCS_LAB` · 合同 `MCS_LAB` · 产品 `IF` · 操作 `trade_give_up` · 对象 `trade_give_up_request` |
| 触发事件 | `novation, selection, request, acknowledgement` |
| 关联第一层业务含义 | `BM-01`（整腿转出与拆分前置）、`BM-02`（请求提交与系统受理） |
| 关联第二层功能映射 | `novation`（trade）、`split`（split）、`give`（give） |
| 必要证据 | 须在同一授权原次内查明被选腿及请求号；受理须有指明该请求与受理动作的响应（如 accepted for processing / GIVE_REQUEST）；发布 PENDING 还须有针对该请求号的显式状态记录。 |
| 允许结论 | 报告该请求号已被系统受理并关联到指定整条开仓腿（或已拆分活动子腿）；存在显式状态记录时，分别报告该请求处于 PENDING，归属仍在原方。 |
| 禁止推断 | 禁止将孤立的 accepted、HTTP 成功码、步骤标题或测试预期解释为受理或接收确认；禁止由受理响应直接推出接收方已决定、状态必为 PENDING 或账户持仓已变更；禁止在未见 split 记录时假设 MCS 支持直接部分转出。 |
| 冲突处理 | 同号申请的成交腿、转出方或接收方相互冲突时，并列保留各条观察并暂停关联。 |
| 补查建议 | 缺显式状态时补查该请求号的当前状态记录；缺拆分依据时核对父腿是否先经 split。 |
| 正例 | 选中 T17/L（OPEN、ACTIVE、6 手），发起 G1 给 B，响应为 G1 accepted for processing，另见 G1 status=PENDING。可分别报告 G1 已受理并处于 PENDING，归属仍在 A。 |
| 反例 | 日志仅写 accepted，未指明操作主体与请求号；或试图在未 split 下直接对 10 手整腿申报部分转出 4 手。均不得确立受理或有效转出。 |
| 删证/单变效应 | 删掉显式 status=PENDING 记录后，只保留 G1 提交获受理，不再报告 PENDING 状态。 |
| 校验函数与回归 | `src/rp_analyzer_agent/domains/clearing/give_up_pack.py::validate_request_acknowledgement` · `test/rp_analyzer_quality/m32r/test_domain_pack.py::test_gu2r_01_request_acknowledgement_and_whole_leg_selection` |
| 作者状态与摘要 | `DomainAuthor32R` · `DRAFT` · 规则包 SHA-256 `4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5` |

**独立审阅状态**：`PENDING_INDEPENDENT_REVIEW`（等待独立 Domain Reviewer 对照固定来源逐项独审、构造反例并另行签署 `give_up_review.py`；作者不得代签。）

**来源证据（固定提交 `3e7fe9f`）**：

- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L24](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L24)　register_trade 在同一事务提交替代关系、原交易失效标识、有效合约、持仓变动及审计；每条腿记录原交易 ID、账户、系列、数量、方向及生效区间。
- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L31](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L31)　split_trade 保留原腿与各子腿，继承价格与基本属性，原腿不可再次计仓；子腿数量之和须等于原腿，锁定待确认部分以避免重复占用。
- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L32](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L32)　give_up_trade 提交后保持原方持有，接收方确认且条件成立时变更归属；拒绝或到期未确认保留原方；并发或重复确认只能产生一个终态。
- 模拟契约 [B.md#L4](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L4)　trade 命令返回成交记录，并生成 TRADEID:B 与 TRADEID:S 两条清算成交腿。
- 模拟契约 [B.md#L5](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L5)　split(leg, parts=...) 生成 TRADEID:B:1、TRADEID:B:2 子腿；give(leg, to, request) 预留整条有效成交腿；take(request, accept=true/false) 提交接受或拒绝决定；未获答复的申请收市过期。
- 模拟契约 [B.md#L15-L17](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L15-L17)　状态语义表区分 Trade（PENDING/EFFECTIVE/NEXT_DAY/REJECTED/CANCELLED）、Party leg（PENDING/ACTIVE/SPLIT/COMBINED/CANCELLED）与 Give-Up（PENDING 伴预留量 / ACCEPTED / REJECTED / EXPIRED）。
- 字段映射 [positions.py#L327-L358](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L327-L358)　novate 生成 TRADEID:B（sign=1）与 TRADEID:S（sign=-1）两条腿，初始字典不含显式 revision 键，仅在首次 replace 时由默认 1 递增为 2。
- 字段映射 [positions.py#L571-L585](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L571-L585)　split 仅支持 OPEN 腿拆分，将父腿置为 SPLIT，按 1 起始序号生成子腿并发出 SPLIT；固定版 MCS 不支持不经 split 的直接部分转出。
- 字段映射 [positions.py#L588-L607](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L588-L607)　give 仅接受整条 OPEN 活跃腿，校验 to!=sender、整腿可用量与请求号唯一，写入 leg['reserved']=request 并发出含 request/leg/to/sender/status='PENDING'/day 的 GIVE_REQUEST。

### GU2R-02　接收方作出了接受还是拒绝决定，该回执唯一属于哪笔申请？

**take 指令仅表示尝试；匹配的决定回执才能证明接收方已接受或拒绝。状态快照只证明读回时点见到该终态，不能还原接收方操作时刻。**

接收 Take-Up · 接收回执 GIVE_RECEIPT · 接受 ACCEPTED · 拒绝 REJECTED

| 核对项 | 内容 |
| --- | --- |
| 版本与适用范围 | `v0.2.0` · 范围 `MCS_LAB` · 合同 `MCS_LAB` · 产品 `IF` · 操作 `trade_give_up` · 对象 `trade_give_up_decision` |
| 触发事件 | `decision` |
| 关联第一层业务含义 | `BM-03`（接收方决定（接受与拒绝）） |
| 关联第二层功能映射 | `give`（give）、`take`（take） |
| 必要证据 | 在同一授权原次与运行内按唯一 request ID 匹配回执，且已知的 leg、series、sender、receiver 与 business_date 均相容。MCS 的短回执 GIVE_RECEIPT 仅含 request 与 status，须依唯一兼容申请继承接收方上下文。 |
| 允许结论 | 唯一绑定兼容申请及决定回执后，报告该申请由对应接收方 ACCEPTED 或 REJECTED；仅有终态快照时，报告在 observed_at 读到该终态并注明精确操作时刻未知。 |
| 禁止推断 | 禁止将 take 请求命令本身当作决定已经生效；禁止拿同一接收方其他申请（如 G2）的回执、相近时间戳或事件序列号补足目标申请（如 G1）；禁止在同号存在多条不兼容登记或接收方冲突时择一绑定。 |
| 冲突处理 | 接收方、成交腿或系列与申请登记不符时拒绝绑定并保留局部回执；若与另一终态并存，转入 GU2R-03 终态冲突处理。 |
| 补查建议 | 缺匹配回执时补查该请求号对应的独立 GIVE_RECEIPT 或接收方决定响应。 |
| 正例 | G1 唯一登记由 A 转给 B，收到短回执 GIVE_RECEIPT request=G1 status=ACCEPTED（或显式接收方 B 接受 G1）。可报告 G1 已获 B 接受。 |
| 反例 | 仅见 take G1 accept=true 请求指令无回执；或收到接收方 B 对 G2 的 ACCEPTED 回执。均不能证明 G1 已被接受。 |
| 删证/单变效应 | 将回执中的请求号由 G1 改为 G2，即使接收方仍是 B，G1 的接收决定立即退回未知，G2 的回执不污染 G1。 |
| 校验函数与回归 | `src/rp_analyzer_agent/domains/clearing/give_up_pack.py::validate_receiver_decision` · `test/rp_analyzer_quality/m32r/test_domain_pack.py::test_gu2r_02_receiver_decision_and_short_receipt_binding` |
| 作者状态与摘要 | `DomainAuthor32R` · `DRAFT` · 规则包 SHA-256 `4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5` |

**独立审阅状态**：`PENDING_INDEPENDENT_REVIEW`（等待独立 Domain Reviewer 对照固定来源逐项独审、构造反例并另行签署 `give_up_review.py`；作者不得代签。）

**来源证据（固定提交 `3e7fe9f`）**：

- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L32](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L32)　give_up_trade 提交后保持原方持有，接收方确认且条件成立时变更归属；拒绝或到期未确认保留原方；并发或重复确认只能产生一个终态。
- 模拟契约 [B.md#L5](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L5)　split(leg, parts=...) 生成 TRADEID:B:1、TRADEID:B:2 子腿；give(leg, to, request) 预留整条有效成交腿；take(request, accept=true/false) 提交接受或拒绝决定；未获答复的申请收市过期。
- 模拟契约 [B.md#L15-L17](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L15-L17)　状态语义表区分 Trade（PENDING/EFFECTIVE/NEXT_DAY/REJECTED/CANCELLED）、Party leg（PENDING/ACTIVE/SPLIT/COMBINED/CANCELLED）与 Give-Up（PENDING 伴预留量 / ACCEPTED / REJECTED / EXPIRED）。
- 字段映射 [positions.py#L588-L607](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L588-L607)　give 仅接受整条 OPEN 活跃腿，校验 to!=sender、整腿可用量与请求号唯一，写入 leg['reserved']=request 并发出含 request/leg/to/sender/status='PENDING'/day 的 GIVE_REQUEST。
- 字段映射 [positions.py#L610-L622](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L610-L622)　take 仅受理 PENDING 请求，释放 reserved 后在 accept=True 时调用 replace 变更归属并递增 revision；发出 GIVE_RECEIPT 时业务字段仅为 request 与 status，不含 receiver。
- 字段映射 [common.py#L9-L23](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/common.py#L9-L23)　emit 自动附加 id、day、key、kind、event_at、seq、rule 等公共字段；事件时间或序列号不能替代接收方身份。

### GU2R-03　收市后读到过期，早先待处理断言还成立吗？出现互斥终态如何处理？

**早先待处理断言失败与收市后读到过期可以同时成立；过期说明申请未经接受而结束且归属留原方。同一申请的 ACCEPTED、REJECTED、EXPIRED 彼此互斥。**

收市 close · 过期 EXPIRED · 终态互斥 terminal exclusivity · 观察时点 observed_at

| 核对项 | 内容 |
| --- | --- |
| 版本与适用范围 | `v0.2.0` · 范围 `MCS_LAB` · 合同 `MCS_LAB` · 产品 `IF` · 操作 `trade_give_up` · 对象 `trade_give_up_lifecycle` |
| 触发事件 | `decision, expiry, assertion` |
| 关联第一层业务含义 | `BM-04`（收市过期与终态互斥） |
| 关联第二层功能映射 | `take`（take）、`close`（close）、`assertion`（test_assertion） |
| 必要证据 | 须有该请求号明确的 GIVE_EXPIRED 事件或 EXPIRED 独立读回；同时保留早先观察时刻的 PENDING 断言记录，观察时刻与事件时刻分开。 |
| 允许结论 | 同时报告早先观察时点的预期/实际差异（如 09:00 预期 ACCEPTED、实测 PENDING）与较晚收市后的 EXPIRED 终态；已确认 EXPIRED 后，说明无需继续等待接收方决定。 |
| 禁止推断 | 禁止仅因存在收市事件、未见回执或另一笔申请过期就倒填或推定本笔已过期；禁止用较晚时间覆盖较早互斥终态（如同时存在 ACCEPTED 与 EXPIRED 时选择后出现者）；禁止推导 IF 的固定截止钟点或猜测接收方为何未答复。 |
| 冲突处理 | 同一请求生命周期内观测到两种或以上不同终态（如 ACCEPTED 与 EXPIRED）时，标记 TERMINAL_CONFLICT，并列保留全部原始引文，不选定唯一终态。 |
| 补查建议 | 终态冲突时核对同一请求号的权威回执与收市过期审计链；删去收市读回后补查该请求的终态记录。 |
| 正例 | 09:00 断言 G1 预期 ACCEPTED、实测 PENDING；20:31 读到 GIVE_EXPIRED G1。保留 09:00 差异并单列 20:31 过期。 |
| 反例 | 同一原次中 G1 既有 ACCEPTED 回执又有 EXPIRED 读回，构成互斥终态冲突，不得判定单一终态。 |
| 删证/单变效应 | 删掉 20:31 的 EXPIRED 读回，即使保留收市操作记录，也只剩 09:00 的 PENDING 断言差异，G1 终态未知。 |
| 校验函数与回归 | `src/rp_analyzer_agent/domains/clearing/give_up_pack.py::validate_terminal_lifecycle` · `test/rp_analyzer_quality/m32r/test_domain_pack.py::test_gu2r_03_close_expiry_retains_earlier_assertion_and_flags_conflict` |
| 作者状态与摘要 | `DomainAuthor32R` · `DRAFT` · 规则包 SHA-256 `4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5` |

**独立审阅状态**：`PENDING_INDEPENDENT_REVIEW`（等待独立 Domain Reviewer 对照固定来源逐项独审、构造反例并另行签署 `give_up_review.py`；作者不得代签。）

**来源证据（固定提交 `3e7fe9f`）**：

- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L32](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L32)　give_up_trade 提交后保持原方持有，接收方确认且条件成立时变更归属；拒绝或到期未确认保留原方；并发或重复确认只能产生一个终态。
- 模拟契约 [B.md#L15-L17](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L15-L17)　状态语义表区分 Trade（PENDING/EFFECTIVE/NEXT_DAY/REJECTED/CANCELLED）、Party leg（PENDING/ACTIVE/SPLIT/COMBINED/CANCELLED）与 Give-Up（PENDING 伴预留量 / ACCEPTED / REJECTED / EXPIRED）。
- 模拟契约 [B.md#L24](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L24)　LAB 截止时间默认香港时间（HKT）且含边界；命令显式 at 为模拟收件时刻，否则使用运行当前时钟。
- 字段映射 [positions.py#L610-L622](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L610-L622)　take 仅受理 PENDING 请求，释放 reserved 后在 accept=True 时调用 replace 变更归属并递增 revision；发出 GIVE_RECEIPT 时业务字段仅为 request 与 status，不含 receiver。
- 字段映射 [positions.py#L821-L825](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L821-L825)　on_close 释放所有 PENDING 转出腿的 reserved，状态置为 EXPIRED 并发出仅含 request 业务字段的 GIVE_EXPIRED。
- 字段映射 [common.py#L9-L23](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/common.py#L9-L23)　emit 自动附加 id、day、key、kind、event_at、seq、rule 等公共字段；事件时间或序列号不能替代接收方身份。
- 只读契约 [kit/contracts/READ_MODEL.md#L49-L51](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/contracts/READ_MODEL.md#L49-L51)　每次读取区分 event_at 与 observed_at 及覆盖状态（complete/empty/partial/denied/timeout/unavailable/invalid）；同底表不重复计作两份独立证据，区分请求、候选与实际值。

### GU2R-04　结果查询返回的行，能否唯一归属到目标申请与来源成交腿？

**必须先以稳定身份键与显式映射唯一绑定结果行（MCS 原地替换 rev N→N+1，或 SYNTH-GU-EXT 显式声明的申请/修订/新交易号映射）；禁止拿正在检验的数量、账户或价格作唯一匹配键。**

稳定身份键 stable identity key · 修订链 revision chain · 候选歧义 ambiguous target · SYNTH-GU-EXT

| 核对项 | 内容 |
| --- | --- |
| 版本与适用范围 | `v0.2.0` · 范围 `MCS_LAB+SYNTH-GU-EXT` · 合同 `MCS_LAB+SYNTH-GU-EXT` · 产品 `IF` · 操作 `trade_give_up` · 对象 `give_up_result_row` |
| 触发事件 | `readback` |
| 关联第一层业务含义 | `BM-01`（整腿转出与拆分前置）、`BM-08`（合成扩展合同适用边界（SYNTH-GU-EXT）） |
| 关联第二层功能映射 | `take`（take）、`result_query`（read_trade_chain / read_movements） |
| 必要证据 | 须有同一授权原次下的结果查询读回，并携带明确指向目标 request 或来源 trade/leg/revision 的唯一关联键；新结果交易号仅在 SYNTH-GU-EXT 显式映射存在时允许。 |
| 允许结论 | 唯一匹配时绑定目标结果行（如 G1 映射至来源 T17/L rev 1 → 结果 T17/L rev 2），允许进入 GU2R-05 逐字段核对；缺行、多候选行、缺失映射或修订未衔接时，保留局部读数并明确标记 missing_result 或 ambiguous_target。 |
| 禁止推断 | 禁止使用正在检验的 lots、account、side、price 作为唯一过滤键强行挑出某一行；禁止凭打印相邻顺序、同秒时间戳或恰好与预期数量相等来消解多行歧义；禁止在回执指向 rev 2 而读回仅见未关联 rev 3 时强行归属，也禁止让无关申请 G2 的变更污染 G1。 |
| 冲突处理 | 存在两条及以上候选结果行无法由稳定键唯一区分时，列出全部候选行 ID 并中止字段差值计算；乱序或无关申请 G2 不影响已唯一绑定的 G1。 |
| 补查建议 | 归属不明时补查该申请 ID 与结果行/修订号之间的显式关联记录或完整结果查询页。 |
| 正例 | 查询 G1 结果返回 1 行，显式标明来源 T17/L rev 1、结果 T17/L rev 2；打乱日志中 G2 行序或修改 G2 结果，G1 仍唯一绑定 T17/L rev 2。 |
| 反例 | 删除 G1→T17/L rev 2 映射，或回执对应 rev 2 但读回仅返回未关联的 rev 3，或返回两行同合约未标明归属的记录。均不得发布唯一绑定。 |
| 删证/单变效应 | 删掉结果行中的来源/请求映射后，保留该行局部字段读数，但撤回对 G1 的唯一归属与基于该绑定的差值结论。 |
| 校验函数与回归 | `src/rp_analyzer_agent/domains/clearing/give_up_pack.py::validate_result_row_binding` · `test/rp_analyzer_quality/m32r/test_domain_pack.py::test_gu2r_04_result_row_identity_and_revision_binding` |
| 作者状态与摘要 | `DomainAuthor32R` · `DRAFT` · 规则包 SHA-256 `4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5` |

**独立审阅状态**：`PENDING_INDEPENDENT_REVIEW`（等待独立 Domain Reviewer 对照固定来源逐项独审、构造反例并另行签署 `give_up_review.py`；作者不得代签。）

**来源证据（固定提交 `3e7fe9f`）**：

- 模拟契约 [B.md#L22](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L22)　trades 存原成交，legs 存清算合约腿，replacements 存不可变旧腿快照，gross 存分向毛多/毛空张数，positions 存带符号净张数，movements 存逐笔变动与单价。
- 只读契约 [kit/contracts/READ_MODEL.md#L26-L30](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/contracts/READ_MODEL.md#L26-L30)　read_trade_chain 查交易、登记、有效腿与取代记录，read_movements 查三视图持仓、毛净、逐笔变化、可用与锁定，read_test_build 查测试原次、断言与预期构造。
- 字段映射 [positions.py#L538-L560](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L538-L560)　replace 发出 LEG_REPLACED、将旧腿深拷贝写入 replacements、冲回旧仓并原地更新原腿 account/flag/source 与 revision=leg.get('revision',1)+1，不产生新 trade ID 也不改原腿 lots/price/series。
- 字段映射 [api.py#L181-L190](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/api.py#L181-L190)　只读证据接口 read_trade_chain 投影 trades/legs/gives/replacements，read_movements 投影 movements，不包含内部故障注入配置。

### GU2R-05　结果行唯一绑定后，各字段是否相符？何时可以计算实际减预期？

**仅在目标结果行已唯一绑定、字段口径与单位明确兼容时，逐项核对账户、合约、方向、数量与价格，并用精确 Decimal 计算实际减预期；零值与缺失必须严格区分。**

逐字段核对 field comparison · 精确数值 Decimal · 单位口径兼容 unit compatibility · 实际减预期 actual - expected

| 核对项 | 内容 |
| --- | --- |
| 版本与适用范围 | `v0.2.0` · 范围 `MCS_LAB+SYNTH-GU-EXT` · 合同 `MCS_LAB+SYNTH-GU-EXT` · 产品 `IF` · 操作 `trade_give_up` · 对象 `result_field_comparison` |
| 触发事件 | `readback, assertion` |
| 关联第一层业务含义 | `BM-05`（结果行观察与账户持仓区分）、`BM-07`（首次可见差异与系统根因分离）、`BM-08`（合成扩展合同适用边界（SYNTH-GU-EXT）） |
| 关联第二层功能映射 | `result_query`（read_trade_chain / read_movements）、`assertion`（test_assertion） |
| 必要证据 | 须有经 GU2R-04 唯一绑定的结果读回行、明确的预期值与独立读回值，数值字段须同时具备明确且兼容的单位（如 lots/手/张 或 points/点/同币种）。 |
| 允许结论 | 逐项列明相符字段（如 account、series、side、price）与差异字段（如 lots 预期 6 手、实测 7 手，实际减预期 +1 手）；单位不兼容、值缺失或同字段读回矛盾时，明确标出 incompatible_unit、missing_result 或 conflict，不发布数值差额。 |
| 禁止推断 | 禁止在结果行未唯一绑定时强行计算实际减预期；禁止对不同单位（如 lots 与 shares）、缺失单位或浮点近似值做差值运算；禁止把字段缺失（None/未返回）强行折算为 0，或忽略 0 与缺失的差别。 |
| 冲突处理 | 同一结果行同一字段存在两个不同读回值时，标记 conflict 并保留两份引文，停止选择单一实际值或差额。 |
| 补查建议 | 单位不明或数值冲突时核对原始结果表头、字段单位定义与完整查询响应。 |
| 正例 | T17/L rev 2 已唯一绑定：account=B、series=SIM-IF、side=BUY、price=125 points 相符；lots 预期 6 手、读回 7 手，实际减预期 = +1 手。 |
| 反例 | 预期单位为 lots 而读回单位为 shares（或无单位），或读回同时给出 6 手与 7 手两份矛盾值。均停止差值计算。 |
| 删证/单变效应 | 将结果行数量由 7 改回 6（及对应断言同步为 6），差异由 +1 手变为相符；删掉单位则差值计算中止并报 incompatible_unit。 |
| 校验函数与回归 | `src/rp_analyzer_agent/domains/clearing/give_up_pack.py::validate_field_comparison` · `test/rp_analyzer_quality/m32r/test_domain_pack.py::test_gu2r_05_exact_field_comparison_and_unit_compatibility` |
| 作者状态与摘要 | `DomainAuthor32R` · `DRAFT` · 规则包 SHA-256 `4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5` |

**独立审阅状态**：`PENDING_INDEPENDENT_REVIEW`（等待独立 Domain Reviewer 对照固定来源逐项独审、构造反例并另行签署 `give_up_review.py`；作者不得代签。）

**来源证据（固定提交 `3e7fe9f`）**：

- 模拟契约 [B.md#L22](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L22)　trades 存原成交，legs 存清算合约腿，replacements 存不可变旧腿快照，gross 存分向毛多/毛空张数，positions 存带符号净张数，movements 存逐笔变动与单价。
- 字段映射 [positions.py#L538-L560](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L538-L560)　replace 发出 LEG_REPLACED、将旧腿深拷贝写入 replacements、冲回旧仓并原地更新原腿 account/flag/source 与 revision=leg.get('revision',1)+1，不产生新 trade ID 也不改原腿 lots/price/series。
- 只读契约 [kit/contracts/READ_MODEL.md#L49-L51](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/contracts/READ_MODEL.md#L49-L51)　每次读取区分 event_at 与 observed_at 及覆盖状态（complete/empty/partial/denied/timeout/unavailable/invalid）；同底表不重复计作两份独立证据，区分请求、候选与实际值。

### GU2R-06　测试断言算独立查询吗？结果与合同均为 6、测试预期为 5 时归责给谁？

**分别保存测试预期、预期构造来源、独立结果读回与断言实际值；同一查询派生的断言不重复计证；仅存断言时限定为测试记录；实测与适用合同一致而预期不同时须指出预期错配，不得归罪系统。**

预期来源 expected_origin · 独立读回 readback · 测试断言 assertion · 预期错配 expectation_mismatch

| 核对项 | 内容 |
| --- | --- |
| 版本与适用范围 | `v0.2.0` · 范围 `MCS_LAB+SYNTH-GU-EXT` · 合同 `MCS_LAB+SYNTH-GU-EXT` · 产品 `IF` · 操作 `trade_give_up` · 对象 `evidence_role_separation` |
| 触发事件 | `readback, assertion` |
| 关联第一层业务含义 | `BM-06`（预期来源、独立读回与测试断言三分）、`BM-08`（合成扩展合同适用边界（SYNTH-GU-EXT）） |
| 关联第二层功能映射 | `result_query`（read_trade_chain / read_movements）、`assertion`（test_assertion） |
| 必要证据 | 须标明预期值及其来源、独立结果查询引用及断言引用；若断言引用派生自同一查询，须显式关联避免重复计为两份独立读回。 |
| 允许结论 | 有独立读回且与适用合同同为 6 手而测试预期为 5 手时，报告 expectation_mismatch 并要求验证测试预期与合同适用性；仅存断言文本无独立查询时，报告 assertion_only（仅反映测试断言记录），不声称已独立查回系统结果行。 |
| 禁止推断 | 禁止把仅见于断言文本中的实际值伪造为独立结果查询读回；禁止将同一结果查询及其派生断言重复计作两份独立证据；禁止在结果与适用合同相符而测试预期写错时将失败归罪于清算系统。 |
| 冲突处理 | 独立结果查询读回值与断言中引述的实际值不一致时，标记 conflict 并并列保留两者引文，核对断言是否取自另一查询或旧版本。 |
| 补查建议 | 预期错配时核对测试代码中的预期构造逻辑与合同版本；仅存断言时补查原始结果查询请求与响应日志。 |
| 正例 | 原腿与适用合同均为 6 手、结果查询返回 6 手、测试预期断言 5 手 → 标记 expectation_mismatch，不归罪系统。另有独立查询 10:10 与派生断言 10:11，计为 1 份独立读回 + 1 份派生断言。 |
| 反例 | 删除 10:10 结果查询仅保留 10:11 断言“expected 6 actual 7”，声称已有独立系统读回 7 手 → 违规，应限定为 assertion_only。 |
| 删证/单变效应 | 删掉 10:10 独立查询只留 10:11 断言后，独立读回结论撤回并降级为 assertion_only 测试记录。 |
| 校验函数与回归 | `src/rp_analyzer_agent/domains/clearing/give_up_pack.py::validate_expectation_and_evidence_roles` · `test/rp_analyzer_quality/m32r/test_domain_pack.py::test_gu2r_06_expectation_mismatch_and_assertion_only_boundary` |
| 作者状态与摘要 | `DomainAuthor32R` · `DRAFT` · 规则包 SHA-256 `4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5` |

**独立审阅状态**：`PENDING_INDEPENDENT_REVIEW`（等待独立 Domain Reviewer 对照固定来源逐项独审、构造反例并另行签署 `give_up_review.py`；作者不得代签。）

**来源证据（固定提交 `3e7fe9f`）**：

- 只读契约 [kit/contracts/READ_MODEL.md#L26-L30](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/contracts/READ_MODEL.md#L26-L30)　read_trade_chain 查交易、登记、有效腿与取代记录，read_movements 查三视图持仓、毛净、逐笔变化、可用与锁定，read_test_build 查测试原次、断言与预期构造。
- 只读契约 [kit/contracts/READ_MODEL.md#L49-L51](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/contracts/READ_MODEL.md#L49-L51)　每次读取区分 event_at 与 observed_at 及覆盖状态（complete/empty/partial/denied/timeout/unavailable/invalid）；同底表不重复计作两份独立证据，区分请求、候选与实际值。
- 模拟契约 [B.md#L22](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L22)　trades 存原成交，legs 存清算合约腿，replacements 存不可变旧腿快照，gross 存分向毛多/毛空张数，positions 存带符号净张数，movements 存逐笔变动与单价。

### GU2R-07　结果行读回、接收成功或剩余可用张数，能证明接收后的全账户持仓吗？

**预留只减少可用量，结果行只反映该笔合约记录；全账户持仓必须另查同一账户、合约、方向、单位、口径与观察时点的独立持仓读回，且其他交易也可能改变持仓。**

分向毛仓 gross · 带符号净仓 positions · 预留量 reserved · 可用量 available · 结果行 result_row

| 核对项 | 内容 |
| --- | --- |
| 版本与适用范围 | `v0.2.0` · 范围 `MCS_LAB+SYNTH-GU-EXT` · 合同 `MCS_LAB+SYNTH-GU-EXT` · 产品 `IF` · 操作 `trade_give_up` · 对象 `position_holding` |
| 触发事件 | `readback` |
| 关联第一层业务含义 | `BM-05`（结果行观察与账户持仓区分） |
| 关联第二层功能映射 | `give`（give）、`result_query`（read_trade_chain / read_movements） |
| 必要证据 | 须有独立账户持仓读回（明确 gross long/short 或 positions net 口径与 observed_at），并在全键完全一致时才计算持仓差额。 |
| 允许结论 | 具备同范围、同账户、同系列、同方向、同单位、同口径与同时点的独立持仓读回时，报告该持仓实际值与预期之差；仅见结果行、ACCEPTED 回执或 available/reserved 时，明确指出全账户持仓变化未证实。 |
| 禁止推断 | 禁止拿结果行数量、ACCEPTED 终态、计划值、预留量或可用张数充当账户实际持仓；禁止混用分向毛仓（gross）与带符号净仓（positions），或对 gross 接受负数；禁止因账户持仓差额恰好等于本次转出张数就断言账户内没有其他交易变动。 |
| 冲突处理 | 同口径同时点的独立持仓读回数值矛盾时，保留全部引文并停止发布单一持仓值与差额。 |
| 补查建议 | 需要确认账户持仓影响时，补查目标账户与合约在对应观察时点的独立 gross/positions 读回。 |
| 正例 | 账户 B 在 SIM-IF 收盘 gross long 预期 6 张，同口径同时点独立持仓读回 7 张 → 持仓实际减预期 +1 张，但不据此断定全由 G1 引起。 |
| 反例 | 原持仓 10 张、预留 4 张、可用 6 张，或仅见 G1 结果行 7 手，便断言账户实仓已剩 6 张或增至 7 张 → 违规。 |
| 删证/单变效应 | 删掉独立持仓读回后，仅保留结果行/预留观察，全账户持仓实际值与差额均退回未知。 |
| 校验函数与回归 | `src/rp_analyzer_agent/domains/clearing/give_up_pack.py::validate_holding_vs_result_boundary` · `test/rp_analyzer_quality/m32r/test_domain_pack.py::test_gu2r_07_result_row_and_available_lots_cannot_prove_holding` |
| 作者状态与摘要 | `DomainAuthor32R` · `DRAFT` · 规则包 SHA-256 `4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5` |

**独立审阅状态**：`PENDING_INDEPENDENT_REVIEW`（等待独立 Domain Reviewer 对照固定来源逐项独审、构造反例并另行签署 `give_up_review.py`；作者不得代签。）

**来源证据（固定提交 `3e7fe9f`）**：

- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L32](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L32)　give_up_trade 提交后保持原方持有，接收方确认且条件成立时变更归属；拒绝或到期未确认保留原方；并发或重复确认只能产生一个终态。
- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L42](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L42)　逐笔保留毛多、毛空与净额；House 账户收盘自动净仓，Omnibus 账户保留毛仓；账户级持仓口径与单条成交腿不同。
- 模拟契约 [B.md#L22](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L22)　trades 存原成交，legs 存清算合约腿，replacements 存不可变旧腿快照，gross 存分向毛多/毛空张数，positions 存带符号净张数，movements 存逐笔变动与单价。
- 字段映射 [positions.py#L101-L102](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L101-L102)　gross(s, a, sid) 返回指定账户与合约系列的 long/short 分向毛仓字典，缺省均为 0。
- 字段映射 [positions.py#L228-L245](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L228-L245)　reserve(s, a, sid, sign) 按账户、系列与方向汇总带 reserved 标记的活跃腿张数（及多头待行权量），用于扣减可用量。
- 字段映射 [positions.py#L588-L607](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L588-L607)　give 仅接受整条 OPEN 活跃腿，校验 to!=sender、整腿可用量与请求号唯一，写入 leg['reserved']=request 并发出含 request/leg/to/sender/status='PENDING'/day 的 GIVE_REQUEST。
- 只读契约 [kit/contracts/READ_MODEL.md#L26-L30](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/contracts/READ_MODEL.md#L26-L30)　read_trade_chain 查交易、登记、有效腿与取代记录，read_movements 查三视图持仓、毛净、逐笔变化、可用与锁定，read_test_build 查测试原次、断言与预期构造。

### GU2R-08　接收成功与字段不符能否并存？日志能否确认故障步骤、根因或跨日期语义？

**接收成功与结果字段不符可以同时成立；可见日志只能定位首次可见差异并提出补查方向，不能确认异常发生步骤或系统根因。业务日与合约到期日、事件时刻与观察时刻、计划/否定与已完成事实必须严格分离。**

首次可见差异 first visible discrepancy · 系统根因 root cause · 业务日 business_date · 到期日 expiry_date · 覆盖范围 coverage

| 核对项 | 内容 |
| --- | --- |
| 版本与适用范围 | `v0.2.0` · 范围 `MCS_LAB+SYNTH-GU-EXT` · 合同 `MCS_LAB+SYNTH-GU-EXT` · 产品 `IF` · 操作 `trade_give_up` · 对象 `investigation_boundary` |
| 触发事件 | `novation, selection, request, acknowledgement, decision, readback, assertion, expiry, plan, counterevidence` |
| 关联第一层业务含义 | `BM-07`（首次可见差异与系统根因分离）、`BM-08`（合成扩展合同适用边界（SYNTH-GU-EXT）） |
| 关联第二层功能映射 | `novation`（trade）、`give`（give）、`take`（take）、`close`（close）、`result_query`（read_trade_chain / read_movements）、`assertion`（test_assertion） |
| 必要证据 | 仅在读取覆盖允许（非 denied/timeout/unavailable/invalid）、角色非 plan/counterevidence、且日期时钟各自明确时发布对应判断；部分覆盖须显式标注缺口。 |
| 允许结论 | 同时报告 G1 接收成功与目标结果行字段首次在结果查询中发现差异，并建议核对预期来源与结果修订记录；在权限拒绝、读取超时、不完整分页或版本失配时，保留允许展示的局部观察并停止受影响的规则判断。 |
| 禁止推断 | 禁止依据可见日志断定数量或字段在哪一步被篡改、或确认后台系统根因；禁止把合约到期日 expiry_date 当作业务日 business_date 或 Give-Up 过期时刻；禁止把 plan/测试意图或否定句当作已完成业务事实，也禁止把权限拒绝或读取失败当作记录不存在。 |
| 冲突处理 | 来源冲突、覆盖受限（denied/partial）或规则包版本/摘要失配时，停止受影响的规则结论并保留原始局部观察。 |
| 补查建议 | 已有充分证据确认结果行差异且边界清晰时，建议核对预期构造来源与该申请对应的结果修订审计记录；存在证据缺口时优先补查缺失环节。 |
| 正例 | 业务日 2026-09-11、合约到期日 2026-10-29：G1 09:12 ACCEPTED，10:10 查询 T17/L rev 2 实测 7 手对比预期 6 手。可报告接收成功与首次可见数量差异 +1 手，并保留根因未知与修订记录补查建议。 |
| 反例 | 因 10:10 首次见到 7 手便断言 take 步骤存在 bug 篡改了数量，或将 2026-10-29 误作业务日，或将 denied 读取当作无结果行。均禁止发布。 |
| 删证/单变效应 | 将读取覆盖由 complete 改为 denied，或将观察角色由 readback 改为 plan，对应完成判断立即撤回并报阻断原因。 |
| 校验函数与回归 | `src/rp_analyzer_agent/domains/clearing/give_up_pack.py::validate_causal_and_clock_boundaries` · `test/rp_analyzer_quality/m32r/test_domain_pack.py::test_gu2r_08_first_visible_discrepancy_clock_and_causal_boundary` |
| 作者状态与摘要 | `DomainAuthor32R` · `DRAFT` · 规则包 SHA-256 `4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5` |

**独立审阅状态**：`PENDING_INDEPENDENT_REVIEW`（等待独立 Domain Reviewer 对照固定来源逐项独审、构造反例并另行签署 `give_up_review.py`；作者不得代签。）

**来源证据（固定提交 `3e7fe9f`）**：

- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L32](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L32)　give_up_trade 提交后保持原方持有，接收方确认且条件成立时变更归属；拒绝或到期未确认保留原方；并发或重复确认只能产生一个终态。
- 模拟契约 [B.md#L24](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L24)　LAB 截止时间默认香港时间（HKT）且含边界；命令显式 at 为模拟收件时刻，否则使用运行当前时钟。
- 字段映射 [positions.py#L105-L113](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L105-L113)　active(s, sid, day) 校验合约系列未暂停且未冻结，并要求 valid_from <= day <= series['expiry']，明示业务日 day 与合约到期日 expiry 是不同语义字段。
- 只读契约 [kit/contracts/READ_MODEL.md#L49-L51](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/contracts/READ_MODEL.md#L49-L51)　每次读取区分 event_at 与 observed_at 及覆盖状态（complete/empty/partial/denied/timeout/unavailable/invalid）；同底表不重复计作两份独立证据，区分请求、候选与实际值。
- 字段映射 [positions.py#L538-L560](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L538-L560)　replace 发出 LEG_REPLACED、将旧腿深拷贝写入 replacements、冲回旧仓并原地更新原腿 account/flag/source 与 revision=leg.get('revision',1)+1，不产生新 trade ID 也不改原腿 lots/price/series。
- 字段映射 [api.py#L181-L190](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/api.py#L181-L190)　只读证据接口 read_trade_chain 投影 trades/legs/gives/replacements，read_movements 投影 movements，不包含内部故障注入配置。

## 8　离线来源校对清单

规则包规范 TOML 字节的 SHA-256：`4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5`

固定 MCS 提交 `3e7fe9fe614fe2e626ae763e67066646aaaccd67` 下所有引用文件的 SHA-256：

- `common.py`　`3ea98638cad74ee01b519c7a35fc111b61e6a72300df18d26e9d96c067fe5c9a`
- `B.md`　`197b0068b5304b3c0f7cae606ff27ff986df57b4c6bf9dfac7df53c6df033029`
- `kit/specs/CYCLE_AND_POST_TRADE.md`　`137afcd20bc22601c698622e2159480acdc6eab500f909b20da958301aa3a2d6`
- `kit/contracts/READ_MODEL.md`　`c523c31329239dca9200e36e8ddc0e76ba1e19c29ead3bee23a845cab18e0fd0`
- `positions.py`　`ba933ff7778a549b82e7193cca65655a989fd6aa98f4a44d27d995c4f0063d0c`
- `api.py`　`b0d093e561fcfdd926e32cc1ff44c681bdb4a0af3ec737543168cb292653e226`

离线校验与重新渲染命令：

```sh
python3.12 -B docs/domains/m32r/check_sources.py "$MCS_SRC"
python3.12 -B docs/domains/m32r/render_review.py
PYTHONPATH=src:test python3.12 -B -m pytest -q test/rp_analyzer_quality/m32r/test_domain_pack.py
```
