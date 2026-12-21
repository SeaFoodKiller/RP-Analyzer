TOML = r'''[pack]
id = "mcs_lab.clearing"
version = "0.1.2"
author = "DomainAuthor32"
environment = "MCS_LAB"
revision = "3e7fe9fe614fe2e626ae763e67066646aaaccd67"
scope = "仅限授权项目原次内可证明的单一模拟运行。按固定 LAB 修订适用，不设真实生效日期。显式业务日用香港时间，跨日不自动串联。"
exclude = "不覆盖现场规则、移仓、期权冻结、选价归因或交付完成判定。目录和外部市场资料只作溯源线索。"

[files]
"common.py" = "3ea98638cad74ee01b519c7a35fc111b61e6a72300df18d26e9d96c067fe5c9a"
"kit/specs/PLATFORM.md" = "fb40c5e8f735f6fd64f7fa1706afaacbdc936f3c4c4c2ac46c555d244d3faf32"
"engine.py" = "a0d52c0a4ff0c3e400bfda80211a78eaa62613624555efd95c2951293bc9d9f9"
"kit/specs/CYCLE_AND_POST_TRADE.md" = "137afcd20bc22601c698622e2159480acdc6eab500f909b20da958301aa3a2d6"
"B.md" = "197b0068b5304b3c0f7cae606ff27ff986df57b4c6bf9dfac7df53c6df033029"
"positions.py" = "ba933ff7778a549b82e7193cca65655a989fd6aa98f4a44d27d995c4f0063d0c"

[sources.ownership]
kind = "模拟规格"
locator = "kit/specs/CYCLE_AND_POST_TRADE.md#L32"
summary = "申请后原方仍持有，接收方确认且条件成立才变更归属。拒绝或到期未确认保留原方。并发决定只能有一个终态。"

[sources.commands]
kind = "模拟契约"
locator = "B.md#L5"
summary = "give 预留一整条有效成交腿，take 提交接受或拒绝决定，未获答复的申请收市过期。"

[sources.states]
kind = "模拟契约"
locator = "B.md#L17"
summary = "申请可待处理、被接收、被拒绝或过期。表中还涉及期权冻结，不能据此推导 IF 的固定截止钟点。"

[sources.quantity]
kind = "模拟契约"
locator = "B.md#L22"
summary = "gross 分列多头和空头，positions 记录带符号净数量。两者以张计，含义不同。"

[sources.give]
kind = "字段映射"
locator = "positions.py#L588-L607"
summary = "give 只接受 OPEN 开仓腿，校验整腿可用量与请求号唯一性。GIVE_REQUEST 含请求号、成交腿、双方、状态和业务日。"

[sources.take]
kind = "字段映射"
locator = "positions.py#L610-L622"
summary = "take 只接受待处理请求。发出 GIVE_RECEIPT 时传入的业务字段仅为 request 与 status，接收方须从对应的申请或明确决定中核对。"

[sources.emit]
kind = "字段映射"
locator = "common.py#L9-L23"
summary = "emit 还会写入 day、event_at、seq 等公共字段。事件时间不能替代接收方身份。"

[sources.close]
kind = "字段映射"
locator = "positions.py#L821-L825"
summary = "on_close 释放待处理腿的预留，写入 EXPIRED 并发出带请求号的 GIVE_EXPIRED。"

[sources.reserve]
kind = "字段映射"
locator = "positions.py#L228-L245"
summary = "reserve 按账户、系列和方向统计预留。与 give 合看，可用量扣除了预留量。"

[sources.cycle]
kind = "模拟规格"
locator = "kit/specs/CYCLE_AND_POST_TRADE.md#L45"
summary = "批次按清算所、产品组、业务日与修订分开。版本化依赖允许独立分支继续。CCD 内部任务图只适用于 LAB。"

[sources.wait]
kind = "模拟规格"
locator = "kit/specs/CYCLE_AND_POST_TRADE.md#L47"
summary = "时间未到、上游处理中和上游检查失败应予区分。前一修订的上游完成不能释放当前节点。"

[sources.platform]
kind = "模拟规格"
locator = "kit/specs/PLATFORM.md#L72"
summary = "就绪检查与处理失败分开。须呈现时间门、全部阻塞节点及状态回执，拒绝旧修订依赖。"

[sources.cross]
kind = "模拟示例"
locator = "kit/specs/PLATFORM.md#L74"
summary = "示例中的 IF 发布须等待 FO 结果或明确零份。无关系列可继续，不能由例子推定本次必有依赖。"

[sources.check]
kind = "字段映射"
locator = "engine.py#L42-L94"
summary = "check 按目标递增 attempt，生成 TASK。先收集 TIME 及未在本修订完成的依赖。缺省状态为 SCHEDULED。取消、调度、暂停先于 WAITING 判断。"

[sources.open]
kind = "字段映射"
locator = "engine.py#L214-L221"
summary = "开账递增修订并清空任务。把旧修订的已完成任务保留在当前清单中只作手写边界测试。"

[sources.correction]
kind = "字段映射"
locator = "engine.py#L272-L288"
summary = "报表更正递增报表修订，不能据此推断批次修订迁移。"

[[rules]]
id = "GU-01"
version = "0.1.1"
replaces = "0.1.0"
status = "DRAFT"
entity = "trade_give_up_request"
operation = "trade_give_up"
product = "IF"
events = ["GIVE_REQUEST", "REQUEST_STATUS"]
sources = ["ownership", "commands", "states", "give"]
question = "提交获受理后，成交腿归谁？"
terms = "成交转出 Trade Give-Up · 受理 accepted for processing · 待处理 PENDING"
meaning = "受理只表明接口接下了申请。按模拟规则，成功登记会预留整条有效开仓腿，确认前归属仍在原方。只有明确状态才可报告待处理。"
evidence = "提交响应须指明申请和受理动作。发布 PENDING 还须有该请求的显式状态记录。"
insufficient = "孤立的 accepted、成功码、步骤或预期不证明受理。受理不能推出接收方决定、状态枚举或实仓。"
conflict = "同号申请的腿或参与方相冲突时分列观察，暂停关联。"
positive = "K7 提交响应为 accepted for processing，另有 K7 status=PENDING。可分别报告受理和待处理。"
negative = "只见 accepted，未指明哪次操作。不能决定是谁接受了什么。"
remove = "删掉显式状态后只保留提交获受理。"
change = "细分提交响应、显式枚举和无主体短语，补充预留依据。"
validator = "supports_fact"
test = "test_submission_alone_cannot_decide_status"

[[rules]]
id = "GU-02"
version = "0.1.1"
replaces = "0.1.0"
status = "DRAFT"
entity = "trade_give_up_request"
operation = "trade_give_up"
product = "IF"
events = ["GIVE_RECEIPT", "REQUEST_STATUS"]
sources = ["ownership", "commands", "states", "give", "take", "emit"]
question = "接收方作出了哪项决定，属于哪笔申请？"
terms = "接收 Take-Up · 接收回执 GIVE_RECEIPT · 接受 ACCEPTED · 拒绝 REJECTED"
meaning = "命令表示尝试。匹配的决定回执能证明接收或拒绝。终态快照只证明读到该状态，不能还原具体操作时刻。"
evidence = "在同一授权范围内按请求号唯一对应，已知的业务日、腿、系列和双方须相容。短回执可继承唯一申请的上下文。自然语言决定须有明确接收方与请求。"
insufficient = "只有 take 指令、其他请求的回执、同一接收方或最近时间均不能补足。同号复用、缺少单次运行或跨日关系未明时仅列局部观察。"
conflict = "拒绝与过期含义不同。同一生命周期的不同终态并列保留，暂停决定，见 GU-03。"
positive = "K7 唯一登记给 C，短回执 GIVE_RECEIPT K7 REJECTED。可报告该申请被拒绝。"
negative = "take K7 accept=false 只有命令，不能报告拒绝已经发生。"
remove = "回执号改为 K8，即使接收方仍是 C，K7 的决定也未知。"
change = "补充短回执的继承条件，区分命令、决定和终态快照。"
validator = "match_receipt"
test = "test_short_receipt_needs_one_matching_request"

[[rules]]
id = "GU-03"
version = "0.1.1"
replaces = "0.1.0"
status = "DRAFT"
entity = "trade_give_up_request"
operation = "trade_give_up"
product = "IF"
events = ["GIVE_EXPIRED", "GIVE_RECEIPT", "REQUEST_STATUS"]
sources = ["ownership", "states", "close", "take", "emit"]
question = "收市后读到过期，早先的断言还成立吗？"
terms = "收市 close · 过期 EXPIRED · 终态 terminal state · 观察时点 observed at"
meaning = "早先待处理与后来过期可以同时成立。过期说明该申请没有经接受而完成。已读到过期后，无需再等接收决定。"
evidence = "同一申请明确的 EXPIRED 读回或 GIVE_EXPIRED 事件。按显式先后或可比较的业务时点排序，观察时间与生效时间分开。"
insufficient = "收市、未见回执或其他请求过期都不能确定本次结果。不能倒填过期、推算精确截止时刻或猜测接收方动机。"
conflict = "同一请求的 ACCEPTED、REJECTED、EXPIRED 互斥。引述所有相冲突的观察，不以先后取舍。相同时间戳不定序。"
positive = "09:00 K7 预期 ACCEPTED、实际 PENDING。20:31 读到 K7 EXPIRED。保留断言差异，单列后来读到的过期。"
negative = "若还有 K7 接受回执，接受和过期构成终态冲突。此对照为手写反例。"
remove = "删去期末读回，即使收市仍有记录，也只保留 09:00 差异，终态未知。"
change = "将断言观察、后续快照和终态互斥并入同一条，禁止按时间覆盖。"
validator = "terminal_outcome"
test = "test_expiry_keeps_earlier_mismatch_and_conflicting_receipts"

[[rules]]
id = "GU-04"
version = "0.1.1"
replaces = "0.1.0"
status = "DRAFT"
entity = "position"
operation = "trade_give_up"
product = "IF"
events = ["POSITION"]
sources = ["ownership", "quantity", "reserve", "give"]
question = "可用张数能代表接收后的持仓吗？"
terms = "分向持仓 gross · 净仓 positions · 预留 reserved · 可用 available"
meaning = "预留减少可用量。确认后的账户持仓要另查同一时点的实际记录，其他交易也可能改变数量。"
evidence = "实际读回要有来源。只在同范围、账户、合约系列、方向、单位、口径与观察时点完全相符时计算实际减预期。"
insufficient = "计划、预期、申请终态和可用量均不能替代持仓读回。数值相符不能证明变动全由本次转出引起。"
conflict = "同口径同时点的实仓读数矛盾时保留各条引文，不选值或给出唯一差额。"
positive = "同一账户及合约的收盘多仓预期 6 张，独立读回 7 张，实际减预期为 +1 张。"
negative = "此前持有 10 张，预留 4 张，可用 6 张。不能据此断言已剩 6 张。"
remove = "删掉收盘读回，只剩预期和此前数量，收盘实际值与差额均未知。"
change = "补充净仓和分向仓来源、同口径复算条件及实仓冲突处理。"
validator = "position_difference"
test = "test_available_lots_do_not_prove_a_holding"

[[rules]]
id = "CCD-01"
version = "0.1.1"
replaces = "0.1.0"
status = "DRAFT"
entity = "batch_check"
operation = "ccd"
product = "IF"
events = ["CCD_STATUS", "CCD_BLOCKERS"]
sources = ["cycle", "platform", "cross", "check"]
question = "目标在等待，上游检查失败，能否连接两者？"
terms = "当日批次 CCD · 等待 WAITING · 就绪检查失败 CHECKING_FAILED · 处理失败 FAILED"
meaning = "谁在等待、谁检查失败，分别以各自的状态记录为准。只有同轮目标的阻塞明细或明确关系才把两者连起来。"
evidence = "按行、列或子句核对主体，在同一业务日、周期、修订、目标和检查号下，核对 WAITING 及明示的阻塞项。"
insufficient = "同秒出现、表格相邻或示例依赖不证明实际阻塞。检查失败不能改写为处理失败，也不能套在另一任务上。"
conflict = "同一轮目标状态矛盾时保留各条引文，停止选择状态及解释其等待原因。"
positive = "IF 第四轮 WAITING，阻塞项为 FO:CHECKING_FAILED。该轮明细将 FO 就绪检查失败列为阻塞项。即使检查通过，FO 处于 PROCESSING 时仍会阻塞。解除这项依赖须 FO 在本修订达到 COMPLETED，其他门槛另核。"
negative = "两行分别记录 IF WAITING 和 FO CHECKING_FAILED。只支持两项状态。"
remove = "删掉同轮关系，保留 IF 和 FO 各自读回，补查该轮 IF 阻塞明细。"
change = "明确表格、分行、合行的主体归属和建立关系的必要条件。"
validator = "explain_check"
test = "test_waiting_and_failed_rows_need_an_explicit_link"

[[rules]]
id = "CCD-02"
version = "0.1.0"
replaces = "无"
status = "DRAFT"
entity = "batch_check"
operation = "ccd"
product = "IF"
events = ["CCD_BLOCKERS"]
sources = ["wait", "platform", "check"]
question = "时间门与上游能同时阻塞吗？换一轮还成立吗？"
terms = "检查号 attempt · 时间门 TIME · 阻塞明细 blockers · 覆盖范围 coverage"
meaning = "同轮可列多个阻塞项。前轮清单不能说明下一轮仍在等待什么，也不能证明原限制已解除。"
evidence = "用目标自己的显式轮次绑定。完整清单明确为空才记空。部分可见只列所见，另标不完整。拒读和缺记录分别说明。"
insufficient = "同秒或打印顺序不能替代检查号，不能推算等待时长。未见 TIME 不能单独证明时间门已解除。"
conflict = "同一轮的完整清单互相矛盾时保留各份，暂不选择。WAITING 配明确空清单时同时报告两项并要求核对。"
positive = "第六轮列 TIME 和 FO:SCHEDULED。两项均保留。第七轮完整清单仅列 FO:SCHEDULED，只描述这次列项。"
negative = "第六、七轮时间相同，不能合并或把第六轮的 TIME 填入第七轮。"
remove = "去掉第七轮清单，保留第七轮显式状态，阻塞项未知。"
change = "补充并存阻塞、完整空表、缺失、拒读、部分与冲突的区别。"
validator = "explain_check"
test = "test_only_same_round_blockers_count_and_coverage_survives"

[[rules]]
id = "CCD-03"
version = "0.1.1"
replaces = "0.1.0"
status = "DRAFT"
entity = "batch_check"
operation = "ccd"
product = "IF"
events = ["CCD_BLOCKERS"]
sources = ["cycle", "wait", "platform", "check", "open", "correction"]
question = "明细写了上游已完成，当前依赖解除了吗？"
terms = "批次修订 revision · 已完成 COMPLETED · 已调度 SCHEDULED"
meaning = "旧修订完成不能释放当前依赖。阻塞项所列的是目标检查时记录的上游值。SCHEDULED 还可能是缺省值。"
evidence = "分别核对目标回执修订和上游独立记录的修订。上游有自己的检查序号，不套用目标序号。"
insufficient = "FO:COMPLETED 本身不证明版本错配。缺版本时只引述明细，不推断旧版、上游最新状态或独立 FO 读回。"
conflict = "上游同版独立读回与阻塞记录不符，先核对是否同一观察时点。不可比时分别保留，不据此解除依赖。"
positive = "手写修订边界例。目标修订 9 等待，明细列 FO:COMPLETED。另见 FO 修订 8 已完成，旧版读回不能解除修订 9 的阻塞。"
negative = "明细写 FO:SCHEDULED，缺少独立 FO 回执，无法确认实际已调度。"
remove = "删去 FO 修订号，仍能说明目标清单，但不再能确认 FO 记录属于旧版。"
change = "区分上游独立读回与清单默认值，加入未明修订的限制。"
validator = "dependency_revision"
test = "test_old_completion_does_not_clear_a_new_revision"

[[rules]]
id = "CCD-04"
version = "0.1.0"
replaces = "无"
status = "DRAFT"
entity = "batch_check"
operation = "ccd"
product = "IF"
events = ["CCD_STATUS", "CCD_BLOCKERS"]
sources = ["platform", "wait", "check"]
question = "只要列出阻塞项，目标就处于等待吗？"
terms = "暂停 SUSPENDED · 取消 CANCELLED · 处理中 PROCESSING · 已调度 SCHEDULED"
meaning = "先读目标本轮显式状态，再列阻塞项。暂停、取消或已调度可以与非空清单同时出现。"
evidence = "所属目标、检查轮次和显式状态相符才描述其状态。只有明确 WAITING 才结合本轮明细解释等待。"
insufficient = "单有阻塞项不填 WAITING。不能据此推断具体失败校验项、后续恢复、时长或根因。"
conflict = "同轮目标状态不一致时并列各自引文，停止选择。不同轮分别说明。"
positive = "IF 第五轮 SUSPENDED，明细列 TIME。可说目标暂停且清单列有时间门。"
negative = "把 SUSPENDED 换成 CANCELLED 时仍可有 TIME，须报告取消。"
remove = "去掉目标状态只引述清单，不能说 IF 在等待。"
change = "补入调度与取消的例外，明确状态矛盾时不替目标择一。"
validator = "explain_check"
test = "test_blockers_never_override_explicit_target_status"
'''
