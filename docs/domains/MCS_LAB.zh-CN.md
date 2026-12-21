# IF 成交转出与 CCD 批次 · 中文审阅稿 0.1.2

**作者草案，待独立审查、二线评审及 Owner 决定。服务读回、Trace 与评分尚未附入。** 下列日志对照均为手写示例，实测材料须另行核对。

## 先看一笔失败

| 同一原次与运行的观察 | 可向 QA 说明的内容 | 依据 |
| --- | --- | --- |
| ① G1 和 G2 均登记给 C，G1 提交获受理 | 受理没有提供接收方决定 | GU-01 |
| ② C 的 GIVE_RECEIPT 记为 G2 ACCEPTED | C 接收的是 G2，G1 仍缺决定 | ①② · GU-02 |
| ③ 09:00 G1 预期 ACCEPTED，实际 PENDING | 断言时 G1 仍待处理，与预期不同 | ①③ · GU-01、GU-03 |
| ④ 20:31 读到 G1 EXPIRED | 另记后续过期，保留早先断言。没有独立持仓读回 | ①③④ · GU-03、GU-04 |

只删④，G1 的终态恢复为未知。保留④并把②的请求号换为 G1，②与④就成了互斥终态。两条都要保留，不能选择其中一条作为最终结果。

## 同一轮里，谁在等谁

在同一原次与运行、同一业务日、周期和修订下，① IF 第三轮为 WAITING，断言预期 COMPLETED。② FO 的独立记录为 CHECKING_FAILED。③ IF 第三轮的清单列有 TIME 与 FO:CHECKING_FAILED。

①② 只分别证明目标等待和上游检查失败。加上③才支持这轮既有时间门又受 FO 阻塞。删掉③，保留目标差异和上游观察，补查本轮明细。换成第二轮的清单也不能补齐。FO 哪项检查失败仍未知。依据见 CCD-01 至 CCD-04。

## 审阅基线

- 清单 `mcs_lab.clearing` · SHA-256 `bc20ab469f90252ce3b9a481e13dd8cf9161f60d4a16f279573d6d340a46ec2b`
- 模拟器 `MCS_LAB` · 修订 `3e7fe9fe614fe2e626ae763e67066646aaaccd67`
- 0.1.1 在 0.1.0 子清单（SHA-256 `c097a493854217d576e607ddc6a8443f4afeac4cb359c27fc1fa990a214d8a4e`）基础上合入批次条文。GU-01、GU-02、GU-03、GU-04 及其来源不变。新增 CCD-01、CCD-02、CCD-03、CCD-04 及所引来源。
- 0.1.2 修订 0.1.1（SHA-256 `05c3f7b2d71c7bb74d1cf90a7a24257958d9810981d1b0cd080681351331f69c`）。GU-01 明确整条开仓腿。GU-02 区分回执业务字段与事件公共字段。GU-03、GU-04 仅更新共用来源释义或定位。CCD-01 采纳独审异议，修正检查通过就能解除依赖的歧义。CCD-03 标注手写修订边界，补充开账和报表更正的映射。CCD-02、CCD-04 未改。完整新摘要须重新独审。
- 仅限授权项目原次内可证明的单一模拟运行。按固定 LAB 修订适用，不设真实生效日期。显式业务日用香港时间，跨日不自动串联。
- 不覆盖现场规则、移仓、期权冻结、选价归因或交付完成判定。目录和外部市场资料只作溯源线索。
- 业务约定来自模拟规格和契约。实现仅佐证字段。具体发生情况须引用原次可见日志，不可用本页替代。若来源冲突、版本不符或撤权，停止对应解释。

## GU-01　提交获受理后，成交腿归谁？

**受理只表明接口接下了申请。按模拟规则，成功登记会预留整条有效开仓腿，确认前归属仍在原方。只有明确状态才可报告待处理。**

成交转出 Trade Give-Up · 受理 accepted for processing · 待处理 PENDING

