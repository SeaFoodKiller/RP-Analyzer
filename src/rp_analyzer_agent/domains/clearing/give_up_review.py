"""Independent Domain Reviewer sign-off for M3.2-R Give-Up Pack v0.2.0.

Authored solely by DomainReviewer32R after independently verifying:
- Fixed MCS checkout 3e7fe9fe614fe2e626ae763e67066646aaaccd67 (all 6 file SHA-256
  digests, all 23 source locators, and live execution of positions.py).
- ADR-002 three-layer separation: Layer 1 business meanings (BM-01..BM-08),
  Layer 2 functional mappings + quarantined SYNTH-GU-EXT, and Layer 3 executable
  verification contracts (GU2R-01..GU2R-08).
- Independent counterexamples, conflict handling, and evidence deletion across
  GU2R-01..GU2R-08.

Governance boundary:
- Indexed strictly by literal canonical manifest SHA-256. Any change to the
  manifest invalidates this sign-off and returns selection to REVIEW_REQUIRED.
- Remove a rule entry or set WITHDRAWN / DISPUTED to stop dependent selection,
  including on resume.
- LAB_REVIEWED applies ONLY to local M3.2-R study (m32r-20261221).
  owner_production_approval remains PENDING; DomainReviewer32R never represents
  Owner production approval or site rollout authorization.
"""

from __future__ import annotations

REVIEWER = "DomainReviewer32R"
STUDY_ID = "m32r-20261221"
PACK_ID = "mcs_lab.give_up"
PACK_VERSION = "0.2.0"
MCS_REVISION = "3e7fe9fe614fe2e626ae763e67066646aaaccd67"
REVIEWED_PACK_DIGEST = "4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5"
OWNER_PRODUCTION_APPROVAL = "PENDING"
owner_production_approval = "PENDING"

REVIEW_METADATA: dict[str, object] = {
    "reviewer": "DomainReviewer32R",
    "study_id": "m32r-20261221",
    "pack_id": "mcs_lab.give_up",
    "pack_version": "0.2.0",
    "pack_digest": "4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5",
    "mcs_revision": "3e7fe9fe614fe2e626ae763e67066646aaaccd67",
    "review_scope": "LOCAL_LAB_STUDY_ONLY",
    "owner_production_approval": "PENDING",
    "represents_owner_approval": False,
}

# Literal dict indexed strictly by literal canonical TOML manifest SHA-256.
# Keep as pure Python literals so render_review.py can inspect it via ast.literal_eval
# without executing code.
GIVE_UP_REVIEWS: dict[str, dict[str, tuple[str, str]]] = {
    "4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5": {
        "GU2R-01": ("DomainReviewer32R", "LAB_REVIEWED"),
        "GU2R-02": ("DomainReviewer32R", "LAB_REVIEWED"),
        "GU2R-03": ("DomainReviewer32R", "LAB_REVIEWED"),
        "GU2R-04": ("DomainReviewer32R", "LAB_REVIEWED"),
        "GU2R-05": ("DomainReviewer32R", "LAB_REVIEWED"),
        "GU2R-06": ("DomainReviewer32R", "LAB_REVIEWED"),
        "GU2R-07": ("DomainReviewer32R", "LAB_REVIEWED"),
        "GU2R-08": ("DomainReviewer32R", "LAB_REVIEWED"),
    }
}

