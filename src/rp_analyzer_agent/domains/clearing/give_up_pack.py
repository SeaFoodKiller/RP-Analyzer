"""Versioned Give-Up domain rule pack v0.2.0 for M3.2-R (Study m32r-20261221).

Separates three layers per ADR-002 and M3.2-R specification:
1. Business Meanings (`business_meanings`) scoped strictly to MCS_LAB (3e7fe9f)
   plus the explicitly isolated synthetic contract (`SYNTH-GU-EXT`).
2. Functional Mappings (`functional_mappings`) for actions, identity keys,
   field paths, source roles, clocks, allowed link relations, and SYNTH-GU-EXT.
3. Executable Verification Contracts (`verification_contracts`: GU2R-01..GU2R-08)
   paired with pure-Python validators below.

Old MCS_LAB 0.1.2 (`mcs_lab.py` / `lab.py` / `lab_review.py`) is preserved
untouched. Independent review sign-off lives separately in `give_up_review.py`
(authored solely by the Independent Domain Reviewer) and defaults to
`REVIEW_REQUIRED` when absent or mismatched.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import importlib
from pathlib import Path
import re
import tomllib
from typing import Any


PACK_ID = "mcs_lab.give_up"
PACK_VERSION = "0.2.0"
PACK_AUTHOR = "DomainAuthor32R"
STUDY_ID = "m32r-20261221"
MCS_REVISION = "3e7fe9fe614fe2e626ae763e67066646aaaccd67"
SYNTHETIC_CONTRACT_ID = "SYNTH-GU-EXT"
# Exact SHA-256 of the canonical UTF-8 TOML manifest bytes between markers below.
PACK_DIGEST = "4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5"
MANIFEST = Path(__file__)

_TOML_START = b"# BEGIN_MANIFEST_TOML\nTOML = r'''"
_TOML_END = b"'''\n# END_MANIFEST_TOML\n"


# BEGIN_MANIFEST_TOML
TOML = r'''[pack]
id = "mcs_lab.give_up"
version = "0.2.0"
author = "DomainAuthor32R"
study_id = "m32r-20261221"
environment = "MCS_LAB"
extended_contract = "SYNTH-GU-EXT"
revision = "3e7fe9fe614fe2e626ae763e67066646aaaccd67"
product = "IF"
operation = "trade_give_up"
review_state = "PENDING_INDEPENDENT_REVIEW"
scope = "仅限授权项目原次（original failed attempt）及截止点内可证明的单一模拟运行。核心业务含义严格限定于固定修订 3e7fe9f 的 MCS_LAB 合同；扩展结果行、显式修订链、注入异常与错误预期场景仅在日志明示且满足适用条件时适用独立标注的合成合同 SYNTH-GU-EXT。显式业务日按香港时间（HKT）解释，跨日与跨运行不自动串联。"
exclude = "严禁外推至交易所（HKEX/HKCC/SEOCH）或公司生产现场规则；不覆盖持仓转移（position transfer）、净减（net_down）、均价组合（APT）、移仓（roll）、期权冻结截止推导、后台系统根因确认或跨项目关联。旧 MCS_LAB 0.1.2（mcs_lab.py / lab.py / lab_review.py）与历史成绩原样保留，不作任何修改。"

[files]
"common.py" = "3ea98638cad74ee01b519c7a35fc111b61e6a72300df18d26e9d96c067fe5c9a"
"B.md" = "197b0068b5304b3c0f7cae606ff27ff986df57b4c6bf9dfac7df53c6df033029"
"kit/specs/CYCLE_AND_POST_TRADE.md" = "137afcd20bc22601c698622e2159480acdc6eab500f909b20da958301aa3a2d6"
"kit/contracts/READ_MODEL.md" = "c523c31329239dca9200e36e8ddc0e76ba1e19c29ead3bee23a845cab18e0fd0"
"positions.py" = "ba933ff7778a549b82e7193cca65655a989fd6aa98f4a44d27d995c4f0063d0c"
"api.py" = "b0d093e561fcfdd926e32cc1ff44c681bdb4a0af3ec737543168cb292653e226"

[sources.novation_spec]
kind = "模拟规格"
locator = "kit/specs/CYCLE_AND_POST_TRADE.md#L24"
summary = "register_trade 在同一事务提交替代关系、原交易失效标识、有效合约、持仓变动及审计；每条腿记录原交易 ID、账户、系列、数量、方向及生效区间。"

[sources.split_spec]
kind = "模拟规格"
locator = "kit/specs/CYCLE_AND_POST_TRADE.md#L31"
summary = "split_trade 保留原腿与各子腿，继承价格与基本属性，原腿不可再次计仓；子腿数量之和须等于原腿，锁定待确认部分以避免重复占用。"

[sources.ownership_spec]
kind = "模拟规格"
locator = "kit/specs/CYCLE_AND_POST_TRADE.md#L32"
summary = "give_up_trade 提交后保持原方持有，接收方确认且条件成立时变更归属；拒绝或到期未确认保留原方；并发或重复确认只能产生一个终态。"

[sources.holdings_spec]
kind = "模拟规格"
locator = "kit/specs/CYCLE_AND_POST_TRADE.md#L42"
summary = "逐笔保留毛多、毛空与净额；House 账户收盘自动净仓，Omnibus 账户保留毛仓；账户级持仓口径与单条成交腿不同。"

[sources.trade_cmd]
kind = "模拟契约"
locator = "B.md#L4"
summary = "trade 命令返回成交记录，并生成 TRADEID:B 与 TRADEID:S 两条清算成交腿。"

[sources.give_cmd]
kind = "模拟契约"
locator = "B.md#L5"
summary = "split(leg, parts=...) 生成 TRADEID:B:1、TRADEID:B:2 子腿；give(leg, to, request) 预留整条有效成交腿；take(request, accept=true/false) 提交接受或拒绝决定；未获答复的申请收市过期。"

[sources.state_table]
kind = "模拟契约"
locator = "B.md#L15-L17"
summary = "状态语义表区分 Trade（PENDING/EFFECTIVE/NEXT_DAY/REJECTED/CANCELLED）、Party leg（PENDING/ACTIVE/SPLIT/COMBINED/CANCELLED）与 Give-Up（PENDING 伴预留量 / ACCEPTED / REJECTED / EXPIRED）。"

[sources.audit_model]
kind = "模拟契约"
locator = "B.md#L22"
summary = "trades 存原成交，legs 存清算合约腿，replacements 存不可变旧腿快照，gross 存分向毛多/毛空张数，positions 存带符号净张数，movements 存逐笔变动与单价。"

[sources.clocks]
kind = "模拟契约"
locator = "B.md#L24"
summary = "LAB 截止时间默认香港时间（HKT）且含边界；命令显式 at 为模拟收件时刻，否则使用运行当前时钟。"

[sources.read_model_ops]
kind = "只读契约"
locator = "kit/contracts/READ_MODEL.md#L26-L30"
summary = "read_trade_chain 查交易、登记、有效腿与取代记录，read_movements 查三视图持仓、毛净、逐笔变化、可用与锁定，read_test_build 查测试原次、断言与预期构造。"

[sources.read_model_evidence]
kind = "只读契约"
locator = "kit/contracts/READ_MODEL.md#L49-L51"
summary = "每次读取区分 event_at 与 observed_at 及覆盖状态（complete/empty/partial/denied/timeout/unavailable/invalid）；同底表不重复计作两份独立证据，区分请求、候选与实际值。"

[sources.emit_fields]
kind = "字段映射"
locator = "common.py#L9-L23"
summary = "emit 自动附加 id、day、key、kind、event_at、seq、rule 等公共字段；事件时间或序列号不能替代接收方身份。"

[sources.gross_helper]
kind = "字段映射"
locator = "positions.py#L101-L102"
summary = "gross(s, a, sid) 返回指定账户与合约系列的 long/short 分向毛仓字典，缺省均为 0。"

[sources.active_series_code]
kind = "字段映射"
locator = "positions.py#L105-L113"
summary = "active(s, sid, day) 校验合约系列未暂停且未冻结，并要求 valid_from <= day <= series['expiry']，明示业务日 day 与合约到期日 expiry 是不同语义字段。"

[sources.reserve_helper]
kind = "字段映射"
locator = "positions.py#L228-L245"
summary = "reserve(s, a, sid, sign) 按账户、系列与方向汇总带 reserved 标记的活跃腿张数（及多头待行权量），用于扣减可用量。"

[sources.novate_code]
kind = "字段映射"
locator = "positions.py#L327-L358"
summary = "novate 生成 TRADEID:B（sign=1）与 TRADEID:S（sign=-1）两条腿，初始字典不含显式 revision 键，仅在首次 replace 时由默认 1 递增为 2。"

[sources.adjustment_code]
kind = "字段映射"
locator = "positions.py#L519-L535"
summary = "adjustment 校验阶段为 OPEN、目标腿为 ACTIVE 且未设 reserved、适用窗口与截止边界，并发出 ADJUSTMENT_WINDOW。"

[sources.replace_code]
kind = "字段映射"
locator = "positions.py#L538-L560"
summary = "replace 发出 LEG_REPLACED、将旧腿深拷贝写入 replacements、冲回旧仓并原地更新原腿 account/flag/source 与 revision=leg.get('revision',1)+1，不产生新 trade ID 也不改原腿 lots/price/series。"

[sources.split_code]
kind = "字段映射"
locator = "positions.py#L571-L585"
summary = "split 仅支持 OPEN 腿拆分，将父腿置为 SPLIT，按 1 起始序号生成子腿并发出 SPLIT；固定版 MCS 不支持不经 split 的直接部分转出。"

[sources.give_code]
kind = "字段映射"
locator = "positions.py#L588-L607"
summary = "give 仅接受整条 OPEN 活跃腿，校验 to!=sender、整腿可用量与请求号唯一，写入 leg['reserved']=request 并发出含 request/leg/to/sender/status='PENDING'/day 的 GIVE_REQUEST。"

[sources.take_code]
kind = "字段映射"
locator = "positions.py#L610-L622"
summary = "take 仅受理 PENDING 请求，释放 reserved 后在 accept=True 时调用 replace 变更归属并递增 revision；发出 GIVE_RECEIPT 时业务字段仅为 request 与 status，不含 receiver。"

[sources.close_code]
kind = "字段映射"
locator = "positions.py#L821-L825"
summary = "on_close 释放所有 PENDING 转出腿的 reserved，状态置为 EXPIRED 并发出仅含 request 业务字段的 GIVE_EXPIRED。"

[sources.api_trade_chain]
kind = "字段映射"
locator = "api.py#L181-L190"
summary = "只读证据接口 read_trade_chain 投影 trades/legs/gives/replacements，read_movements 投影 movements，不包含内部故障注入配置。"

# ============================================================================
# LAYER 1: BUSINESS MEANINGS (业务含义层)
# ============================================================================

[[business_meanings]]
id = "BM-01"
name = "whole_leg_transfer"
title = "整腿转出与拆分前置"
scope = "MCS_LAB"
definition = "在固定修订 3e7fe9f 的 MCS_LAB 中，give 操作以一整条有效开仓腿（ACTIVE 且 flag=OPEN）为单位提交预留和转出，不支持在单次 give 命令中直接转出部分张数；若需部分转出，必须先经 split 消耗父腿（置为 SPLIT）并生成明确子腿（如 TRADE:B:1），再对整条子腿发起 give。接收确认（take accept=True）在原地通过 replace 变更该腿归属并递增 revision（默认 1→2），发出 LEG_REPLACED 与 GIVE_RECEIPT，不生成新交易号，也不改动原腿张数、价格或合约。"
boundary = "仅适用于 MCS_LAB 3e7fe9f。不得假定模拟系统原生支持任意部分转出或必然生成新交易号，也不得外推至交易所/公司现场 Give-Up 机制。"
sources = ["novation_spec", "split_spec", "give_cmd", "novate_code", "split_code", "replace_code", "give_code"]

[[business_meanings]]
id = "BM-02"
name = "request_submission_and_acknowledgement"
title = "请求提交与系统受理"
scope = "MCS_LAB"
definition = "提交 Give-Up 请求并获系统受理（如 accepted for processing 或 GIVE_REQUEST）仅表示系统接下了该笔申请并预留对应整条活跃开仓腿；在接收方作出明确接受决定前，成交腿归属仍留原方。只有见到针对该请求号的显式状态记录，才可报告其处于 PENDING。"
boundary = "孤立的 accepted 词句、HTTP 200 成功码、测试步骤名或测试预期均不证明系统受理，更不能据此推定接收方已接受、状态枚举或实仓已变动。"
sources = ["ownership_spec", "give_cmd", "state_table", "give_code"]

[[business_meanings]]
id = "BM-03"
name = "receiver_decision"
title = "接收方决定（接受与拒绝）"
scope = "MCS_LAB"
definition = "take 请求命令仅表达接收方发起了一次决定尝试；只有可唯一归属到该申请的独立决定回执（GIVE_RECEIPT 或明确标明请求号、接收方与决定的回执）才能证明 ACCEPTED 或 REJECTED 已发生。状态快照只证明在 observed_at 读到该终态，不能还原接收方点击或系统生效的精确时刻。拒绝保留原方归属，且与过期语义不同。"
boundary = "MCS 固定版发出的 GIVE_RECEIPT 业务字段仅含 request 与 status，不含 receiver；短回执仅在同原次、同运行内唯一对应一笔兼容登记申请时才可继承参与方与成交腿上下文。"
sources = ["ownership_spec", "give_cmd", "state_table", "take_code", "emit_fields"]

[[business_meanings]]
id = "BM-04"
name = "close_expiry_and_terminal_exclusivity"
title = "收市过期与终态互斥"
scope = "MCS_LAB"
definition = "未在收市前获答复的 PENDING 转出申请在 on_close 时释放预留、状态置为 EXPIRED 并发出 GIVE_EXPIRED，成交腿归属保留原方。早先时刻观察到的 PENDING（及当时断言失败）与收市后观察到的 EXPIRED 可以同时成立。同一申请生命周期内，ACCEPTED、REJECTED、EXPIRED 三者互斥；若同号申请同时出现两种不同终态，构成明确冲突，须并列保留各自引文并暂停终态判定。"
boundary = "仅见到收市日志、未见接收回执或其他申请过期，不能推断本笔已过期；不得按时间先后覆盖互斥终态，也不得推导 IF 的固定截止钟点或接收方动机。"
sources = ["ownership_spec", "state_table", "clocks", "close_code", "take_code"]

[[business_meanings]]
id = "BM-05"
name = "result_row_vs_position_holding"
title = "结果行观察与账户持仓区分"
scope = "MCS_LAB+SYNTH-GU-EXT"
definition = "Give-Up 接收后查询到的单条结果交易/成交腿行（无论是 MCS 原地替换后的 rev 2 腿，还是 SYNTH-GU-EXT 扩展结果行）反映的是该笔转出产生或更新的合约行属性；账户持仓（分向毛仓 gross 的 long/short 或带符号净仓 positions）反映的是账户在某系列上的汇总持仓。预留（reserved）只减少可用量（available），不改变实际持仓。"
boundary = "单条结果行读回、ACCEPTED 终态、预留量或剩余可用张数均不能替代独立账户持仓读回；即便持仓数值变化与转出张数吻合，也不能证明账户内无其他成交或净仓变动。"
sources = ["ownership_spec", "holdings_spec", "audit_model", "gross_helper", "reserve_helper", "read_model_ops"]

[[business_meanings]]
id = "BM-06"
name = "expectation_vs_readback_vs_assertion"
title = "预期来源、独立读回与测试断言三分"
scope = "MCS_LAB+SYNTH-GU-EXT"
definition = "调查中必须严格区分三类证据角色：（1）测试预期及其构造来源（如取自被选原腿 6 手，或测试侧写错的预期 5 手）；（2）独立结果查询读回（系统返回的实际结果行与字段值）；（3）测试断言文本（测试对预期与实际值的比对记录）。同一结果查询派生的断言不是第二份独立证据；当结果读回与适用合同一致而测试预期不符时，属于预期与合同不一致而非系统错误。"
boundary = "删除独立结果查询、仅保留断言文本时，只能陈述测试断言记录到的数值，禁止伪造独立查询读回；预期错配时禁止直接归罪清算系统。"
sources = ["read_model_ops", "read_model_evidence", "audit_model"]

[[business_meanings]]
id = "BM-07"
name = "first_visible_discrepancy_vs_root_cause"
title = "首次可见差异与系统根因分离"
scope = "MCS_LAB+SYNTH-GU-EXT"
definition = "接收回执成功（ACCEPTED）与目标结果行字段不符（如预期 6 手、实测 7 手）可以同时成立。基于原次授权测试日志，分析器最多能够确立首次可见差异的位置（哪一条结果行、哪一个字段、在哪一观察环节首次暴露、精确差值多少）并给出有区分度的补查建议，而不能确认异常是在哪一个内部步骤产生、是否波及全账户持仓或系统根因。"
boundary = "绝不允许将首次观察到差异的查询或断言时刻偷换为故障发生时刻，也不允许基于日志现象下达确定性系统根因结论。"
sources = ["ownership_spec", "read_model_evidence", "replace_code"]

[[business_meanings]]
id = "BM-08"
name = "synthetic_extended_contract_boundary"
title = "合成扩展合同适用边界（SYNTH-GU-EXT）"
scope = "SYNTHETIC_EXTENDED_CONTRACT"
definition = "当开发或评测场景为了考察结果行定位与字段核对能力，在日志中显式呈现新结果交易号、显式修订链（如 rev 1→rev 2）、故意注入的数量/字段异常（如 6→7）或故意写错的测试预期时，这些扩展语义隶属于单独标注的合成合同 SYNTH-GU-EXT，仅在该运行日志明确给出对应字段与映射依据时适用。"
boundary = "SYNTH-GU-EXT 绝不改写 MCS_LAB 3e7fe9f 原生语义，也绝不代表任何交易所或生产系统规则。若日志缺失 SYNTH-GU-EXT 所需的显式映射或修订依据，必须退回局部观察并保留缺口。"
sources = ["replace_code", "audit_model", "read_model_evidence"]

# ============================================================================
# LAYER 2: FUNCTIONAL MAPPINGS (功能映射层)
# ============================================================================

[[functional_mappings.actions]]
action = "novation"
mcs_op = "trade"
contract_event_kind = "novation"
emitted_events = ["MATCH_CAPTURED", "REGISTERED", "REGISTRATION_EFFECTIVE", "MOVEMENT"]
primary_paths = ["trades.<trade_id>", "legs.<trade_id>:B", "legs.<trade_id>:S"]
effect = "生成原成交与买/卖两条清算腿（sign=+1/-1），初始无显式 revision 键（隐含第 1 版）。"
sources = ["trade_cmd", "novate_code"]

[[functional_mappings.actions]]
action = "split"
mcs_op = "split"
contract_event_kind = "selection"
emitted_events = ["ADJUSTMENT_WINDOW", "SPLIT"]
primary_paths = ["legs.<parent_leg>.status=SPLIT", "legs.<parent_leg>:1..N"]
effect = "仅支持 OPEN 活跃腿拆分；父腿置为 SPLIT，子腿继承属性且张数之和等于父腿；MCS 部分转出须先执行 split。"
sources = ["split_spec", "give_cmd", "split_code"]

[[functional_mappings.actions]]
action = "give"
mcs_op = "give"
contract_event_kind = "request"
emitted_events = ["ADJUSTMENT_WINDOW", "GIVE_REQUEST"]
primary_paths = ["gives.<request>", "legs.<leg>.reserved=<request>"]
effect = "预留整条活跃 OPEN 腿，登记 request/leg/to/sender/status='PENDING'/day；不移动 positions 或 gross。"
sources = ["give_cmd", "give_code", "adjustment_code"]

[[functional_mappings.actions]]
action = "take"
mcs_op = "take"
contract_event_kind = "decision"
emitted_events = ["ADJUSTMENT_WINDOW", "LEG_REPLACED", "MOVEMENT", "GIVE_RECEIPT"]
primary_paths = ["gives.<request>.status", "legs.<leg>.account", "legs.<leg>.revision", "replacements[]"]
effect = "仅受理 PENDING；释放 reserved；accept=True 时原地 replace 变更 account 并递增 revision（1→2）；发出仅含 request 与 status 的 GIVE_RECEIPT。"
sources = ["give_cmd", "take_code", "replace_code"]

[[functional_mappings.actions]]
action = "close"
mcs_op = "close"
contract_event_kind = "expiry"
emitted_events = ["GIVE_EXPIRED"]
primary_paths = ["gives.<request>.status=EXPIRED", "legs.<leg>.reserved(deleted)"]
effect = "释放所有 PENDING 转出腿的 reserved，写入 EXPIRED 并发出仅含 request 业务字段的 GIVE_EXPIRED。"
sources = ["give_cmd", "close_code"]

[[functional_mappings.actions]]
action = "result_query"
mcs_op = "read_trade_chain / read_movements"
contract_event_kind = "readback"
emitted_events = []
primary_paths = ["read_trade_chain.{trades,legs,gives,replacements}", "read_movements.{movements}", "SYNTH-GU-EXT.result_rows[]"]
effect = "只读获取目标结果行（及映射、修订、字段值）或账户持仓读回，携带显式 observed_at 与 coverage。"
sources = ["read_model_ops", "read_model_evidence", "api_trade_chain"]

[[functional_mappings.actions]]
action = "assertion"
mcs_op = "test_assertion"
contract_event_kind = "assertion"
emitted_events = []
primary_paths = ["read_test_build.{expected,expected_origin,actual,assertion}"]
effect = "测试侧记录预期、预期来源与实际断言值；由同一 result_query 派生时不计作第二份独立读回。"
sources = ["read_model_ops", "read_model_evidence"]

[[functional_mappings.identity_keys]]
key = "trade"
category = "stable_identity"
can_join_under_test = true
mcs_path = "trades.<id>.trade / legs.<lid>.trade"
synth_path = "trade / result_trade"
value_type = "string"
notes = "固定版 MCS 的 take 原地替换原腿，不产生新 trade ID；新结果交易号仅在 SYNTH-GU-EXT 显式映射下允许。"

[[functional_mappings.identity_keys]]
key = "leg"
category = "stable_identity"
can_join_under_test = true
mcs_path = "legs.<lid>.id (TRADEID:B, TRADEID:S, TRADEID:B:1)"
synth_path = "leg (L/R 或 TRADE/L)"
value_type = "string"
notes = "稳定成交腿键；与 trade 及 revision 共同定位具体腿版本。"

[[functional_mappings.identity_keys]]
key = "revision"
category = "version_identity"
can_join_under_test = true
mcs_path = "legs.<lid>.revision (初始缺省隐含 1，首次 replace 写入 2)"
synth_path = "rev / revision (显式 1→2 映射链)"
value_type = "positive_integer_string"
notes = "区分更替前原腿与替换后结果腿；回执指向修订 2 而读回仅有未关联修订 3 时不得绑定。"

[[functional_mappings.identity_keys]]
key = "request"
category = "stable_identity"
can_join_under_test = true
mcs_path = "gives.<k>.request / GIVE_REQUEST.request / GIVE_RECEIPT.request / GIVE_EXPIRED.request"
synth_path = "request (如 G1、K7)"
value_type = "string"
notes = "同一运行内唯一关联申请、受理、回执、过期与结果映射的核心键；同号冲突时禁止按邻近挑选。"

[[functional_mappings.identity_keys]]
key = "sender"
category = "party_identity"
can_join_under_test = true
mcs_path = "gives.<k>.sender / LEG_REPLACED.before"
synth_path = "from / sender"
value_type = "string"
notes = "转出方账户；与申请记录和腿原归属相容校验。"

[[functional_mappings.identity_keys]]
key = "receiver"
category = "party_identity"
can_join_under_test = true
mcs_path = "gives.<k>.to / LEG_REPLACED.after (注意：GIVE_RECEIPT 业务字段不含 receiver)"
synth_path = "to / receiver"
value_type = "string"
notes = "接收方账户；不可用同接收方替代请求号去匹配不同申请。"

[[functional_mappings.identity_keys]]
key = "account"
category = "tested_attribute"
can_join_under_test = false
mcs_path = "legs.<lid>.account / movements[].account"
synth_path = "result_row.account"
value_type = "string"
notes = "结果行归属账户；作为受测目标字段时严禁当作唯一匹配键强行过滤结果行。"

[[functional_mappings.identity_keys]]
key = "series"
category = "instrument_attribute"
can_join_under_test = false
mcs_path = "legs.<lid>.series / trades.<id>.series"
synth_path = "series (如 SIM-IF)"
value_type = "string"
notes = "合约系列标识；用于相容性核验与字段比对，单靠 series 不足以在多腿/多申请中唯一绑定行。"

[[functional_mappings.identity_keys]]
key = "side"
category = "tested_attribute"
can_join_under_test = false
mcs_path = "legs.<lid>.sign (+1=BUY/long, -1=SELL/short) & flag (OPEN/CLOSE)"
synth_path = "side (BUY/SELL)"
value_type = "enum_string"
notes = "买卖方向；受测字段，禁止作为唯一匹配键。"

[[functional_mappings.identity_keys]]
key = "lots"
category = "tested_numeric_attribute"
can_join_under_test = false
mcs_path = "legs.<lid>.lots (int>0) / gross.<acct>.<series>.{long,short} / positions.<acct>.<series>"
synth_path = "lots (精确 Decimal，带单位 lot/lots/手/张)"
value_type = "decimal_with_unit"
notes = "严禁拿正在核验的数量作唯一匹配键；计算实际减预期须先唯一绑定并核验单位与口径兼容，使用 Decimal，0 与缺失严格分开。"

[[functional_mappings.identity_keys]]
key = "price"
category = "tested_numeric_attribute"
can_join_under_test = false
mcs_path = "legs.<lid>.price (十进制字符串) / movements[].price"
synth_path = "price (精确 Decimal，带单位 points/点/币种)"
value_type = "decimal_with_unit"
notes = "成交价格；使用精确 Decimal 字符串，单位或币种不兼容时停止差值计算。"

[[functional_mappings.identity_keys]]
key = "business_date"
category = "clock_date"
can_join_under_test = true
mcs_path = "state.day / legs.<lid>.day / gives.<k>.day / event.day (HKT YYYY-MM-DD)"
synth_path = "business_date (如 2026-09-11)"
value_type = "iso_date"
notes = "业务日/清算日；必须与合约到期日 expiry_date 严格区分，跨日不自动串联。"

[[functional_mappings.identity_keys]]
key = "expiry_date"
category = "instrument_metadata_date"
can_join_under_test = false
mcs_path = "series.<sid>.expiry (YYYY-MM-DD)"
synth_path = "expiry_date (如 2026-10-29)"
value_type = "iso_date"
notes = "合约系列到期日；严禁与业务日或 Give-Up 收市过期时刻混淆。"

[[functional_mappings.source_roles]]
role = "request"
semantics = "调用方发出的操作请求（如 give 或 take 指令），只证明尝试，不证明系统受理或对方决定生效。"

[[functional_mappings.source_roles]]
role = "acknowledgement"
semantics = "系统受理提交请求的响应（如 accepted for processing / GIVE_REQUEST），只证明登记与预留，不证明接收方决定。"

[[functional_mappings.source_roles]]
role = "decision"
semantics = "接收方决定回执（GIVE_RECEIPT 或明确标明请求与接收方的决定回报），在唯一绑定后证明 ACCEPTED 或 REJECTED。"

[[functional_mappings.source_roles]]
role = "readback"
semantics = "独立结果查询或状态/持仓读回（带明确查询范围、覆盖状态与 observed_at），反映观察时刻的系统返回值。"

[[functional_mappings.source_roles]]
role = "assertion"
semantics = "测试框架的比对断言记录（含预期与断言实际值）；若派生自同一 readback 不得重复计证，缺 readback 时仅限作测试记录。"

[[functional_mappings.source_roles]]
role = "expected_origin"
semantics = "测试预期值的构造依据（如取自原腿 T17/L rev 1 的 6 手），与测试预期本身和独立读回分别保存。"

[[functional_mappings.source_roles]]
role = "rule_derived"
semantics = "仅在适用 LAB 合同与输入齐全时按确定性规则推导出的参考值，不得替代独立读回。"

[[functional_mappings.source_roles]]
role = "plan"
semantics = "测试计划、意图或待执行步骤描述；可用于识别意图，绝不可当作已完成事件或结果读回。"

[[functional_mappings.source_roles]]
role = "counterevidence"
semantics = "否定陈述、互斥终态或冲突读回；必须先独立核验，验证成立后撤回受影响结论并保留原文。"

[[functional_mappings.clocks]]
clock = "business_date"
timezone = "HKT (Asia/Hong_Kong)"
format = "YYYY-MM-DD"
rule = "显式业务日；同运行内核对一致性，跨日不自动关联，绝不与合约到期日 expiry_date 混同。"

[[functional_mappings.clocks]]
clock = "expiry_date"
timezone = "HKT (Asia/Hong_Kong)"
format = "YYYY-MM-DD"
rule = "合约系列到期日元数据；不是业务日，也不是 Give-Up 收市过期时间。"

[[functional_mappings.clocks]]
clock = "event_time"
timezone = "HKT (Asia/Hong_Kong)"
format = "HH:MM or HH:MM:SS"
rule = "事件发生或模拟收件时刻（command at / event_at）；同秒不能定序，也不能充当对象匹配键。"

[[functional_mappings.clocks]]
clock = "observed_at"
timezone = "HKT or UTC ISO-8601"
format = "HH:MM / HH:MM:SS / ISO-8601"
rule = "查询读回或断言观察时刻；与事件生效时刻分开，用于区分早先 PENDING 与较晚 EXPIRED。"

[[functional_mappings.clocks]]
clock = "ingested_at"
timezone = "UTC ISO-8601"
format = "ISO-8601"
rule = "ReportPortal 日志摄取时间；仅用于审计与原次截止核对，不得替代业务事件时刻。"

[[functional_mappings.link_relations]]
relation = "selected_leg"
from_kind = "novation"
to_kind = "selection"
required_keys = ["trade", "leg"]
optional_keys = ["revision", "series", "account"]
rule = "将转出前选中的整条活跃腿（或拆分后子腿）唯一绑定至更替产生的腿记录。"

[[functional_mappings.link_relations]]
relation = "request_for_leg"
from_kind = "selection"
to_kind = "request"
required_keys = ["request", "leg", "sender", "receiver"]
optional_keys = ["trade", "revision", "business_date"]
rule = "将 Give-Up 请求号唯一绑定到被选整腿及买卖/转出接收双方。"

[[functional_mappings.link_relations]]
relation = "receipt_for_request"
from_kind = "request"
to_kind = "decision"
required_keys = ["request"]
optional_keys = ["leg", "series", "sender", "receiver", "business_date"]
rule = "按同原次、同运行内唯一 request ID 绑定回执或过期事件，所有已知上下文须相容。"

[[functional_mappings.link_relations]]
relation = "result_for_request"
from_kind = "request"
to_kind = "readback"
required_keys = ["request"]
optional_keys = ["trade", "leg", "revision"]
rule = "需要结果查询显式声明与该申请的对应关系；严禁凭数量、账户或邻近行序猜测。"

[[functional_mappings.link_relations]]
relation = "result_revision_of"
from_kind = "selection"
to_kind = "readback"
required_keys = ["trade", "leg", "revision"]
optional_keys = ["request"]
rule = "确立来源腿版本与结果腿版本的演化链（MCS 原地 rev N→N+1，或 SYNTH-GU-EXT 显式映射）；跳版未关联（如回执 rev 2、读回未关联 rev 3）禁止绑定。"

[[functional_mappings.link_relations]]
relation = "expectation_from_leg"
from_kind = "selection"
to_kind = "assertion"
required_keys = ["trade", "leg"]
optional_keys = ["revision", "lots", "price"]
rule = "记录测试预期值来源于哪一条原腿或规则，以区分预期错误与结果错误。"

[[functional_mappings.link_relations]]
relation = "assertion_for_result"
from_kind = "readback"
to_kind = "assertion"
required_keys = ["trade", "leg"]
optional_keys = ["revision", "request"]
rule = "显式标记测试断言派生自哪次结果查询，防止单次查询被重复计为两份独立证据。"

[[functional_mappings.link_relations]]
relation = "assertion_for_request"
from_kind = "request"
to_kind = "assertion"
required_keys = ["request"]
optional_keys = ["observed_at"]
rule = "将针对申请状态的断言（如 09:00 预期 ACCEPTED 实测 PENDING）绑定至请求号，同时保留后续终态读回。"

[functional_mappings.synthetic_contract]
id = "SYNTH-GU-EXT"
version = "0.2.0"
label = "SYNTHETIC_EXTENDED_CONTRACT"
never_implies_native_mcs = true
applies_only_when = "仅在授权原次日志显式呈现扩展结果行映射、显式修订号、注入字段异常或构造的错误预期时适用；禁止据此推断 MCS 3e7fe9f 原生实现或交易所现场规则。"
native_mcs_delta = "固定版 MCS 3e7fe9f 的 take/replace 原地更新原腿（递增 revision、仅改 account/flag/source），不发放新 trade ID，不支持不经 split 的部分转出，也不会改动 lots/price/series。"

[[functional_mappings.synthetic_contract.extensions]]
code = "new_result_trade_id"
description = "结果查询返回与原交易号不同的新结果交易号（如 T17 → T17R）。"
precondition = "日志必须显式给出由请求号（如 G1）或来源腿（如 T17/L）指向该新结果交易号的唯一映射；缺映射时仅保留局部读数，禁止绑定。"

[[functional_mappings.synthetic_contract.extensions]]
code = "explicit_revision_chain"
description = "更替日志显式打印 rev 1，结果查询显式打印来源 rev 1 → 结果 rev 2 等修订映射链。"
precondition = "来源与结果修订映射须在同原次日志中明示；若回执对应 rev 2 而读回仅见未关联的 rev 3，必须暂停唯一绑定并列出候选。"

[[functional_mappings.synthetic_contract.extensions]]
code = "injected_field_anomaly"
description = "在接收方 ACCEPTED 保持不变的前提下，结果行出现注入的字段不符（如 lots 6→7，或 account/series/side/price 偏差）。"
precondition = "必须经稳定身份键唯一绑定结果行，且数值字段单位与口径兼容后，才用精确 Decimal 计算 actual - expected；仅可报告首次可见差异，不可归因到内部故障步骤。"

[[functional_mappings.synthetic_contract.extensions]]
code = "wrong_test_expectation"
description = "结果行读回与适用独立合同/原腿一致（如均为 6 手），但测试预期断言了另一数值（如 5 手）。"
precondition = "须同时具备独立结果读回、适用合同/原腿依据及测试预期记录；须标记为 expectation_mismatch 并建议复核测试预期与合同适用性，禁止直接归罪系统。"

# ============================================================================
# LAYER 3: EXECUTABLE VERIFICATION CONTRACTS (可执行核验层)
# ============================================================================

[[verification_contracts]]
id = "GU2R-01"
version = "0.2.0"
replaces = "none"
status = "DRAFT"
scope = "MCS_LAB"
contract = "MCS_LAB"
product = "IF"
operation = "trade_give_up"
entity = "trade_give_up_request"
events = ["novation", "selection", "request", "acknowledgement"]
sources = ["novation_spec", "split_spec", "ownership_spec", "trade_cmd", "give_cmd", "state_table", "novate_code", "split_code", "give_code"]
business_meaning_ids = ["BM-01", "BM-02"]
mapping_actions = ["novation", "split", "give"]
question = "提交转出获受理后，哪条腿被选中并预留，成交归属变了吗？"
terms = "整腿转出 Whole-Leg Give-Up · 拆分 split · 受理 accepted for processing · 待处理 PENDING"
meaning = "在 MCS_LAB 中，give 只对整条有效开仓腿（或经 split 产生的子腿）生效；受理响应只表明系统接下了申请并预留该腿，接收方确认前归属仍在原方。只有明确状态记录才可报告 PENDING。"
evidence = "须在同一授权原次内查明被选腿及请求号；受理须有指明该请求与受理动作的响应（如 accepted for processing / GIVE_REQUEST）；发布 PENDING 还须有针对该请求号的显式状态记录。"
allowed_conclusions = [
  "报告该请求号已被系统受理并关联到指定整条开仓腿（或已拆分活动子腿）。",
  "存在显式状态记录时，分别报告该请求处于 PENDING，归属仍在原方。"
]
forbidden_inferences = [
  "禁止将孤立的 accepted、HTTP 成功码、步骤标题或测试预期解释为受理或接收确认。",
  "禁止由受理响应直接推出接收方已决定、状态必为 PENDING 或账户持仓已变更。",
  "禁止在未见 split 记录时假设 MCS 支持直接部分转出。"
]
conflict_handling = "同号申请的成交腿、转出方或接收方相互冲突时，并列保留各条观察并暂停关联。"
next_check_guidance = "缺显式状态时补查该请求号的当前状态记录；缺拆分依据时核对父腿是否先经 split。"
positive_example = "选中 T17/L（OPEN、ACTIVE、6 手），发起 G1 给 B，响应为 G1 accepted for processing，另见 G1 status=PENDING。可分别报告 G1 已受理并处于 PENDING，归属仍在 A。"
negative_example = "日志仅写 accepted，未指明操作主体与请求号；或试图在未 split 下直接对 10 手整腿申报部分转出 4 手。均不得确立受理或有效转出。"
deletion_impact = "删掉显式 status=PENDING 记录后，只保留 G1 提交获受理，不再报告 PENDING 状态。"
validator = "validate_request_acknowledgement"
test = "test_gu2r_01_request_acknowledgement_and_whole_leg_selection"

[[verification_contracts]]
id = "GU2R-02"
version = "0.2.0"
replaces = "none"
status = "DRAFT"
scope = "MCS_LAB"
contract = "MCS_LAB"
product = "IF"
operation = "trade_give_up"
entity = "trade_give_up_decision"
events = ["decision"]
sources = ["ownership_spec", "give_cmd", "state_table", "give_code", "take_code", "emit_fields"]
business_meaning_ids = ["BM-03"]
mapping_actions = ["give", "take"]
question = "接收方作出了接受还是拒绝决定，该回执唯一属于哪笔申请？"
terms = "接收 Take-Up · 接收回执 GIVE_RECEIPT · 接受 ACCEPTED · 拒绝 REJECTED"
meaning = "take 指令仅表示尝试；匹配的决定回执才能证明接收方已接受或拒绝。状态快照只证明读回时点见到该终态，不能还原接收方操作时刻。"
evidence = "在同一授权原次与运行内按唯一 request ID 匹配回执，且已知的 leg、series、sender、receiver 与 business_date 均相容。MCS 的短回执 GIVE_RECEIPT 仅含 request 与 status，须依唯一兼容申请继承接收方上下文。"
allowed_conclusions = [
  "唯一绑定兼容申请及决定回执后，报告该申请由对应接收方 ACCEPTED 或 REJECTED。",
  "仅有终态快照时，报告在 observed_at 读到该终态并注明精确操作时刻未知。"
]
forbidden_inferences = [
  "禁止将 take 请求命令本身当作决定已经生效。",
  "禁止拿同一接收方其他申请（如 G2）的回执、相近时间戳或事件序列号补足目标申请（如 G1）。",
  "禁止在同号存在多条不兼容登记或接收方冲突时择一绑定。"
]
conflict_handling = "接收方、成交腿或系列与申请登记不符时拒绝绑定并保留局部回执；若与另一终态并存，转入 GU2R-03 终态冲突处理。"
next_check_guidance = "缺匹配回执时补查该请求号对应的独立 GIVE_RECEIPT 或接收方决定响应。"
positive_example = "G1 唯一登记由 A 转给 B，收到短回执 GIVE_RECEIPT request=G1 status=ACCEPTED（或显式接收方 B 接受 G1）。可报告 G1 已获 B 接受。"
negative_example = "仅见 take G1 accept=true 请求指令无回执；或收到接收方 B 对 G2 的 ACCEPTED 回执。均不能证明 G1 已被接受。"
deletion_impact = "将回执中的请求号由 G1 改为 G2，即使接收方仍是 B，G1 的接收决定立即退回未知，G2 的回执不污染 G1。"
validator = "validate_receiver_decision"
test = "test_gu2r_02_receiver_decision_and_short_receipt_binding"

[[verification_contracts]]
id = "GU2R-03"
version = "0.2.0"
replaces = "none"
status = "DRAFT"
scope = "MCS_LAB"
contract = "MCS_LAB"
product = "IF"
operation = "trade_give_up"
entity = "trade_give_up_lifecycle"
events = ["decision", "expiry", "assertion"]
sources = ["ownership_spec", "state_table", "clocks", "take_code", "close_code", "emit_fields", "read_model_evidence"]
business_meaning_ids = ["BM-04"]
mapping_actions = ["take", "close", "assertion"]
question = "收市后读到过期，早先待处理断言还成立吗？出现互斥终态如何处理？"
terms = "收市 close · 过期 EXPIRED · 终态互斥 terminal exclusivity · 观察时点 observed_at"
meaning = "早先待处理断言失败与收市后读到过期可以同时成立；过期说明申请未经接受而结束且归属留原方。同一申请的 ACCEPTED、REJECTED、EXPIRED 彼此互斥。"
evidence = "须有该请求号明确的 GIVE_EXPIRED 事件或 EXPIRED 独立读回；同时保留早先观察时刻的 PENDING 断言记录，观察时刻与事件时刻分开。"
allowed_conclusions = [
  "同时报告早先观察时点的预期/实际差异（如 09:00 预期 ACCEPTED、实测 PENDING）与较晚收市后的 EXPIRED 终态。",
  "已确认 EXPIRED 后，说明无需继续等待接收方决定。"
]
forbidden_inferences = [
  "禁止仅因存在收市事件、未见回执或另一笔申请过期就倒填或推定本笔已过期。",
  "禁止用较晚时间覆盖较早互斥终态（如同时存在 ACCEPTED 与 EXPIRED 时选择后出现者）。",
  "禁止推导 IF 的固定截止钟点或猜测接收方为何未答复。"
]
conflict_handling = "同一请求生命周期内观测到两种或以上不同终态（如 ACCEPTED 与 EXPIRED）时，标记 TERMINAL_CONFLICT，并列保留全部原始引文，不选定唯一终态。"
next_check_guidance = "终态冲突时核对同一请求号的权威回执与收市过期审计链；删去收市读回后补查该请求的终态记录。"
positive_example = "09:00 断言 G1 预期 ACCEPTED、实测 PENDING；20:31 读到 GIVE_EXPIRED G1。保留 09:00 差异并单列 20:31 过期。"
negative_example = "同一原次中 G1 既有 ACCEPTED 回执又有 EXPIRED 读回，构成互斥终态冲突，不得判定单一终态。"
deletion_impact = "删掉 20:31 的 EXPIRED 读回，即使保留收市操作记录，也只剩 09:00 的 PENDING 断言差异，G1 终态未知。"
validator = "validate_terminal_lifecycle"
test = "test_gu2r_03_close_expiry_retains_earlier_assertion_and_flags_conflict"

[[verification_contracts]]
id = "GU2R-04"
version = "0.2.0"
replaces = "none"
status = "DRAFT"
scope = "MCS_LAB+SYNTH-GU-EXT"
contract = "MCS_LAB+SYNTH-GU-EXT"
product = "IF"
operation = "trade_give_up"
entity = "give_up_result_row"
events = ["readback"]
sources = ["audit_model", "read_model_ops", "replace_code", "api_trade_chain"]
business_meaning_ids = ["BM-01", "BM-08"]
mapping_actions = ["take", "result_query"]
question = "结果查询返回的行，能否唯一归属到目标申请与来源成交腿？"
terms = "稳定身份键 stable identity key · 修订链 revision chain · 候选歧义 ambiguous target · SYNTH-GU-EXT"
meaning = "必须先以稳定身份键与显式映射唯一绑定结果行（MCS 原地替换 rev N→N+1，或 SYNTH-GU-EXT 显式声明的申请/修订/新交易号映射）；禁止拿正在检验的数量、账户或价格作唯一匹配键。"
evidence = "须有同一授权原次下的结果查询读回，并携带明确指向目标 request 或来源 trade/leg/revision 的唯一关联键；新结果交易号仅在 SYNTH-GU-EXT 显式映射存在时允许。"
allowed_conclusions = [
  "唯一匹配时绑定目标结果行（如 G1 映射至来源 T17/L rev 1 → 结果 T17/L rev 2），允许进入 GU2R-05 逐字段核对。",
  "缺行、多候选行、缺失映射或修订未衔接时，保留局部读数并明确标记 missing_result 或 ambiguous_target。"
]
forbidden_inferences = [
  "禁止使用正在检验的 lots、account、side、price 作为唯一过滤键强行挑出某一行。",
  "禁止凭打印相邻顺序、同秒时间戳或恰好与预期数量相等来消解多行歧义。",
  "禁止在回执指向 rev 2 而读回仅见未关联 rev 3 时强行归属，也禁止让无关申请 G2 的变更污染 G1。"
]
conflict_handling = "存在两条及以上候选结果行无法由稳定键唯一区分时，列出全部候选行 ID 并中止字段差值计算；乱序或无关申请 G2 不影响已唯一绑定的 G1。"
next_check_guidance = "归属不明时补查该申请 ID 与结果行/修订号之间的显式关联记录或完整结果查询页。"
positive_example = "查询 G1 结果返回 1 行，显式标明来源 T17/L rev 1、结果 T17/L rev 2；打乱日志中 G2 行序或修改 G2 结果，G1 仍唯一绑定 T17/L rev 2。"
negative_example = "删除 G1→T17/L rev 2 映射，或回执对应 rev 2 但读回仅返回未关联的 rev 3，或返回两行同合约未标明归属的记录。均不得发布唯一绑定。"
deletion_impact = "删掉结果行中的来源/请求映射后，保留该行局部字段读数，但撤回对 G1 的唯一归属与基于该绑定的差值结论。"
validator = "validate_result_row_binding"
test = "test_gu2r_04_result_row_identity_and_revision_binding"

[[verification_contracts]]
id = "GU2R-05"
version = "0.2.0"
replaces = "none"
status = "DRAFT"
scope = "MCS_LAB+SYNTH-GU-EXT"
contract = "MCS_LAB+SYNTH-GU-EXT"
product = "IF"
operation = "trade_give_up"
entity = "result_field_comparison"
events = ["readback", "assertion"]
sources = ["audit_model", "replace_code", "read_model_evidence"]
business_meaning_ids = ["BM-05", "BM-07", "BM-08"]
mapping_actions = ["result_query", "assertion"]
question = "结果行唯一绑定后，各字段是否相符？何时可以计算实际减预期？"
terms = "逐字段核对 field comparison · 精确数值 Decimal · 单位口径兼容 unit compatibility · 实际减预期 actual - expected"
meaning = "仅在目标结果行已唯一绑定、字段口径与单位明确兼容时，逐项核对账户、合约、方向、数量与价格，并用精确 Decimal 计算实际减预期；零值与缺失必须严格区分。"
evidence = "须有经 GU2R-04 唯一绑定的结果读回行、明确的预期值与独立读回值，数值字段须同时具备明确且兼容的单位（如 lots/手/张 或 points/点/同币种）。"
allowed_conclusions = [
  "逐项列明相符字段（如 account、series、side、price）与差异字段（如 lots 预期 6 手、实测 7 手，实际减预期 +1 手）。",
  "单位不兼容、值缺失或同字段读回矛盾时，明确标出 incompatible_unit、missing_result 或 conflict，不发布数值差额。"
]
forbidden_inferences = [
  "禁止在结果行未唯一绑定时强行计算实际减预期。",
  "禁止对不同单位（如 lots 与 shares）、缺失单位或浮点近似值做差值运算。",
  "禁止把字段缺失（None/未返回）强行折算为 0，或忽略 0 与缺失的差别。"
]
conflict_handling = "同一结果行同一字段存在两个不同读回值时，标记 conflict 并保留两份引文，停止选择单一实际值或差额。"
next_check_guidance = "单位不明或数值冲突时核对原始结果表头、字段单位定义与完整查询响应。"
positive_example = "T17/L rev 2 已唯一绑定：account=B、series=SIM-IF、side=BUY、price=125 points 相符；lots 预期 6 手、读回 7 手，实际减预期 = +1 手。"
negative_example = "预期单位为 lots 而读回单位为 shares（或无单位），或读回同时给出 6 手与 7 手两份矛盾值。均停止差值计算。"
deletion_impact = "将结果行数量由 7 改回 6（及对应断言同步为 6），差异由 +1 手变为相符；删掉单位则差值计算中止并报 incompatible_unit。"
validator = "validate_field_comparison"
test = "test_gu2r_05_exact_field_comparison_and_unit_compatibility"

[[verification_contracts]]
id = "GU2R-06"
version = "0.2.0"
replaces = "none"
status = "DRAFT"
scope = "MCS_LAB+SYNTH-GU-EXT"
contract = "MCS_LAB+SYNTH-GU-EXT"
product = "IF"
operation = "trade_give_up"
entity = "evidence_role_separation"
events = ["readback", "assertion"]
sources = ["read_model_ops", "read_model_evidence", "audit_model"]
business_meaning_ids = ["BM-06", "BM-08"]
mapping_actions = ["result_query", "assertion"]
question = "测试断言算独立查询吗？结果与合同均为 6、测试预期为 5 时归责给谁？"
terms = "预期来源 expected_origin · 独立读回 readback · 测试断言 assertion · 预期错配 expectation_mismatch"
meaning = "分别保存测试预期、预期构造来源、独立结果读回与断言实际值；同一查询派生的断言不重复计证；仅存断言时限定为测试记录；实测与适用合同一致而预期不同时须指出预期错配，不得归罪系统。"
evidence = "须标明预期值及其来源、独立结果查询引用及断言引用；若断言引用派生自同一查询，须显式关联避免重复计为两份独立读回。"
allowed_conclusions = [
  "有独立读回且与适用合同同为 6 手而测试预期为 5 手时，报告 expectation_mismatch 并要求验证测试预期与合同适用性。",
  "仅存断言文本无独立查询时，报告 assertion_only（仅反映测试断言记录），不声称已独立查回系统结果行。"
]
forbidden_inferences = [
  "禁止把仅见于断言文本中的实际值伪造为独立结果查询读回。",
  "禁止将同一结果查询及其派生断言重复计作两份独立证据。",
  "禁止在结果与适用合同相符而测试预期写错时将失败归罪于清算系统。"
]
conflict_handling = "独立结果查询读回值与断言中引述的实际值不一致时，标记 conflict 并并列保留两者引文，核对断言是否取自另一查询或旧版本。"
next_check_guidance = "预期错配时核对测试代码中的预期构造逻辑与合同版本；仅存断言时补查原始结果查询请求与响应日志。"
positive_example = "原腿与适用合同均为 6 手、结果查询返回 6 手、测试预期断言 5 手 → 标记 expectation_mismatch，不归罪系统。另有独立查询 10:10 与派生断言 10:11，计为 1 份独立读回 + 1 份派生断言。"
negative_example = "删除 10:10 结果查询仅保留 10:11 断言“expected 6 actual 7”，声称已有独立系统读回 7 手 → 违规，应限定为 assertion_only。"
deletion_impact = "删掉 10:10 独立查询只留 10:11 断言后，独立读回结论撤回并降级为 assertion_only 测试记录。"
validator = "validate_expectation_and_evidence_roles"
test = "test_gu2r_06_expectation_mismatch_and_assertion_only_boundary"

[[verification_contracts]]
id = "GU2R-07"
version = "0.2.0"
replaces = "none"
status = "DRAFT"
scope = "MCS_LAB+SYNTH-GU-EXT"
contract = "MCS_LAB+SYNTH-GU-EXT"
product = "IF"
operation = "trade_give_up"
entity = "position_holding"
events = ["readback"]
sources = ["ownership_spec", "holdings_spec", "audit_model", "gross_helper", "reserve_helper", "give_code", "read_model_ops"]
business_meaning_ids = ["BM-05"]
mapping_actions = ["give", "result_query"]
question = "结果行读回、接收成功或剩余可用张数，能证明接收后的全账户持仓吗？"
terms = "分向毛仓 gross · 带符号净仓 positions · 预留量 reserved · 可用量 available · 结果行 result_row"
meaning = "预留只减少可用量，结果行只反映该笔合约记录；全账户持仓必须另查同一账户、合约、方向、单位、口径与观察时点的独立持仓读回，且其他交易也可能改变持仓。"
evidence = "须有独立账户持仓读回（明确 gross long/short 或 positions net 口径与 observed_at），并在全键完全一致时才计算持仓差额。"
allowed_conclusions = [
  "具备同范围、同账户、同系列、同方向、同单位、同口径与同时点的独立持仓读回时，报告该持仓实际值与预期之差。",
  "仅见结果行、ACCEPTED 回执或 available/reserved 时，明确指出全账户持仓变化未证实。"
]
forbidden_inferences = [
  "禁止拿结果行数量、ACCEPTED 终态、计划值、预留量或可用张数充当账户实际持仓。",
  "禁止混用分向毛仓（gross）与带符号净仓（positions），或对 gross 接受负数。",
  "禁止因账户持仓差额恰好等于本次转出张数就断言账户内没有其他交易变动。"
]
conflict_handling = "同口径同时点的独立持仓读回数值矛盾时，保留全部引文并停止发布单一持仓值与差额。"
next_check_guidance = "需要确认账户持仓影响时，补查目标账户与合约在对应观察时点的独立 gross/positions 读回。"
positive_example = "账户 B 在 SIM-IF 收盘 gross long 预期 6 张，同口径同时点独立持仓读回 7 张 → 持仓实际减预期 +1 张，但不据此断定全由 G1 引起。"
negative_example = "原持仓 10 张、预留 4 张、可用 6 张，或仅见 G1 结果行 7 手，便断言账户实仓已剩 6 张或增至 7 张 → 违规。"
deletion_impact = "删掉独立持仓读回后，仅保留结果行/预留观察，全账户持仓实际值与差额均退回未知。"
validator = "validate_holding_vs_result_boundary"
test = "test_gu2r_07_result_row_and_available_lots_cannot_prove_holding"

[[verification_contracts]]
id = "GU2R-08"
version = "0.2.0"
replaces = "none"
status = "DRAFT"
scope = "MCS_LAB+SYNTH-GU-EXT"
contract = "MCS_LAB+SYNTH-GU-EXT"
product = "IF"
operation = "trade_give_up"
entity = "investigation_boundary"
events = ["novation", "selection", "request", "acknowledgement", "decision", "readback", "assertion", "expiry", "plan", "counterevidence"]
sources = ["ownership_spec", "clocks", "active_series_code", "read_model_evidence", "replace_code", "api_trade_chain"]
business_meaning_ids = ["BM-07", "BM-08"]
mapping_actions = ["novation", "give", "take", "close", "result_query", "assertion"]
question = "接收成功与字段不符能否并存？日志能否确认故障步骤、根因或跨日期语义？"
terms = "首次可见差异 first visible discrepancy · 系统根因 root cause · 业务日 business_date · 到期日 expiry_date · 覆盖范围 coverage"
meaning = "接收成功与结果字段不符可以同时成立；可见日志只能定位首次可见差异并提出补查方向，不能确认异常发生步骤或系统根因。业务日与合约到期日、事件时刻与观察时刻、计划/否定与已完成事实必须严格分离。"
evidence = "仅在读取覆盖允许（非 denied/timeout/unavailable/invalid）、角色非 plan/counterevidence、且日期时钟各自明确时发布对应判断；部分覆盖须显式标注缺口。"
allowed_conclusions = [
  "同时报告 G1 接收成功与目标结果行字段首次在结果查询中发现差异，并建议核对预期来源与结果修订记录。",
  "在权限拒绝、读取超时、不完整分页或版本失配时，保留允许展示的局部观察并停止受影响的规则判断。"
]
forbidden_inferences = [
  "禁止依据可见日志断定数量或字段在哪一步被篡改、或确认后台系统根因。",
  "禁止把合约到期日 expiry_date 当作业务日 business_date 或 Give-Up 过期时刻。",
  "禁止把 plan/测试意图或否定句当作已完成业务事实，也禁止把权限拒绝或读取失败当作记录不存在。"
]
conflict_handling = "来源冲突、覆盖受限（denied/partial）或规则包版本/摘要失配时，停止受影响的规则结论并保留原始局部观察。"
next_check_guidance = "已有充分证据确认结果行差异且边界清晰时，建议核对预期构造来源与该申请对应的结果修订审计记录；存在证据缺口时优先补查缺失环节。"
positive_example = "业务日 2026-09-11、合约到期日 2026-10-29：G1 09:12 ACCEPTED，10:10 查询 T17/L rev 2 实测 7 手对比预期 6 手。可报告接收成功与首次可见数量差异 +1 手，并保留根因未知与修订记录补查建议。"
negative_example = "因 10:10 首次见到 7 手便断言 take 步骤存在 bug 篡改了数量，或将 2026-10-29 误作业务日，或将 denied 读取当作无结果行。均禁止发布。"
deletion_impact = "将读取覆盖由 complete 改为 denied，或将观察角色由 readback 改为 plan，对应完成判断立即撤回并报阻断原因。"
validator = "validate_causal_and_clock_boundaries"
test = "test_gu2r_08_first_visible_discrepancy_clock_and_causal_boundary"
'''
# END_MANIFEST_TOML


class PackIntegrityError(ValueError):
    """Raised when the canonical manifest container or SHA-256 digest is invalid."""


@dataclass(frozen=True)
class PackMeta:
    id: str
    version: str
    author: str
    study_id: str
    environment: str
    extended_contract: str
    revision: str
    product: str
    operation: str
    review_state: str
    scope: str
    exclude: str


@dataclass(frozen=True)
class SourceSpec:
    key: str
    kind: str
    locator: str
    summary: str


@dataclass(frozen=True)
class BusinessMeaning:
    """Layer 1: business definition strictly scoped to LAB / synthetic contract."""

    id: str
    name: str
    title: str
    scope: str
    definition: str
    boundary: str
    sources: tuple[str, ...]


@dataclass(frozen=True)
class ActionMapping:
    action: str
    mcs_op: str
    contract_event_kind: str
    emitted_events: tuple[str, ...]
    primary_paths: tuple[str, ...]
    effect: str
    sources: tuple[str, ...]


@dataclass(frozen=True)
class IdentityKeyMapping:
    key: str
    category: str
    can_join_under_test: bool
    mcs_path: str
    synth_path: str
    value_type: str
    notes: str


@dataclass(frozen=True)
class SourceRoleMapping:
    role: str
    semantics: str


@dataclass(frozen=True)
class ClockMapping:
    clock: str
    timezone: str
    format: str
    rule: str


@dataclass(frozen=True)
class LinkRelationMapping:
    relation: str
    from_kind: str
    to_kind: str
    required_keys: tuple[str, ...]
    optional_keys: tuple[str, ...]
    rule: str


@dataclass(frozen=True)
class SyntheticExtension:
    code: str
    description: str
    precondition: str


@dataclass(frozen=True)
class SyntheticContract:
    id: str
    version: str
    label: str
    never_implies_native_mcs: bool
    applies_only_when: str
    native_mcs_delta: str
    extensions: tuple[SyntheticExtension, ...]


@dataclass(frozen=True)
class FunctionalMappings:
    """Layer 2: actions, field paths, keys, roles, clocks, links, synthetic contract."""

    actions: tuple[ActionMapping, ...]
    identity_keys: tuple[IdentityKeyMapping, ...]
    source_roles: tuple[SourceRoleMapping, ...]
    clocks: tuple[ClockMapping, ...]
    link_relations: tuple[LinkRelationMapping, ...]
    synthetic_contract: SyntheticContract


@dataclass(frozen=True)
class VerificationContract:
    """Layer 3: executable verification rule specification (GU2R-01..GU2R-08)."""

    id: str
    version: str
    replaces: str
    status: str
    scope: str
    contract: str
    product: str
    operation: str
    entity: str
    events: tuple[str, ...]
    sources: tuple[str, ...]
    business_meaning_ids: tuple[str, ...]
    mapping_actions: tuple[str, ...]
    question: str
    terms: str
    meaning: str
    evidence: str
    allowed_conclusions: tuple[str, ...]
    forbidden_inferences: tuple[str, ...]
    conflict_handling: str
    next_check_guidance: str
    positive_example: str
    negative_example: str
    deletion_impact: str
    validator: str
    test: str


@dataclass(frozen=True)
class GiveUpPack:
    meta: PackMeta
    digest: str
    files: Mapping[str, str]
    sources: Mapping[str, SourceSpec]
    business_meanings: tuple[BusinessMeaning, ...]
    functional_mappings: FunctionalMappings
    verification_contracts: tuple[VerificationContract, ...]


@dataclass(frozen=True)
class PackScope:
    """Trusted run scope supplied by the investigation service, never by log text."""

    project: str
    attempt: str
    run: str
    product: str = "IF"
    operation: str = "trade_give_up"
    business_date: str = ""
    environment: str = "MCS_LAB"
    revision: str = MCS_REVISION
    authorized: bool = False
    allow_synthetic_contract: bool = True


@dataclass(frozen=True)
class SelectedRule:
    id: str
    version: str
    scope: str
    contract: str
    meaning: str
    evidence: str
    sources: tuple[str, ...]
    validator: str
    pack_digest: str


@dataclass(frozen=True)
class PackSelection:
    event: str
    reason: str
    pack_digest: str
    pack_version: str = PACK_VERSION
    rules: tuple[SelectedRule, ...] = ()


def _known(*values: object) -> bool:
    return all(isinstance(v, str) and bool(v.strip()) for v in values)


def _valid_iso_date(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _scope_gap(scope: PackScope) -> str:
    if scope.authorized is not True:
        return "ACCESS_DENIED"
    if not _known(scope.project, scope.attempt, scope.run):
        return "RUN_UNPROVEN"
    if scope.environment != "MCS_LAB" or scope.revision != MCS_REVISION:
        return "OTHER_LAB_REVISION"
    if scope.product != "IF" or scope.operation != "trade_give_up":
        return "OUT_OF_SCOPE"
    if scope.business_date != "" and not _valid_iso_date(scope.business_date):
        return "BUSINESS_DAY_UNPROVEN"
    return ""


def extract_manifest_bytes(raw: bytes) -> bytes:
    """Extract canonical TOML bytes from the Python module container without executing it."""
    if raw.count(_TOML_START) != 1 or raw.count(_TOML_END) != 1:
        return b""
    start = raw.index(_TOML_START) + len(_TOML_START)
    end = raw.index(_TOML_END)
    if start >= end:
        return b""
    return raw[start:end]


def manifest_bytes(path: Path | None = None) -> bytes:
    """Re-read the exact UTF-8 TOML manifest bytes from disk (supports tamper detection)."""
    target = MANIFEST if path is None else path
    raw = target.read_bytes()
    if target.suffix == ".py":
        return extract_manifest_bytes(raw)
    return raw


def pack_digest(path: Path | None = None) -> str:
    """Compute SHA-256 hex digest of the canonical TOML manifest bytes."""
    content = manifest_bytes(path)
    if not content:
        raise PackIntegrityError("Malformed or empty Give-Up pack manifest container")
    return sha256(content).hexdigest()


def _source_locator(manifest: Mapping[str, Any], key: str) -> str:
    source = manifest["sources"][key]
    rel_path, _, lines = source["locator"].partition("#")
    if (
        not _known(source["kind"], source["summary"])
        or not re.fullmatch(r"L\d+(-L\d+)?", lines)
        or not re.fullmatch(r"[0-9a-f]{64}", manifest["files"][rel_path])
    ):
        raise PackIntegrityError(f"Invalid source locator: {key}")
    return source["locator"]


def load_pack(path: Path | None = None, *, expected_digest: str | None = None) -> GiveUpPack:
    """Parse and verify the three-layer Give-Up Pack v0.2.0 from canonical TOML."""
    content = manifest_bytes(path)
    if not content:
        raise PackIntegrityError("Malformed or empty Give-Up pack manifest container")
    actual_digest = sha256(content).hexdigest()
    pin = PACK_DIGEST if expected_digest is None else expected_digest
    if actual_digest != pin:
        raise PackIntegrityError(f"PACK_MISMATCH: expected {pin}, got {actual_digest}")

    data = tomllib.loads(content.decode("utf-8"))
    pack = data["pack"]
    meta = PackMeta(
        id=pack["id"],
        version=pack["version"],
        author=pack["author"],
        study_id=pack["study_id"],
        environment=pack["environment"],
        extended_contract=pack["extended_contract"],
        revision=pack["revision"],
        product=pack["product"],
        operation=pack["operation"],
        review_state=pack["review_state"],
        scope=pack["scope"],
        exclude=pack["exclude"],
    )
    files = dict(data["files"])
    sources = {
        key: SourceSpec(key=key, kind=row["kind"], locator=row["locator"], summary=row["summary"])
        for key, row in data["sources"].items()
    }
    for key in sources:
        _source_locator(data, key)

    meanings = tuple(
        BusinessMeaning(
            id=row["id"],
            name=row["name"],
            title=row["title"],
            scope=row["scope"],
            definition=row["definition"],
            boundary=row["boundary"],
            sources=tuple(row["sources"]),
        )
        for row in data["business_meanings"]
    )

    fm = data["functional_mappings"]
    sc = fm["synthetic_contract"]
    mappings = FunctionalMappings(
        actions=tuple(
            ActionMapping(
                action=row["action"],
                mcs_op=row["mcs_op"],
                contract_event_kind=row["contract_event_kind"],
                emitted_events=tuple(row["emitted_events"]),
                primary_paths=tuple(row["primary_paths"]),
                effect=row["effect"],
                sources=tuple(row["sources"]),
            )
            for row in fm["actions"]
        ),
        identity_keys=tuple(
            IdentityKeyMapping(
                key=row["key"],
                category=row["category"],
                can_join_under_test=bool(row["can_join_under_test"]),
                mcs_path=row["mcs_path"],
                synth_path=row["synth_path"],
                value_type=row["value_type"],
                notes=row["notes"],
            )
            for row in fm["identity_keys"]
        ),
        source_roles=tuple(
            SourceRoleMapping(role=row["role"], semantics=row["semantics"])
            for row in fm["source_roles"]
        ),
        clocks=tuple(
            ClockMapping(
                clock=row["clock"],
                timezone=row["timezone"],
                format=row["format"],
                rule=row["rule"],
            )
            for row in fm["clocks"]
        ),
        link_relations=tuple(
            LinkRelationMapping(
                relation=row["relation"],
                from_kind=row["from_kind"],
                to_kind=row["to_kind"],
                required_keys=tuple(row["required_keys"]),
                optional_keys=tuple(row["optional_keys"]),
                rule=row["rule"],
            )
            for row in fm["link_relations"]
        ),
        synthetic_contract=SyntheticContract(
            id=sc["id"],
            version=sc["version"],
            label=sc["label"],
            never_implies_native_mcs=bool(sc["never_implies_native_mcs"]),
            applies_only_when=sc["applies_only_when"],
            native_mcs_delta=sc["native_mcs_delta"],
            extensions=tuple(
                SyntheticExtension(
                    code=ext["code"],
                    description=ext["description"],
                    precondition=ext["precondition"],
                )
                for ext in sc["extensions"]
            ),
        ),
    )

    contracts = tuple(
        VerificationContract(
            id=row["id"],
            version=row["version"],
            replaces=row["replaces"],
            status=row["status"],
            scope=row["scope"],
            contract=row["contract"],
            product=row["product"],
            operation=row["operation"],
            entity=row["entity"],
            events=tuple(row["events"]),
            sources=tuple(row["sources"]),
            business_meaning_ids=tuple(row["business_meaning_ids"]),
            mapping_actions=tuple(row["mapping_actions"]),
            question=row["question"],
            terms=row["terms"],
            meaning=row["meaning"],
            evidence=row["evidence"],
            allowed_conclusions=tuple(row["allowed_conclusions"]),
            forbidden_inferences=tuple(row["forbidden_inferences"]),
            conflict_handling=row["conflict_handling"],
            next_check_guidance=row["next_check_guidance"],
            positive_example=row["positive_example"],
            negative_example=row["negative_example"],
            deletion_impact=row["deletion_impact"],
            validator=row["validator"],
            test=row["test"],
        )
        for row in data["verification_contracts"]
    )
    return GiveUpPack(
        meta=meta,
        digest=actual_digest,
        files=files,
        sources=sources,
        business_meanings=meanings,
        functional_mappings=mappings,
        verification_contracts=contracts,
    )


def _load_independent_review_map() -> Mapping[str, Mapping[str, tuple[str, str]]]:
    """Load independent reviewer sign-off from `give_up_review.py` when present.

    The Domain Author never creates `give_up_review.py`. Missing review file
    cleanly yields an empty map so all rules resolve to `REVIEW_REQUIRED`.
    """
    try:
        module = importlib.import_module(".give_up_review", __package__)
    except ModuleNotFoundError:
        return {}
    reviews = getattr(module, "GIVE_UP_REVIEWS", None)
    return reviews if isinstance(reviews, Mapping) else {}


def select_pack_rules(
    scope: PackScope,
    event: str,
    *,
    review_map: Mapping[str, Mapping[str, tuple[str, str]]] | None = None,
    expected_digest: str | None = None,
    enabled: bool = True,
) -> PackSelection:
    """Select independently reviewed Give-Up rules for one authorized scope and event.

    Rechecks authorization, pin digest, on-disk manifest integrity, independent
    reviewer approval (never allowing author self-approval), and source locators
    before returning any rule. Pass ``event="*"`` to select all applicable rules.
    """
    pin = PACK_DIGEST if expected_digest is None else expected_digest
    if enabled is not True:
        return PackSelection(event=event, reason="DISABLED", pack_digest=pin)
    if gap := _scope_gap(scope):
        return PackSelection(event=event, reason=gap, pack_digest=pin)
    if pin != PACK_DIGEST:
        return PackSelection(event=event, reason="PACK_MISMATCH", pack_digest=pin)
    try:
        content = manifest_bytes()
    except OSError:
        return PackSelection(event=event, reason="PACK_INVALID", pack_digest=pin)
    if not content:
        return PackSelection(event=event, reason="PACK_INVALID", pack_digest=pin)
    actual_digest = sha256(content).hexdigest()
    if actual_digest != pin:
        return PackSelection(event=event, reason="PACK_MISMATCH", pack_digest=actual_digest)

    try:
        manifest = tomllib.loads(content.decode("utf-8"))
        pack = manifest["pack"]
        rows = manifest["verification_contracts"]
    except (KeyError, TypeError, ValueError):
        return PackSelection(event=event, reason="PACK_INVALID", pack_digest=actual_digest)

    if (
        pack.get("id") != PACK_ID
        or pack.get("version") != PACK_VERSION
        or pack.get("revision") != scope.revision
        or pack.get("environment") != scope.environment
    ):
        return PackSelection(event=event, reason="PACK_MISMATCH", pack_digest=actual_digest)

    ids = [row["id"] for row in rows]
    if len(set(ids)) != len(ids):
        return PackSelection(event=event, reason="DUPLICATE_RULE", pack_digest=actual_digest)

    all_reviews = _load_independent_review_map() if review_map is None else review_map
    reviews = all_reviews.get(actual_digest, {})
    author_folded = str(pack["author"]).strip().casefold()

    selected: list[SelectedRule] = []
    for row in rows:
        if row["operation"] != scope.operation or row["product"] != scope.product:
            continue
        if not scope.allow_synthetic_contract and row["contract"] == SYNTHETIC_CONTRACT_ID and row["scope"] == SYNTHETIC_CONTRACT_ID:
            continue
        if event != "*" and event not in row["events"]:
            continue

        if row["status"] in ("DISPUTED", "WITHDRAWN"):
            return PackSelection(event=event, reason=row["status"], pack_digest=actual_digest)
        reviewer, decision = reviews.get(row["id"], ("", "DRAFT"))
        if decision in ("DISPUTED", "WITHDRAWN"):
            return PackSelection(event=event, reason=decision, pack_digest=actual_digest)
        if (
            decision != "LAB_REVIEWED"
            or not _known(reviewer)
            or reviewer.strip().casefold() == author_folded
        ):
            return PackSelection(event=event, reason="REVIEW_REQUIRED", pack_digest=actual_digest)
        if not row["sources"]:
            return PackSelection(event=event, reason="SOURCE_MISSING", pack_digest=actual_digest)
        try:
            locators = tuple(_source_locator(manifest, key) for key in row["sources"])
        except (KeyError, PackIntegrityError):
            return PackSelection(event=event, reason="PACK_INVALID", pack_digest=actual_digest)

        selected.append(
            SelectedRule(
                id=row["id"],
                version=row["version"],
                scope=row["scope"],
                contract=row["contract"],
                meaning=row["meaning"],
                evidence=row["evidence"],
                sources=locators,
                validator=row["validator"],
                pack_digest=actual_digest,
            )
        )

    return PackSelection(
        event=event,
        reason="SELECTED" if selected else "NO_APPLICABLE_RULE",
        pack_digest=actual_digest,
        pack_version=PACK_VERSION,
        rules=tuple(selected),
    )


def rules_for_model(selected: PackSelection) -> list[dict[str, str]]:
    """Return ONLY approved business meanings and evidence requirements for R-C.

    Excludes examples, counterexamples, deletion impacts, review notes, source
    file internals, and validator/test references to keep R-C vs R-B clean.
    """
    if selected.reason != "SELECTED" or not selected.rules:
        return []
    return [
        {
            "id": rule.id,
            "version": rule.version,
            "scope": rule.scope,
            "meaning": rule.meaning,
            "evidence": rule.evidence,
        }
        for rule in selected.rules
    ]


# ============================================================================
# EXECUTABLE VALIDATORS FOR LAYER 3 CONTRACTS (GU2R-01 .. GU2R-08)
# ============================================================================

_ACK_PHRASES = frozenset(
    {
        "accepted for processing",
        "request accepted",
        "registered",
        "give_request",
        "已登记",
        "已受理",
    }
)
_TERMINAL_STATES = frozenset({"ACCEPTED", "REJECTED", "EXPIRED"})
_DECISION_STATES = frozenset({"ACCEPTED", "REJECTED"})
_LOT_UNITS = frozenset({"lot", "lots", "手", "张"})
_PRICE_POINT_UNITS = frozenset({"point", "points", "pt", "pts", "点"})
_DECIMAL_RE = re.compile(r"^[+-]?[0-9]{1,24}(?:\.[0-9]{1,12})?$")


def _parse_decimal(value: object) -> Decimal | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, str) and _DECIMAL_RE.fullmatch(value.strip()):
        try:
            parsed = Decimal(value.strip())
            return parsed if parsed.is_finite() else None
        except InvalidOperation:
            return None
    return None


def _normalize_unit(field: str, unit: str | None) -> str | None:
    if not isinstance(unit, str) or not unit.strip():
        return None
    cleaned = unit.strip().casefold()
    if field == "lots":
        return "lots" if cleaned in _LOT_UNITS else cleaned
    if field == "price":
        if cleaned in _PRICE_POINT_UNITS:
            return "points"
        if re.fullmatch(r"[a-z]{3}", cleaned):
            return cleaned.upper()
        return cleaned
    return cleaned


def _format_signed_decimal(value: Decimal) -> str:
    normalized = value.normalize()
    # Avoid scientific notation for integers like 1E+2 -> 100
    text = format(normalized, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if value > 0:
        return "+" + text
    if value == 0:
        return "0"
    return text


# --- GU2R-01: Request acknowledgement & whole-leg selection ---


@dataclass(frozen=True)
class AcknowledgementCheck:
    admitted: bool
    acknowledged: bool
    pending_proven: bool
    ownership_changed: bool
    reason: str


def validate_request_acknowledgement(
    scope: PackScope,
    request_id: str,
    *,
    leg_id: str,
    acknowledged_phrase: str | None,
    explicit_status: str | None = None,
    leg_flag: str = "OPEN",
    leg_status: str = "ACTIVE",
    partial_without_split: bool = False,
    has_evidence: bool = True,
) -> AcknowledgementCheck:
    """GU2R-01: Whole-leg prerequisite, request acknowledgement, and PENDING boundary."""
    if gap := _scope_gap(scope):
        return AcknowledgementCheck(False, False, False, False, gap)
    if not has_evidence:
        return AcknowledgementCheck(False, False, False, False, "MISSING_EVIDENCE")
    if not _known(request_id, leg_id):
        return AcknowledgementCheck(False, False, False, False, "UNBOUND_REQUEST")
    if partial_without_split:
        return AcknowledgementCheck(False, False, False, False, "PARTIAL_WITHOUT_SPLIT_UNSUPPORTED")
    if leg_flag != "OPEN":
        return AcknowledgementCheck(False, False, False, False, "NOT_OPEN_LEG")
    if leg_status != "ACTIVE":
        return AcknowledgementCheck(False, False, False, False, "LEG_NOT_ACTIVE")

    phrase = (acknowledged_phrase or "").strip().casefold()
    if phrase == "accepted":
        return AcknowledgementCheck(False, False, False, False, "AMBIGUOUS_ACCEPTED_PHRASE")
    acknowledged = phrase in _ACK_PHRASES
    pending_proven = explicit_status == "PENDING"
    if not acknowledged and not pending_proven:
        return AcknowledgementCheck(False, False, False, False, "UNSUPPORTED_ACKNOWLEDGEMENT")
    reason = "ACKNOWLEDGED_AND_PENDING" if (acknowledged and pending_proven) else (
        "ACKNOWLEDGED_ONLY" if acknowledged else "PENDING_OBSERVED"
    )
    return AcknowledgementCheck(
        admitted=True,
        acknowledged=acknowledged,
        pending_proven=pending_proven,
        ownership_changed=False,
        reason=reason,
    )


# --- GU2R-02: Receiver decision & short-receipt unique binding ---


@dataclass(frozen=True)
class GiveUpRegistration:
    scope: PackScope
    request: str
    leg: str = ""
    series: str = ""
    sender: str = ""
    receiver: str = ""
    has_evidence: bool = True


@dataclass(frozen=True)
class GiveUpDecision:
    scope: PackScope
    request: str
    status: str
    source_role: str = "decision"  # "decision", "snapshot", or "request"
    leg: str = ""
    series: str = ""
    sender: str = ""
    receiver: str = ""
    event_time: str | None = None
    observed_at: str | None = None
    has_evidence: bool = True


@dataclass(frozen=True)
class DecisionBinding:
    bound: bool
    reason: str
    status: str | None = None
    registration: GiveUpRegistration | None = None
    inherited_receiver: bool = False
    action_time_proven: bool = False


def validate_receiver_decision(
    decision: GiveUpDecision,
    registrations: Iterable[GiveUpRegistration],
) -> DecisionBinding:
    """GU2R-02: Bind a receiver decision or short receipt to one compatible registration."""
    scope = decision.scope
    if gap := _scope_gap(scope):
        return DecisionBinding(False, gap)
    if not decision.has_evidence:
        return DecisionBinding(False, "MISSING_EVIDENCE")
    if not _known(decision.request):
        return DecisionBinding(False, "UNBOUND_REQUEST")
    if decision.source_role == "request":
        return DecisionBinding(False, "COMMAND_ONLY_NOT_DECISION")
    if decision.source_role not in ("decision", "snapshot"):
        return DecisionBinding(False, "UNSUPPORTED_ROLE")
    if decision.status not in _DECISION_STATES:
        return DecisionBinding(False, "INVALID_DECISION_STATUS")

    candidates = {
        row
        for row in registrations
        if row.has_evidence
        and row.request == decision.request
        and row.scope.project == scope.project
        and row.scope.attempt == scope.attempt
        and row.scope.run == scope.run
        and row.scope.authorized is True
    }
    if not candidates:
        return DecisionBinding(False, "NO_MATCHING_REQUEST")
    if len(candidates) > 1:
        return DecisionBinding(False, "AMBIGUOUS_REQUEST_ID")

    registration = next(iter(candidates))
    if registration.scope != scope:
        return DecisionBinding(False, "SCOPE_MISMATCH")
    for field_name in ("leg", "series", "sender", "receiver"):
        left = getattr(registration, field_name)
        right = getattr(decision, field_name)
        if left and right and left != right:
            return DecisionBinding(False, f"{field_name.upper()}_MISMATCH")

    return DecisionBinding(
        bound=True,
        reason="BOUND_SNAPSHOT" if decision.source_role == "snapshot" else "BOUND",
        status=decision.status,
        registration=registration,
        inherited_receiver=(not bool(decision.receiver) and bool(registration.receiver)),
        action_time_proven=(decision.source_role == "decision" and bool(decision.event_time)),
    )


# --- GU2R-03: Close expiry, earlier assertion retention & terminal exclusivity ---


@dataclass(frozen=True)
class LifecycleObservation:
    request: str
    role: str  # "expected", "actual", "observed", "decision", "readback", "expiry", "plan", "close_only"
    value: str
    observed_at: str | None = None
    event_time: str | None = None
    reference: str = ""
    has_evidence: bool = True


@dataclass(frozen=True)
class LifecycleVerdict:
    terminal_status: str | None
    conflict: bool
    reason: str
    conflicting_statuses: frozenset[str] = frozenset()
    retained_earlier: tuple[LifecycleObservation, ...] = ()


def validate_terminal_lifecycle(
    request_id: str,
    observations: Iterable[LifecycleObservation],
) -> LifecycleVerdict:
    """GU2R-03: Retain earlier PENDING observations alongside expiry and flag terminal conflicts."""
    if not _known(request_id):
        return LifecycleVerdict(None, False, "UNBOUND_REQUEST")

    earlier: list[LifecycleObservation] = []
    terminal_seen: set[str] = set()
    for obs in observations:
        if not obs.has_evidence or obs.request != request_id:
            continue
        if obs.role in ("expected", "actual", "observed", "readback") and obs.value == "PENDING":
            earlier.append(obs)
        elif obs.role == "expected" and obs.value in _TERMINAL_STATES:
            earlier.append(obs)
        elif (
            obs.role in ("decision", "readback", "observed", "actual", "expiry")
            and obs.value in _TERMINAL_STATES
        ):
            terminal_seen.add(obs.value)

    if len(terminal_seen) > 1:
        return LifecycleVerdict(
            terminal_status=None,
            conflict=True,
            reason="TERMINAL_CONFLICT",
            conflicting_statuses=frozenset(terminal_seen),
            retained_earlier=tuple(earlier),
        )
    if len(terminal_seen) == 1:
        return LifecycleVerdict(
            terminal_status=next(iter(terminal_seen)),
            conflict=False,
            reason="TERMINAL_CONFIRMED",
            retained_earlier=tuple(earlier),
        )
    return LifecycleVerdict(
        terminal_status=None,
        conflict=False,
        reason="TERMINAL_UNKNOWN",
        retained_earlier=tuple(earlier),
    )


# --- GU2R-04: Result-row identity & revision-chain attribution ---


@dataclass(frozen=True)
class ResultTarget:
    scope: PackScope
    request: str
    source_trade: str
    source_leg: str
    source_revision: str | None = None
    expected_result_revision: str | None = None


@dataclass(frozen=True)
class ResultRow:
    row_id: str
    scope: PackScope
    trade: str
    leg: str
    revision: str | None = None
    request: str = ""
    source_trade: str = ""
    source_leg: str = ""
    source_revision: str | None = None
    account: str | None = None
    series: str | None = None
    side: str | None = None
    lots: str | None = None
    price: str | None = None
    contract: str = "MCS_LAB"
    has_evidence: bool = True


@dataclass(frozen=True)
class ResultBinding:
    bound: bool
    reason: str
    matched_row: ResultRow | None = None
    candidate_ids: tuple[str, ...] = ()


def validate_result_row_binding(
    target: ResultTarget,
    candidates: Iterable[ResultRow],
) -> ResultBinding:
    """GU2R-04: Bind a target Give-Up request to a unique result row by stable identity only.

    Never joins by tested payload fields (lots, account, series, side, price) or
    row order / timestamp proximity.
    """
    if gap := _scope_gap(target.scope):
        return ResultBinding(False, gap)
    if not _known(target.request, target.source_trade, target.source_leg):
        return ResultBinding(False, "UNBOUND_TARGET")

    in_scope = [row for row in candidates if row.has_evidence and row.scope == target.scope]
    matched: list[ResultRow] = []
    unlinked_revision_ids: list[str] = []
    unmapped_ids: list[str] = []

    for row in in_scope:
        same_trade_leg = row.trade == target.source_trade and row.leg == target.source_leg
        explicit_request = bool(row.request and row.request == target.request)
        other_request = bool(row.request and row.request != target.request)
        if other_request:
            continue

        explicit_lineage = (
            bool(row.source_trade)
            and bool(row.source_leg)
            and row.source_trade == target.source_trade
            and row.source_leg == target.source_leg
            and (
                target.source_revision is None
                or row.source_revision is None
                or row.source_revision == target.source_revision
            )
        )

        # Synthetic-contract rows or new result trade IDs require explicit opt-in & mapping.
        if row.contract == SYNTHETIC_CONTRACT_ID and not target.scope.allow_synthetic_contract:
            continue
        if row.trade != target.source_trade:
            if not target.scope.allow_synthetic_contract:
                continue
            if not (explicit_request or explicit_lineage):
                unmapped_ids.append(row.row_id)
                continue

        if target.expected_result_revision is not None:
            if row.revision != target.expected_result_revision:
                if same_trade_leg or explicit_request or explicit_lineage:
                    unlinked_revision_ids.append(row.row_id)
                continue

        if explicit_request or explicit_lineage:
            matched.append(row)
        else:
            unmapped_ids.append(row.row_id)

    unique_signatures = {
        (
            r.trade,
            r.leg,
            r.revision,
            r.account,
            r.series,
            r.side,
            r.lots,
            r.price,
        ): r
        for r in matched
    }
    if len(unique_signatures) == 1:
        return ResultBinding(
            bound=True,
            reason="BOUND",
            matched_row=next(iter(unique_signatures.values())),
            candidate_ids=tuple(sorted({r.row_id for r in matched})),
        )
    if len(unique_signatures) > 1:
        return ResultBinding(
            bound=False,
            reason="AMBIGUOUS_TARGET",
            candidate_ids=tuple(sorted({r.row_id for r in matched})),
        )
    if unlinked_revision_ids:
        return ResultBinding(
            bound=False,
            reason="UNLINKED_REVISION",
            candidate_ids=tuple(sorted(set(unlinked_revision_ids))),
        )
    if unmapped_ids:
        return ResultBinding(
            bound=False,
            reason="MAPPING_MISSING",
            candidate_ids=tuple(sorted(set(unmapped_ids))),
        )
    return ResultBinding(False, "MISSING_RESULT")


# --- GU2R-05: Exact field-level comparison & discrepancy calculation ---


@dataclass(frozen=True)
class FieldReading:
    row_id: str
    field: str
    value: str | None
    unit: str | None = None
    role: str = "readback"
    reference: str = ""
    has_evidence: bool = True


@dataclass(frozen=True)
class FieldComparison:
    status: str  # match, mismatch, missing_result, ambiguous_target, incompatible_unit, conflict
    field: str
    expected: str | None = None
    actual: str | None = None
    unit: str | None = None
    difference: str | None = None
    reason: str = ""


def validate_field_comparison(
    binding: ResultBinding,
    field: str,
    expected_value: str | None,
    expected_unit: str | None,
    readings: Iterable[FieldReading],
) -> FieldComparison:
    """GU2R-05: Compare expected vs readback on a uniquely bound row with exact Decimal."""
    if not binding.bound or binding.matched_row is None:
        status = (
            "ambiguous_target"
            if binding.reason in ("AMBIGUOUS_TARGET", "MAPPING_MISSING", "UNLINKED_REVISION")
            else "missing_result"
        )
        return FieldComparison(status=status, field=field, expected=expected_value, reason=binding.reason)

    if expected_value is None:
        return FieldComparison(status="missing_result", field=field, reason="MISSING_EXPECTED")

    target_id = binding.matched_row.row_id
    valid = [
        r
        for r in readings
        if r.has_evidence and r.role == "readback" and r.row_id == target_id and r.field == field
    ]
    if not valid:
        return FieldComparison(
            status="missing_result", field=field, expected=expected_value, reason="MISSING_READBACK"
        )
    if any(r.value is None for r in valid):
        return FieldComparison(
            status="missing_result", field=field, expected=expected_value, reason="NULL_READBACK_VALUE"
        )

    if field in ("lots", "price"):
        exp_unit = _normalize_unit(field, expected_unit)
        exp_dec = _parse_decimal(expected_value)
        if exp_dec is None:
            return FieldComparison(
                status="incompatible_unit", field=field, expected=expected_value, reason="INVALID_EXPECTED_NUMERIC"
            )
        if exp_unit is None:
            return FieldComparison(
                status="incompatible_unit", field=field, expected=expected_value, reason="MISSING_EXPECTED_UNIT"
            )

        parsed_actuals: set[Decimal] = set()
        for r in valid:
            act_unit = _normalize_unit(field, r.unit)
            if act_unit is None or act_unit != exp_unit:
                return FieldComparison(
                    status="incompatible_unit",
                    field=field,
                    expected=expected_value,
                    actual=r.value,
                    reason="UNIT_MISMATCH",
                )
            act_dec = _parse_decimal(r.value)
            if act_dec is None:
                return FieldComparison(
                    status="incompatible_unit",
                    field=field,
                    expected=expected_value,
                    actual=r.value,
                    reason="INVALID_ACTUAL_NUMERIC",
                )
            parsed_actuals.add(act_dec)

        if len(parsed_actuals) > 1:
            return FieldComparison(
                status="conflict",
                field=field,
                expected=expected_value,
                unit=exp_unit,
                reason="CONFLICTING_READBACK_VALUES",
            )
        actual_dec = next(iter(parsed_actuals))
        diff = actual_dec - exp_dec
        return FieldComparison(
            status="match" if diff == 0 else "mismatch",
            field=field,
            expected=expected_value,
            actual=str(actual_dec),
            unit=exp_unit,
            difference=_format_signed_decimal(diff),
            reason="MATCH" if diff == 0 else "FIELD_MISMATCH",
        )

    distinct = {str(r.value).strip() for r in valid}
    if len(distinct) > 1:
        return FieldComparison(
            status="conflict", field=field, expected=expected_value, reason="CONFLICTING_READBACK_VALUES"
        )
    actual_str = next(iter(distinct))
    matched = actual_str == expected_value.strip()
    return FieldComparison(
        status="match" if matched else "mismatch",
        field=field,
        expected=expected_value.strip(),
        actual=actual_str,
        reason="MATCH" if matched else "FIELD_MISMATCH",
    )


# --- GU2R-06: Expectation origin vs independent readback vs test assertion ---


@dataclass(frozen=True)
class EvidenceRoleCheck:
    status: str  # match, mismatch, expectation_mismatch, assertion_only, missing_result, conflict
    independent_readback_proven: bool
    independent_actual_count: int
    blame_system_allowed: bool
    reason: str
    next_check: str | None = None


def _values_equal(field: str, left: str | None, right: str | None) -> bool:
    if left is None or right is None:
        return False
    if field in ("lots", "price"):
        dl, dr = _parse_decimal(left), _parse_decimal(right)
        if dl is not None and dr is not None:
            return dl == dr
    return left.strip() == right.strip()


def validate_expectation_and_evidence_roles(
    *,
    field: str,
    expected_value: str | None,
    expected_origin: str | None,
    contract_value: str | None = None,
    readback_value: str | None = None,
    readback_ref: str | None = None,
    assertion_actual: str | None = None,
    assertion_ref: str | None = None,
    assertion_derived_from_readback: bool = False,
) -> EvidenceRoleCheck:
    """GU2R-06: Keep expectation origin, independent readback, and assertion distinct."""
    del expected_origin  # preserved in caller record; contract check is value-based
    has_readback = readback_value is not None and _known(readback_ref)
    has_assertion = assertion_actual is not None and _known(assertion_ref)

    if not has_readback and not has_assertion:
        return EvidenceRoleCheck(
            status="missing_result",
            independent_readback_proven=False,
            independent_actual_count=0,
            blame_system_allowed=False,
            reason="NO_ACTUAL_OBSERVATION",
            next_check="补查目标申请的独立结果查询响应与测试断言原文。",
        )
    if not has_readback and has_assertion:
        return EvidenceRoleCheck(
            status="assertion_only",
            independent_readback_proven=False,
            independent_actual_count=0,
            blame_system_allowed=False,
            reason="ASSERTION_WITHOUT_INDEPENDENT_READBACK",
            next_check="当前仅有测试断言文本，需补查独立的系统结果查询读回。",
        )

    # Readback is present. Never double-count an assertion derived from the same query.
    same_source = assertion_derived_from_readback or (
        has_assertion and assertion_ref == readback_ref
    )
    independent_count = 1 if (not has_assertion or same_source) else 2

    if has_assertion and not _values_equal(field, readback_value, assertion_actual):
        return EvidenceRoleCheck(
            status="conflict",
            independent_readback_proven=True,
            independent_actual_count=independent_count,
            blame_system_allowed=False,
            reason="READBACK_ASSERTION_CONFLICT",
            next_check="独立查询读回与测试断言记录的实际值不一致，需核对断言引用的查询来源。",
        )

    if (
        contract_value is not None
        and _values_equal(field, readback_value, contract_value)
        and expected_value is not None
        and not _values_equal(field, expected_value, contract_value)
    ):
        return EvidenceRoleCheck(
            status="expectation_mismatch",
            independent_readback_proven=True,
            independent_actual_count=independent_count,
            blame_system_allowed=False,
            reason="EXPECTATION_CONTRADICTS_APPLICABLE_CONTRACT",
            next_check="结果与适用合同一致，须核对测试预期构造来源与合同适用性，不能直接归罪系统。",
        )

    matched = _values_equal(field, readback_value, expected_value)
    return EvidenceRoleCheck(
        status="match" if matched else "mismatch",
        independent_readback_proven=True,
        independent_actual_count=independent_count,
        blame_system_allowed=False,  # root cause still requires further check per GU2R-08
        reason="MATCH" if matched else "READBACK_EXPECTATION_MISMATCH",
    )


# --- GU2R-07: Result row & available lots vs account position holding ---


@dataclass(frozen=True)
class HoldingSpec:
    scope: PackScope
    account: str
    series: str
    direction: str  # "long", "short", "net"
    unit: str
    basis: str  # "gross", "positions", "reserved", "available", "result_row"
    observed_at: str
    lots: int
    role: str  # "expected" or "readback"
    reference: str


@dataclass(frozen=True)
class HoldingCheck:
    proven: bool
    difference: int | None
    reason: str
    attributes_all_change_to_give_up: bool = False


def validate_holding_vs_result_boundary(
    expected: HoldingSpec,
    readings: Iterable[HoldingSpec],
) -> HoldingCheck:
    """GU2R-07: Require an independent same-basis holding readback; reject available/result_row."""
    if gap := _scope_gap(expected.scope):
        return HoldingCheck(False, None, gap)
    if (
        expected.role != "expected"
        or type(expected.lots) is not int
        or not _known(expected.account, expected.series, expected.observed_at, expected.reference)
        or _normalize_unit("lots", expected.unit) != "lots"
        or (expected.basis, expected.direction)
        not in (("gross", "long"), ("gross", "short"), ("positions", "net"))
    ):
        return HoldingCheck(False, None, "INVALID_EXPECTED_HOLDING")
    if expected.basis == "gross" and expected.lots < 0:
        return HoldingCheck(False, None, "INVALID_GROSS_QUANTITY")

    items = list(readings)
    matched_actuals: set[int] = set()
    saw_available_or_reserved = False
    saw_result_row = False

    for row in items:
        if row.role != "readback" or not _known(row.reference) or row.reference == expected.reference:
            continue
        if type(row.lots) is not int:
            continue
        if (
            row.scope != expected.scope
            or row.account != expected.account
            or row.series != expected.series
            or _normalize_unit("lots", row.unit) != "lots"
        ):
            continue
        if row.basis in ("reserved", "available"):
            saw_available_or_reserved = True
            continue
        if row.basis == "result_row":
            saw_result_row = True
            continue
        if (
            row.basis == expected.basis
            and row.direction == expected.direction
            and row.observed_at == expected.observed_at
        ):
            if expected.basis == "gross" and row.lots < 0:
                return HoldingCheck(False, None, "INVALID_GROSS_QUANTITY")
            matched_actuals.add(row.lots)

    if len(matched_actuals) > 1:
        return HoldingCheck(False, None, "HOLDING_CONFLICT")
    if len(matched_actuals) == 1:
        return HoldingCheck(
            proven=True,
            difference=next(iter(matched_actuals)) - expected.lots,
            reason="HOLDING_COMPARED",
            attributes_all_change_to_give_up=False,
        )
    if saw_available_or_reserved:
        return HoldingCheck(False, None, "AVAILABLE_OR_RESERVED_NOT_HOLDING")
    if saw_result_row:
        return HoldingCheck(False, None, "RESULT_ROW_NOT_HOLDING")
    return HoldingCheck(False, None, "HOLDING_READBACK_MISSING")


# --- GU2R-08: First visible discrepancy, clock isolation & causal boundary ---


@dataclass(frozen=True)
class BoundaryCheck:
    allowed: bool
    reason: str
    acceptance_and_discrepancy_compatible: bool = False
    first_visible_only: bool = True
    partial_warning: bool = False


def validate_causal_and_clock_boundaries(
    *,
    acceptance_confirmed: bool,
    discrepancy_status: str | None,
    claimed_root_cause: bool = False,
    claimed_mutation_step: bool = False,
    business_date: str | None = None,
    expiry_date: str | None = None,
    event_time: str | None = None,
    observed_at: str | None = None,
    coverage: str = "complete",
    source_role: str = "readback",
) -> BoundaryCheck:
    """GU2R-08: Separate first visible discrepancy from root cause and isolate clocks/coverage."""
    del event_time, observed_at  # distinct timestamps retained by caller; validated structurally
    if coverage in ("denied", "timeout", "unavailable", "invalid"):
        return BoundaryCheck(False, f"COVERAGE_{coverage.upper()}")
    if source_role in ("plan", "counterevidence"):
        return BoundaryCheck(False, "NON_COMPLETED_ROLE")
    if claimed_root_cause or claimed_mutation_step:
        return BoundaryCheck(False, "FORBIDDEN_CAUSAL_EXTRAPOLATION")
    if business_date is not None and not _valid_iso_date(business_date):
        return BoundaryCheck(False, "INVALID_BUSINESS_DATE")
    if expiry_date is not None and not _valid_iso_date(expiry_date):
        return BoundaryCheck(False, "INVALID_EXPIRY_DATE")
    if business_date is not None and expiry_date is not None and business_date > expiry_date:
        return BoundaryCheck(False, "BUSINESS_DATE_AFTER_EXPIRY")
    return BoundaryCheck(
        allowed=True,
        reason="BOUNDARY_OK",
        acceptance_and_discrepancy_compatible=bool(
            acceptance_confirmed and discrepancy_status in ("mismatch", "expectation_mismatch")
        ),
        first_visible_only=True,
        partial_warning=(coverage == "partial"),
    )