| 核对项 | 判断 |
| --- | --- |
| 适用对象 | IF · trade_give_up · trade_give_up_request |
| 必要证据 | 提交响应须指明申请和受理动作。发布 PENDING 还须有该请求的显式状态记录。 |
| 证据不足 | 孤立的 accepted、成功码、步骤或预期不证明受理。受理不能推出接收方决定、状态枚举或实仓。 |
| 冲突 | 同号申请的腿或参与方相冲突时分列观察，暂停关联。 |
| 支持 | K7 提交响应为 accepted for processing，另有 K7 status=PENDING。可分别报告受理和待处理。 |
| 相邻反例 | 只见 accepted，未指明哪次操作。不能决定是谁接受了什么。 |
| 只改一处 | 删掉显式状态后只保留提交获受理。 |
| 相对预审稿 | 细分提交响应、显式枚举和无主体短语，补充预留依据。 |
| 作者与初始状态 | DomainAuthor32 · DRAFT · v0.1.1 · 替代版本 0.1.0 |
| 程序与回归 | `lab.py::supports_fact` · `test_lab.py::test_submission_alone_cannot_decide_status` |

- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L32](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L32)　申请后原方仍持有，接收方确认且条件成立才变更归属。拒绝或到期未确认保留原方。并发决定只能有一个终态。
- 模拟契约 [B.md#L5](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L5)　give 预留一整条有效成交腿，take 提交接受或拒绝决定，未获答复的申请收市过期。
- 模拟契约 [B.md#L17](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L17)　申请可待处理、被接收、被拒绝或过期。表中还涉及期权冻结，不能据此推导 IF 的固定截止钟点。
- 字段映射 [positions.py#L588-L607](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L588-L607)　give 只接受 OPEN 开仓腿，校验整腿可用量与请求号唯一性。GIVE_REQUEST 含请求号、成交腿、双方、状态和业务日。

## GU-02　接收方作出了哪项决定，属于哪笔申请？

**命令表示尝试。匹配的决定回执能证明接收或拒绝。终态快照只证明读到该状态，不能还原具体操作时刻。**

接收 Take-Up · 接收回执 GIVE_RECEIPT · 接受 ACCEPTED · 拒绝 REJECTED

| 核对项 | 判断 |
| --- | --- |
| 适用对象 | IF · trade_give_up · trade_give_up_request |
| 必要证据 | 在同一授权范围内按请求号唯一对应，已知的业务日、腿、系列和双方须相容。短回执可继承唯一申请的上下文。自然语言决定须有明确接收方与请求。 |
| 证据不足 | 只有 take 指令、其他请求的回执、同一接收方或最近时间均不能补足。同号复用、缺少单次运行或跨日关系未明时仅列局部观察。 |
| 冲突 | 拒绝与过期含义不同。同一生命周期的不同终态并列保留，暂停决定，见 GU-03。 |
| 支持 | K7 唯一登记给 C，短回执 GIVE_RECEIPT K7 REJECTED。可报告该申请被拒绝。 |
| 相邻反例 | take K7 accept=false 只有命令，不能报告拒绝已经发生。 |
| 只改一处 | 回执号改为 K8，即使接收方仍是 C，K7 的决定也未知。 |
| 相对预审稿 | 补充短回执的继承条件，区分命令、决定和终态快照。 |
| 作者与初始状态 | DomainAuthor32 · DRAFT · v0.1.1 · 替代版本 0.1.0 |
| 程序与回归 | `lab.py::match_receipt` · `test_lab.py::test_short_receipt_needs_one_matching_request` |

- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L32](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L32)　申请后原方仍持有，接收方确认且条件成立才变更归属。拒绝或到期未确认保留原方。并发决定只能有一个终态。
- 模拟契约 [B.md#L5](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L5)　give 预留一整条有效成交腿，take 提交接受或拒绝决定，未获答复的申请收市过期。
- 模拟契约 [B.md#L17](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L17)　申请可待处理、被接收、被拒绝或过期。表中还涉及期权冻结，不能据此推导 IF 的固定截止钟点。
- 字段映射 [positions.py#L588-L607](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L588-L607)　give 只接受 OPEN 开仓腿，校验整腿可用量与请求号唯一性。GIVE_REQUEST 含请求号、成交腿、双方、状态和业务日。
- 字段映射 [positions.py#L610-L622](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L610-L622)　take 只接受待处理请求。发出 GIVE_RECEIPT 时传入的业务字段仅为 request 与 status，接收方须从对应的申请或明确决定中核对。
- 字段映射 [common.py#L9-L23](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/common.py#L9-L23)　emit 还会写入 day、event_at、seq 等公共字段。事件时间不能替代接收方身份。

## GU-03　收市后读到过期，早先的断言还成立吗？

**早先待处理与后来过期可以同时成立。过期说明该申请没有经接受而完成。已读到过期后，无需再等接收决定。**

收市 close · 过期 EXPIRED · 终态 terminal state · 观察时点 observed at

| 核对项 | 判断 |
| --- | --- |
| 适用对象 | IF · trade_give_up · trade_give_up_request |
| 必要证据 | 同一申请明确的 EXPIRED 读回或 GIVE_EXPIRED 事件。按显式先后或可比较的业务时点排序，观察时间与生效时间分开。 |
| 证据不足 | 收市、未见回执或其他请求过期都不能确定本次结果。不能倒填过期、推算精确截止时刻或猜测接收方动机。 |
| 冲突 | 同一请求的 ACCEPTED、REJECTED、EXPIRED 互斥。引述所有相冲突的观察，不以先后取舍。相同时间戳不定序。 |
| 支持 | 09:00 K7 预期 ACCEPTED、实际 PENDING。20:31 读到 K7 EXPIRED。保留断言差异，单列后来读到的过期。 |
| 相邻反例 | 若还有 K7 接受回执，接受和过期构成终态冲突。此对照为手写反例。 |
| 只改一处 | 删去期末读回，即使收市仍有记录，也只保留 09:00 差异，终态未知。 |
| 相对预审稿 | 将断言观察、后续快照和终态互斥并入同一条，禁止按时间覆盖。 |
| 作者与初始状态 | DomainAuthor32 · DRAFT · v0.1.1 · 替代版本 0.1.0 |
| 程序与回归 | `lab.py::terminal_outcome` · `test_lab.py::test_expiry_keeps_earlier_mismatch_and_conflicting_receipts` |

- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L32](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L32)　申请后原方仍持有，接收方确认且条件成立才变更归属。拒绝或到期未确认保留原方。并发决定只能有一个终态。
- 模拟契约 [B.md#L17](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L17)　申请可待处理、被接收、被拒绝或过期。表中还涉及期权冻结，不能据此推导 IF 的固定截止钟点。
- 字段映射 [positions.py#L821-L825](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L821-L825)　on_close 释放待处理腿的预留，写入 EXPIRED 并发出带请求号的 GIVE_EXPIRED。
- 字段映射 [positions.py#L610-L622](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L610-L622)　take 只接受待处理请求。发出 GIVE_RECEIPT 时传入的业务字段仅为 request 与 status，接收方须从对应的申请或明确决定中核对。
- 字段映射 [common.py#L9-L23](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/common.py#L9-L23)　emit 还会写入 day、event_at、seq 等公共字段。事件时间不能替代接收方身份。

## GU-04　可用张数能代表接收后的持仓吗？

**预留减少可用量。确认后的账户持仓要另查同一时点的实际记录，其他交易也可能改变数量。**

分向持仓 gross · 净仓 positions · 预留 reserved · 可用 available

| 核对项 | 判断 |
| --- | --- |
| 适用对象 | IF · trade_give_up · position |
| 必要证据 | 实际读回要有来源。只在同范围、账户、合约系列、方向、单位、口径与观察时点完全相符时计算实际减预期。 |
| 证据不足 | 计划、预期、申请终态和可用量均不能替代持仓读回。数值相符不能证明变动全由本次转出引起。 |
| 冲突 | 同口径同时点的实仓读数矛盾时保留各条引文，不选值或给出唯一差额。 |
| 支持 | 同一账户及合约的收盘多仓预期 6 张，独立读回 7 张，实际减预期为 +1 张。 |
| 相邻反例 | 此前持有 10 张，预留 4 张，可用 6 张。不能据此断言已剩 6 张。 |
| 只改一处 | 删掉收盘读回，只剩预期和此前数量，收盘实际值与差额均未知。 |
| 相对预审稿 | 补充净仓和分向仓来源、同口径复算条件及实仓冲突处理。 |
| 作者与初始状态 | DomainAuthor32 · DRAFT · v0.1.1 · 替代版本 0.1.0 |
| 程序与回归 | `lab.py::position_difference` · `test_lab.py::test_available_lots_do_not_prove_a_holding` |

- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L32](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L32)　申请后原方仍持有，接收方确认且条件成立才变更归属。拒绝或到期未确认保留原方。并发决定只能有一个终态。
- 模拟契约 [B.md#L22](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L22)　gross 分列多头和空头，positions 记录带符号净数量。两者以张计，含义不同。
- 字段映射 [positions.py#L228-L245](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L228-L245)　reserve 按账户、系列和方向统计预留。与 give 合看，可用量扣除了预留量。
- 字段映射 [positions.py#L588-L607](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L588-L607)　give 只接受 OPEN 开仓腿，校验整腿可用量与请求号唯一性。GIVE_REQUEST 含请求号、成交腿、双方、状态和业务日。

## CCD-01　目标在等待，上游检查失败，能否连接两者？

**谁在等待、谁检查失败，分别以各自的状态记录为准。只有同轮目标的阻塞明细或明确关系才把两者连起来。**

当日批次 CCD · 等待 WAITING · 就绪检查失败 CHECKING_FAILED · 处理失败 FAILED

| 核对项 | 判断 |
| --- | --- |
| 适用对象 | IF · ccd · batch_check |
| 必要证据 | 按行、列或子句核对主体，在同一业务日、周期、修订、目标和检查号下，核对 WAITING 及明示的阻塞项。 |
| 证据不足 | 同秒出现、表格相邻或示例依赖不证明实际阻塞。检查失败不能改写为处理失败，也不能套在另一任务上。 |
| 冲突 | 同一轮目标状态矛盾时保留各条引文，停止选择状态及解释其等待原因。 |
| 支持 | IF 第四轮 WAITING，阻塞项为 FO:CHECKING_FAILED。该轮明细将 FO 就绪检查失败列为阻塞项。即使检查通过，FO 处于 PROCESSING 时仍会阻塞。解除这项依赖须 FO 在本修订达到 COMPLETED，其他门槛另核。 |
| 相邻反例 | 两行分别记录 IF WAITING 和 FO CHECKING_FAILED。只支持两项状态。 |
| 只改一处 | 删掉同轮关系，保留 IF 和 FO 各自读回，补查该轮 IF 阻塞明细。 |
| 相对预审稿 | 明确表格、分行、合行的主体归属和建立关系的必要条件。 |
| 作者与初始状态 | DomainAuthor32 · DRAFT · v0.1.1 · 替代版本 0.1.0 |
| 程序与回归 | `lab.py::explain_check` · `test_lab.py::test_waiting_and_failed_rows_need_an_explicit_link` |

- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L45](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L45)　批次按清算所、产品组、业务日与修订分开。版本化依赖允许独立分支继续。CCD 内部任务图只适用于 LAB。
- 模拟规格 [kit/specs/PLATFORM.md#L72](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/PLATFORM.md#L72)　就绪检查与处理失败分开。须呈现时间门、全部阻塞节点及状态回执，拒绝旧修订依赖。
- 模拟示例 [kit/specs/PLATFORM.md#L74](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/PLATFORM.md#L74)　示例中的 IF 发布须等待 FO 结果或明确零份。无关系列可继续，不能由例子推定本次必有依赖。
- 字段映射 [engine.py#L42-L94](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/engine.py#L42-L94)　check 按目标递增 attempt，生成 TASK。先收集 TIME 及未在本修订完成的依赖。缺省状态为 SCHEDULED。取消、调度、暂停先于 WAITING 判断。

## CCD-02　时间门与上游能同时阻塞吗？换一轮还成立吗？

**同轮可列多个阻塞项。前轮清单不能说明下一轮仍在等待什么，也不能证明原限制已解除。**

检查号 attempt · 时间门 TIME · 阻塞明细 blockers · 覆盖范围 coverage

| 核对项 | 判断 |
| --- | --- |
| 适用对象 | IF · ccd · batch_check |
| 必要证据 | 用目标自己的显式轮次绑定。完整清单明确为空才记空。部分可见只列所见，另标不完整。拒读和缺记录分别说明。 |
| 证据不足 | 同秒或打印顺序不能替代检查号，不能推算等待时长。未见 TIME 不能单独证明时间门已解除。 |
| 冲突 | 同一轮的完整清单互相矛盾时保留各份，暂不选择。WAITING 配明确空清单时同时报告两项并要求核对。 |
| 支持 | 第六轮列 TIME 和 FO:SCHEDULED。两项均保留。第七轮完整清单仅列 FO:SCHEDULED，只描述这次列项。 |
| 相邻反例 | 第六、七轮时间相同，不能合并或把第六轮的 TIME 填入第七轮。 |
| 只改一处 | 去掉第七轮清单，保留第七轮显式状态，阻塞项未知。 |
| 相对预审稿 | 补充并存阻塞、完整空表、缺失、拒读、部分与冲突的区别。 |
| 作者与初始状态 | DomainAuthor32 · DRAFT · v0.1.0 · 替代版本 无 |
| 程序与回归 | `lab.py::explain_check` · `test_lab.py::test_only_same_round_blockers_count_and_coverage_survives` |

- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L47](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L47)　时间未到、上游处理中和上游检查失败应予区分。前一修订的上游完成不能释放当前节点。
- 模拟规格 [kit/specs/PLATFORM.md#L72](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/PLATFORM.md#L72)　就绪检查与处理失败分开。须呈现时间门、全部阻塞节点及状态回执，拒绝旧修订依赖。
- 字段映射 [engine.py#L42-L94](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/engine.py#L42-L94)　check 按目标递增 attempt，生成 TASK。先收集 TIME 及未在本修订完成的依赖。缺省状态为 SCHEDULED。取消、调度、暂停先于 WAITING 判断。

## CCD-03　明细写了上游已完成，当前依赖解除了吗？

**旧修订完成不能释放当前依赖。阻塞项所列的是目标检查时记录的上游值。SCHEDULED 还可能是缺省值。**

批次修订 revision · 已完成 COMPLETED · 已调度 SCHEDULED

| 核对项 | 判断 |
| --- | --- |
| 适用对象 | IF · ccd · batch_check |
| 必要证据 | 分别核对目标回执修订和上游独立记录的修订。上游有自己的检查序号，不套用目标序号。 |
| 证据不足 | FO:COMPLETED 本身不证明版本错配。缺版本时只引述明细，不推断旧版、上游最新状态或独立 FO 读回。 |
| 冲突 | 上游同版独立读回与阻塞记录不符，先核对是否同一观察时点。不可比时分别保留，不据此解除依赖。 |
| 支持 | 手写修订边界例。目标修订 9 等待，明细列 FO:COMPLETED。另见 FO 修订 8 已完成，旧版读回不能解除修订 9 的阻塞。 |
| 相邻反例 | 明细写 FO:SCHEDULED，缺少独立 FO 回执，无法确认实际已调度。 |
| 只改一处 | 删去 FO 修订号，仍能说明目标清单，但不再能确认 FO 记录属于旧版。 |
| 相对预审稿 | 区分上游独立读回与清单默认值，加入未明修订的限制。 |
| 作者与初始状态 | DomainAuthor32 · DRAFT · v0.1.1 · 替代版本 0.1.0 |
| 程序与回归 | `lab.py::dependency_revision` · `test_lab.py::test_old_completion_does_not_clear_a_new_revision` |

- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L45](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L45)　批次按清算所、产品组、业务日与修订分开。版本化依赖允许独立分支继续。CCD 内部任务图只适用于 LAB。
- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L47](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L47)　时间未到、上游处理中和上游检查失败应予区分。前一修订的上游完成不能释放当前节点。
- 模拟规格 [kit/specs/PLATFORM.md#L72](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/PLATFORM.md#L72)　就绪检查与处理失败分开。须呈现时间门、全部阻塞节点及状态回执，拒绝旧修订依赖。
- 字段映射 [engine.py#L42-L94](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/engine.py#L42-L94)　check 按目标递增 attempt，生成 TASK。先收集 TIME 及未在本修订完成的依赖。缺省状态为 SCHEDULED。取消、调度、暂停先于 WAITING 判断。
- 字段映射 [engine.py#L214-L221](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/engine.py#L214-L221)　开账递增修订并清空任务。把旧修订的已完成任务保留在当前清单中只作手写边界测试。
- 字段映射 [engine.py#L272-L288](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/engine.py#L272-L288)　报表更正递增报表修订，不能据此推断批次修订迁移。

## CCD-04　只要列出阻塞项，目标就处于等待吗？

**先读目标本轮显式状态，再列阻塞项。暂停、取消或已调度可以与非空清单同时出现。**

暂停 SUSPENDED · 取消 CANCELLED · 处理中 PROCESSING · 已调度 SCHEDULED

| 核对项 | 判断 |
| --- | --- |
| 适用对象 | IF · ccd · batch_check |
| 必要证据 | 所属目标、检查轮次和显式状态相符才描述其状态。只有明确 WAITING 才结合本轮明细解释等待。 |
| 证据不足 | 单有阻塞项不填 WAITING。不能据此推断具体失败校验项、后续恢复、时长或根因。 |
| 冲突 | 同轮目标状态不一致时并列各自引文，停止选择。不同轮分别说明。 |
| 支持 | IF 第五轮 SUSPENDED，明细列 TIME。可说目标暂停且清单列有时间门。 |
| 相邻反例 | 把 SUSPENDED 换成 CANCELLED 时仍可有 TIME，须报告取消。 |
| 只改一处 | 去掉目标状态只引述清单，不能说 IF 在等待。 |
| 相对预审稿 | 补入调度与取消的例外，明确状态矛盾时不替目标择一。 |
| 作者与初始状态 | DomainAuthor32 · DRAFT · v0.1.0 · 替代版本 无 |
| 程序与回归 | `lab.py::explain_check` · `test_lab.py::test_blockers_never_override_explicit_target_status` |

- 模拟规格 [kit/specs/PLATFORM.md#L72](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/PLATFORM.md#L72)　就绪检查与处理失败分开。须呈现时间门、全部阻塞节点及状态回执，拒绝旧修订依赖。
- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L47](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L47)　时间未到、上游处理中和上游检查失败应予区分。前一修订的上游完成不能释放当前节点。
- 字段映射 [engine.py#L42-L94](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/engine.py#L42-L94)　check 按目标递增 attempt，生成 TASK。先收集 TIME 及未在本修订完成的依赖。缺省状态为 SCHEDULED。取消、调度、暂停先于 WAITING 判断。

## 离线校对

固定修订下各原文件的 SHA-256 如下。段落释义见各条来源。

- `common.py`　`3ea98638cad74ee01b519c7a35fc111b61e6a72300df18d26e9d96c067fe5c9a`
- `kit/specs/PLATFORM.md`　`fb40c5e8f735f6fd64f7fa1706afaacbdc936f3c4c4c2ac46c555d244d3faf32`
- `engine.py`　`a0d52c0a4ff0c3e400bfda80211a78eaa62613624555efd95c2951293bc9d9f9`
- `kit/specs/CYCLE_AND_POST_TRADE.md`　`137afcd20bc22601c698622e2159480acdc6eab500f909b20da958301aa3a2d6`
- `B.md`　`197b0068b5304b3c0f7cae606ff27ff986df57b4c6bf9dfac7df53c6df033029`
- `positions.py`　`ba933ff7778a549b82e7193cca65655a989fd6aa98f4a44d27d995c4f0063d0c`

仓库内清单位于 `src/rp_analyzer_agent/domains/clearing/mcs_lab.toml`，程序与清单同目录。用例在 `test/rp_analyzer_quality/m32/domain/`。在仓库根目录执行 `python3.12 -B docs/domains/render.py` 可重新生成本稿。