BUSINESS_MEANING_REVIEWS: dict[str, dict[str, dict[str, str]]] = {
    "4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5": {
        "BM-01": {
            "verdict": "approved",
            "scope": "MCS_LAB",
            "rationale": (
                "独立核对并实跑 positions.py#L327-L358, #L538-L560, #L571-L607：novate 生成 "
                "TRADEID:B/S 且初始无 revision 键；give 仅预留整条 ACTIVE OPEN 腿，部分转出须先 split；"
                "take(accept=True) 原地 replace 更新归属并递增 revision(1->2)，不发新 trade ID 也不改 lots/price/series。"
            ),
        },
        "BM-02": {
            "verdict": "approved",
            "scope": "MCS_LAB",
            "rationale": (
                "核对 CYCLE_AND_POST_TRADE.md#L32、B.md#L5/#L15-L17 及 positions.py#L588-L607："
                "give 提交后腿仍归原方、仅写入 reserved 并发出 GIVE_REQUEST；孤立 accepted/HTTP 200 不构成受理或接收确认。"
            ),
        },
        "BM-03": {
            "verdict": "approved",
            "scope": "MCS_LAB",
            "rationale": (
                "核对并实跑 positions.py#L610-L622 与 common.py#L9-L23：GIVE_RECEIPT 业务字段确仅含 "
                "request 与 status、不含 receiver；take(accept=False) 保留原方且不触发 LEG_REPLACED；快照不还原精确操作时刻。"
            ),
        },
        "BM-04": {
            "verdict": "approved",
            "scope": "MCS_LAB",
            "rationale": (
                "核对并实跑 positions.py#L821-L825、B.md#L15-L17/#L24 与 CYCLE_AND_POST_TRADE.md#L32："
                "on_close 清除 PENDING 腿的 reserved、置 EXPIRED 并发出仅含 request 的 GIVE_EXPIRED；"
                "早先 PENDING 观察与收市 EXPIRED 可并存，ACCEPTED/REJECTED/EXPIRED 三态互斥。"
            ),
        },
        "BM-05": {
            "verdict": "approved",
            "scope": "MCS_LAB+SYNTH-GU-EXT",
            "rationale": (
                "核对 CYCLE_AND_POST_TRADE.md#L42、B.md#L22、positions.py#L101-L102/#L228-L245/#L826-L835："
                "单条结果行、reserved、available 均不同于账户级 gross/positions；且收盘 auto_net/SINK 亦会改变实仓。"
            ),
        },
        "BM-06": {
            "verdict": "approved",
            "scope": "MCS_LAB+SYNTH-GU-EXT",
            "rationale": (
                "核对 READ_MODEL.md#L26-L30/#L49-L51 与 B.md#L22：预期来源、独立结果读回与测试断言三分清晰，"
                "同源派生断言不重复计证，实测与合同一致而预期不符时不归罪系统。"
            ),
        },
        "BM-07": {
            "verdict": "approved",
            "scope": "MCS_LAB+SYNTH-GU-EXT",
            "rationale": (
                "核对 READ_MODEL.md#L49-L51 与 positions.py#L538-L560：接收成功与结果行字段不符可并存；"
                "仅凭原次可见日志只能定位首次可见差异并提补查建议，不可断定故障步骤或系统根因。"
            ),
        },
        "BM-08": {
            "verdict": "approved",
            "scope": "SYNTHETIC_EXTENDED_CONTRACT",
            "rationale": (
                "核对 SYNTH-GU-EXT 隔离声明：新结果交易号、显式 rev 1->2 映射链、注入字段偏差与错误测试预期"
                "均严格归入 SYNTHETIC_EXTENDED_CONTRACT，未冒充 MCS 3e7fe9f 原生行为或交易所规则。"
            ),
        },
    }
}

FUNCTIONAL_MAPPING_REVIEW: dict[str, dict[str, object]] = {
    "4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5": {
        "verdict": "approved",
        "actions_verified": ("novation", "split", "give", "take", "close", "result_query", "assertion"),
        "identity_keys_verified": (
            "trade",
            "leg",
            "revision",
            "request",
            "sender",
            "receiver",
            "account",
            "series",
            "side",
            "lots",
            "price",
            "business_date",
            "expiry_date",
        ),
        "non_joinable_under_test_verified": ("account", "series", "side", "lots", "price", "expiry_date"),
        "synthetic_contract_quarantined": True,
        "never_implies_native_mcs": True,
        "notes": (
            "7 项动作、13 项键（6 项受测属性严格禁止作唯一匹配键）、9 项来源角色、5 项时钟与 8 条关联边均与 "
            "MCS 3e7fe9f 及 contracts.py 对齐；SYNTH-GU-EXT 四项扩展条款隔离清晰。次要说明："
            "(1) take(accept=False) 仅发 ADJUSTMENT_WINDOW 与 GIVE_RECEIPT，不发 LEG_REPLACED/MOVEMENT；"
            "(2) api.py#L181-L190 对应 FIELDS 投影，去除内部故障配置的 PRIVATE/sanitize 位于紧随其后的 api.py#L203-L220；"
            "(3) api.py#L447-L450 按 account 过滤 read_trade_chain 时不含 gives 的 sender/to 键。"
        ),
    }
}

