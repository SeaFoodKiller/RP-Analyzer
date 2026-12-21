# IF 成交转出 · 中文审阅稿 0.1.0

**作者草案，待独立审查、二线评审及 Owner 决定。** 本稿的对照均为手写示例。服务读回、Trace 与评分尚未附入，验证函数和用例列出拟核对的位置。

## 先看一笔失败

| 同一原次与运行的观察 | 可向 QA 说明的内容 | 依据 |
| --- | --- | --- |
| ① G1 和 G2 均登记给 C，G1 提交获受理 | 受理没有提供接收方决定 | GU-01 |
| ② C 的 GIVE_RECEIPT 记为 G2 ACCEPTED | C 接收的是 G2，G1 仍缺决定 | ①② · GU-02 |
| ③ 09:00 G1 预期 ACCEPTED，实际 PENDING | 断言时 G1 仍待处理，与预期不同 | ①③ · GU-01、GU-03 |
| ④ 20:31 读到 G1 EXPIRED | 另记后续过期，保留早先断言；没有独立持仓读回 | ①③④ · GU-03、GU-04 |

只删④，G1 的终态恢复为未知。保留④并把②的请求号换为 G1，②与④就成了互斥终态。两条都要保留，不能选择其中一条作为最终结果。

## 审阅基线

- 清单 `mcs_lab.clearing` · SHA-256 `c097a493854217d576e607ddc6a8443f4afeac4cb359c27fc1fa990a214d8a4e`
- 模拟器 `MCS_LAB` · 修订 `3e7fe9fe614fe2e626ae763e67066646aaaccd67`
- 仅限授权项目原次内可证明的单一模拟运行。按固定 LAB 修订适用，不设真实生效日期。显式业务日用香港时间，跨日不自动串联。
- 不覆盖现场规则、移仓、期权冻结、选价归因或交付完成判定。目录和外部市场资料只作溯源线索。
- 业务约定来自模拟规格和契约。实现仅佐证字段。具体发生情况须引用原次可见日志，不可用本页替代。若来源冲突、版本不符或撤权，停止对应解释。

## GU-01　提交获受理后，成交腿归谁？

**受理只表明接口接下了申请。按模拟规则，登记会预留成交腿，确认前归属仍在原方。只有明确状态才可报告待处理。**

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
| 责任与结论 | DomainAuthor32 · DRAFT · v0.1.0 · 替代版本 无 |
| 程序与回归 | `lab.py::supports_fact` · `test_lab.py::test_submission_alone_cannot_decide_status` |

- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L32](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L32)　申请后原方仍持有，接收方确认且条件成立才变更归属。拒绝或到期未确认保留原方。并发决定只能有一个终态。
- 模拟契约 [B.md#L5](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L5)　give 预留一整条有效成交腿，take 提交接受或拒绝决定，未获答复的申请收市过期。
- 模拟契约 [B.md#L17](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L17)　申请可待处理、被接收、被拒绝或过期。表中还涉及期权冻结，不能据此推导 IF 的固定截止钟点。
- 字段映射 [positions.py#L588-L607](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L588-L607)　give 校验整腿可用量与请求号唯一性。GIVE_REQUEST 含请求号、成交腿、双方、状态和业务日。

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
| 责任与结论 | DomainAuthor32 · DRAFT · v0.1.0 · 替代版本 无 |
| 程序与回归 | `lab.py::match_receipt` · `test_lab.py::test_short_receipt_needs_one_matching_request` |

- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L32](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L32)　申请后原方仍持有，接收方确认且条件成立才变更归属。拒绝或到期未确认保留原方。并发决定只能有一个终态。
- 模拟契约 [B.md#L5](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L5)　give 预留一整条有效成交腿，take 提交接受或拒绝决定，未获答复的申请收市过期。
- 模拟契约 [B.md#L17](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L17)　申请可待处理、被接收、被拒绝或过期。表中还涉及期权冻结，不能据此推导 IF 的固定截止钟点。
- 字段映射 [positions.py#L588-L607](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L588-L607)　give 校验整腿可用量与请求号唯一性。GIVE_REQUEST 含请求号、成交腿、双方、状态和业务日。
- 字段映射 [positions.py#L610-L622](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L610-L622)　take 只接受待处理请求。GIVE_RECEIPT 仅带 request 与 status，接收方须从对应的申请或明确决定中核对。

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
| 责任与结论 | DomainAuthor32 · DRAFT · v0.1.0 · 替代版本 无 |
| 程序与回归 | `lab.py::terminal_outcome` · `test_lab.py::test_expiry_keeps_earlier_mismatch_and_conflicting_receipts` |

- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L32](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L32)　申请后原方仍持有，接收方确认且条件成立才变更归属。拒绝或到期未确认保留原方。并发决定只能有一个终态。
- 模拟契约 [B.md#L17](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L17)　申请可待处理、被接收、被拒绝或过期。表中还涉及期权冻结，不能据此推导 IF 的固定截止钟点。
- 字段映射 [positions.py#L821-L825](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L821-L825)　on_close 释放待处理腿的预留，写入 EXPIRED 并发出带请求号的 GIVE_EXPIRED。
- 字段映射 [positions.py#L610-L622](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L610-L622)　take 只接受待处理请求。GIVE_RECEIPT 仅带 request 与 status，接收方须从对应的申请或明确决定中核对。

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
| 责任与结论 | DomainAuthor32 · DRAFT · v0.1.0 · 替代版本 无 |
| 程序与回归 | `lab.py::position_difference` · `test_lab.py::test_available_lots_do_not_prove_a_holding` |

- 模拟规格 [kit/specs/CYCLE_AND_POST_TRADE.md#L32](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/kit/specs/CYCLE_AND_POST_TRADE.md#L32)　申请后原方仍持有，接收方确认且条件成立才变更归属。拒绝或到期未确认保留原方。并发决定只能有一个终态。
- 模拟契约 [B.md#L22](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/B.md#L22)　gross 分列多头和空头，positions 记录带符号净数量。两者以张计，含义不同。
- 字段映射 [positions.py#L228-L245](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L228-L245)　reserve 按账户、系列和方向统计预留。与 give 合看，可用量扣除了预留量。
- 字段映射 [positions.py#L588-L607](https://github.com/SeaFoodKiller/mini-clearing-system/blob/3e7fe9fe614fe2e626ae763e67066646aaaccd67/positions.py#L588-L607)　give 校验整腿可用量与请求号唯一性。GIVE_REQUEST 含请求号、成交腿、双方、状态和业务日。

## 离线校对

固定修订下各原文件的 SHA-256 如下。段落释义见各条来源。

- `kit/specs/CYCLE_AND_POST_TRADE.md`　`137afcd20bc22601c698622e2159480acdc6eab500f909b20da958301aa3a2d6`
- `B.md`　`197b0068b5304b3c0f7cae606ff27ff986df57b4c6bf9dfac7df53c6df033029`
- `positions.py`　`ba933ff7778a549b82e7193cca65655a989fd6aa98f4a44d27d995c4f0063d0c`

仓库内清单位于 `src/rp_analyzer_agent/domains/clearing/mcs_lab.toml`，程序与清单同目录。用例在 `test/rp_analyzer_quality/m32/domain/`。在仓库根目录执行 `python3.12 -B docs/domains/render.py` 可重新生成本稿。