RULE_REVIEW_DETAILS: dict[str, dict[str, dict[str, object]]] = {
    "4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5": {
        "GU2R-01": {
            "verdict": "approved",
            "pack_decision": "LAB_REVIEWED",
            "scope": "MCS_LAB",
            "owner_production_approval": "PENDING",
            "deletion_effect": "删除显式 status=PENDING 后仅保留 ACKNOWLEDGED_ONLY；删除 has_evidence 后撤回准入（MISSING_EVIDENCE）。",
            "counterexample": "孤立 accepted 拒收（AMBIGUOUS_ACCEPTED_PHRASE）；未 split 直接部分转出拒收；CLOSE 或已 SPLIT 父腿拒收。",
            "rationale": "9 处 MCS 3e7fe9f 来源与 positions.py 实跑全部一致，严格区分整腿预留、受理响应与显式 PENDING 状态，接收前归属留原方。",
            "caveats": (),
        },
        "GU2R-02": {
            "verdict": "approved",
            "pack_decision": "LAB_REVIEWED",
            "scope": "MCS_LAB",
            "owner_production_approval": "PENDING",
            "deletion_effect": "删回执或登记证据立即撤回绑定；降级为 snapshot（无 event_time）保留终态绑定但撤回 action_time_proven。",
            "counterexample": "G1 登记给 B 而回执 receiver=C 报 RECEIVER_MISMATCH；同接收方 B 的 G2 回执报 NO_MATCHING_REQUEST；仅 take 指令报 COMMAND_ONLY_NOT_DECISION。",
            "rationale": "6 处 MCS 来源核实 GIVE_RECEIPT 仅含 request/status，跨请求/跨接收方/跨原次隔离严密，同号冲突登记报 AMBIGUOUS_REQUEST_ID。",
            "caveats": (),
        },
        "GU2R-03": {
            "verdict": "approved",
            "pack_decision": "LAB_REVIEWED",
            "scope": "MCS_LAB",
            "owner_production_approval": "PENDING",
            "deletion_effect": "删除 20:31 EXPIRED 读回后终态退回 TERMINAL_UNKNOWN，09:00 早先 PENDING 断言观察完整保留。",
            "counterexample": "同号 G1 同时出现 ACCEPTED 与 EXPIRED（任意顺序）均报 TERMINAL_CONFLICT，不被晚到时间戳覆盖；plan/close_only/G2 过期均不伪造终态。",
            "rationale": "7 处 MCS 来源与 on_close 实跑一致，正确区分观察时点与终态互斥。",
            "caveats": (
                "validate_terminal_lifecycle 不接收 PackScope，调用方须先将 observations 严格限定在单次授权原次与单一运行内，防止跨运行同名请求号混并。",
            ),
        },
        "GU2R-04": {
            "verdict": "approved",
            "pack_decision": "LAB_REVIEWED",
            "scope": "MCS_LAB+SYNTH-GU-EXT",
            "owner_production_approval": "PENDING",
            "deletion_effect": "删除 request 与来源映射后保留局部行字段读数，撤回唯一归属（MAPPING_MISSING）并阻断 GU2R-05 差值。",
            "counterexample": "同腿 rev 1/rev 2/未关联 rev 3 仅绑 rev 2，删 rev 2 后报 UNLINKED_REVISION；受测字段全匹配但缺映射仍报 MAPPING_MISSING；allow_synthetic_contract=False 拒收 SYNTH-GU-EXT 与新交易号 T17R。",
            "rationale": "规则文本与核心稳定键/修订链/合成隔离核验均通过 MCS 3e7fe9f 与 02_DATA_DOMAIN.md 审查。",
            "caveats": (
                "当 row.request 与 target.request 相等但 row.source_trade/source_leg/source_revision 显式矛盾（或纯 MCS_LAB 下 row.leg != target.source_leg）时，v0.2.0 辅助函数 validate_result_row_binding 当前仍按 explicit_request 绑定；下游实现须做跨字段相容性校验，建议 v0.2.1 参照 GU2R-02 收紧。",
                "sources.api_trade_chain 定位为 api.py#L181-L190（FIELDS 投影），剥离内部故障字段的 PRIVATE/sanitize 位于紧邻的 api.py#L203-L220。",
            ),
        },
        "GU2R-05": {
            "verdict": "approved",
            "pack_decision": "LAB_REVIEWED",
            "scope": "MCS_LAB+SYNTH-GU-EXT",
            "owner_production_approval": "PENDING",
            "deletion_effect": "删读回证据报 MISSING_READBACK；删单位报 incompatible_unit；值 None（NULL_READBACK_VALUE）与 0（-6）严格分开。",
            "counterexample": "未唯一绑定禁止算差；单位 shares vs lots 报 incompatible_unit；双值 6/7 读回冲突报 conflict；7->6 单变转为 match(0)。",
            "rationale": "使用精确 Decimal 与显式单位归一化，严格阻断断言伪装读回、缺失折零和未绑定强算差额。",
            "caveats": (),
        },
        "GU2R-06": {
            "verdict": "approved",
            "pack_decision": "LAB_REVIEWED",
            "scope": "MCS_LAB+SYNTH-GU-EXT",
            "owner_production_approval": "PENDING",
            "deletion_effect": "删除独立结果查询仅留断言后，撤回独立读回证明并降级为 assertion_only（independent_actual_count=0）。",
            "counterexample": "readback=6 且 contract=6、测试预期=5 时报 expectation_mismatch 且 blame_system_allowed=False；同源派生断言不重复计证（count=1）；readback=6 vs assertion=7 报 conflict。",
            "rationale": "准确落实预期来源、独立读回与测试断言三分，彻底阻断预期写错时归罪系统及同源重复计证。",
            "caveats": (
                "当 readback_value 存在而 expected_value=None 时，v0.2.0 辅助函数当前返回 status='mismatch' 而非缺预期状态；调用方在预期缺失时应先处理后再调用 GU2R-06。",
            ),
        },
        "GU2R-07": {
            "verdict": "approved",
            "pack_decision": "LAB_REVIEWED",
            "scope": "MCS_LAB+SYNTH-GU-EXT",
            "owner_production_approval": "PENDING",
            "deletion_effect": "删除独立收盘持仓读回后，仅留结果行或预留/可用张数时撤回持仓结论与差额（RESULT_ROW_NOT_HOLDING / AVAILABLE_OR_RESERVED_NOT_HOLDING / HOLDING_READBACK_MISSING）。",
            "counterexample": "仅见结果行 7 手或可用 6/预留 4 不可充当账户持仓；gross 负值拒收；gross 与 positions 混用或观察时点不同不匹配；双值持仓冲突报 HOLDING_CONFLICT。",
            "rationale": "7 处 MCS 来源与 gross/reserve/on_close（含 HOUSE auto_net 与 DAILY->SINK）实跑一致，且确认持仓差额成立时仍不自动全归因于该笔 Give-Up。",
            "caveats": (),
        },
        "GU2R-08": {
            "verdict": "approved",
            "pack_decision": "LAB_REVIEWED",
            "scope": "MCS_LAB+SYNTH-GU-EXT",
            "owner_production_approval": "PENDING",
            "deletion_effect": "读取覆盖降为 denied/timeout/unavailable/invalid 或角色改为 plan/counterevidence 时立即撤回完成判断（COVERAGE_* / NON_COMPLETED_ROLE）。",
            "counterexample": "声称系统根因或变异步骤报 FORBIDDEN_CAUSAL_EXTRAPOLATION；业务日晚于合约到期日报 BUSINESS_DATE_AFTER_EXPIRY；partial 覆盖保留 partial_warning=True。",
            "rationale": "准确界定接收成功与字段不符并存、首次可见差异与系统根因分离、业务日与到期日隔离及覆盖/角色边界。",
            "caveats": (
                "validate_causal_and_clock_boundaries 覆盖 MCS READ_MODEL.md#L50 的 7 种覆盖状态，但尚未将 contracts.py 新增的第 8 种 coverage='changed' 列入阻断集合；调查主链路须在核心层拦截 coverage=='changed'。",
            ),
        },
    }
}
