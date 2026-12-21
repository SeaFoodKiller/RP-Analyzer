"""Render the Chinese business review walkthrough for M3.2-R Give-Up Pack v0.2.0.

Reads the canonical TOML bytes directly from `give_up_pack.py` without executing
it, verifies digest consistency, and renders all three ADR-002 layers plus
worked development examples and per-rule source evidence.
"""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
from pathlib import Path
import tomllib


ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "src/rp_analyzer_agent/domains/clearing/give_up_pack.py"
SHEET = Path(__file__).with_name("GIVE_UP_PACK_0_2_0.zh-CN.md")

_TOML_START = b"# BEGIN_MANIFEST_TOML\nTOML = r'''"
_TOML_END = b"'''\n# END_MANIFEST_TOML\n"


def read_manifest(path: Path) -> bytes:
    """Extract canonical TOML bytes without executing the Python container."""
    data = path.read_bytes()
    if path.suffix == ".py":
        if data.count(_TOML_START) != 1 or data.count(_TOML_END) != 1:
            raise ValueError("Malformed Give-Up pack container markers")
        start = data.index(_TOML_START) + len(_TOML_START)
        end = data.index(_TOML_END)
        if start >= end:
            raise ValueError("Empty Give-Up pack manifest")
        return data[start:end]
    return data


def _load_csv_reviews(path: Path, digest: str, rule_ids: set[str]) -> dict[str, dict[str, str]]:
    decisions: dict[str, dict[str, str]] = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            key = row["review_id"]
            if (
                key in decisions
                or row["pack_digest"] != digest
                or key not in row["rule_ids"].split(",")
            ):
                raise ValueError(f"Unmatched review or duplicate rule: {key}")
            decisions[key] = row
    if decisions.keys() != rule_ids:
        raise ValueError("Incomplete review CSV for pack rules")
    return decisions


def _load_module_reviews(path: Path, digest: str, rule_ids: set[str]) -> dict[str, dict[str, str]]:
    """Safely parse `GIVE_UP_REVIEWS` literal dict from a review Python module via AST."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    raw_map: dict | None = None
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "GIVE_UP_REVIEWS":
                    raw_map = ast.literal_eval(node.value)
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name) and node.target.id == "GIVE_UP_REVIEWS" and node.value is not None:
                raw_map = ast.literal_eval(node.value)
    if not isinstance(raw_map, dict) or digest not in raw_map:
        raise ValueError(f"Review module {path} does not contain digest {digest}")
    entries = raw_map[digest]
    if set(entries.keys()) != rule_ids:
        raise ValueError("Incomplete review module for pack rules")
    out: dict[str, dict[str, str]] = {}
    for rule_id, pair in entries.items():
        reviewer, decision = pair
        out[rule_id] = {
            "review_id": rule_id,
            "pack_digest": digest,
            "rule_ids": rule_id,
            "independent_reviewer": reviewer,
            "decision": decision,
            "owner_state": "PENDING",
            "objection_and_resolution": "见独立审阅模块记录。",
            "trace_or_reason": f"module:{path.name}",
        }
    return out


def _esc(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def render(
    content: bytes,
    review_csv: Path | None = None,
    review_module: Path | None = None,
) -> str:
    if review_csv and review_module:
        raise ValueError("Specify at most one of --review or --review-module")

    manifest = tomllib.loads(content.decode("utf-8"))
    pack = manifest["pack"]
    sources = manifest["sources"]
    meanings = manifest["business_meanings"]
    fm = manifest["functional_mappings"]
    contracts = manifest["verification_contracts"]
    digest = hashlib.sha256(content).hexdigest()
    rule_ids = {row["id"] for row in contracts}

    decisions: dict[str, dict[str, str]] = {}
    if review_csv:
        decisions = _load_csv_reviews(review_csv, digest, rule_ids)
    elif review_module:
        decisions = _load_module_reviews(review_module, digest, rule_ids)

    github = f"https://github.com/SeaFoodKiller/mini-clearing-system/blob/{pack['revision']}"
    meaning_by_id = {m["id"]: m for m in meanings}
    action_by_name = {a["action"]: a for a in fm["actions"]}

    review_banner = (
        "独立审阅意见已附入各条（仍待二线评审及 Owner 正式启用决定）。"
        if decisions
        else "**状态：`PENDING_INDEPENDENT_REVIEW`**（作者草案，尚未经独立 Domain Reviewer 签核；`give_up_review.py` 未由作者创建，默认阻断为 `REVIEW_REQUIRED`，严禁作者自审代签。）"
    )

    lines = [
        f"# IF Give-Up 规则包 v{pack['version']} · 中文业务审阅稿（M3.2-R）",
        "",
        review_banner,
        "",
        "## 1　审阅基线与版本隔离",
        "",
        f"- **规则包标识**：`{pack['id']}` · 版本 `{pack['version']}` · Study `{pack['study_id']}`",
        f"- **规则包摘要（SHA-256）**：`{digest}`",
        f"- **作者与初始状态**：`{pack['author']}` · `{pack['review_state']}`（各条规则均为 `DRAFT`）",
        f"- **固定模拟基线**：`{pack['environment']}` · 修订 `{pack['revision']}` · 产品 `{pack['product']}` · 操作 `{pack['operation']}`",
        f"- **独立合成扩展合同**：`{pack['extended_contract']}`（`SYNTHETIC_EXTENDED_CONTRACT`，与原生 `MCS_LAB` 严格分离）",
        "- **历史兼容声明**：旧版 `MCS_LAB 0.1.2`（`mcs_lab.py` / `lab.py` / `lab_review.py`，摘要 `bc20ab469f90252ce3b9a481e13dd8cf9161f60d4a16f279573d6d340a46ec2b`）与历史成绩原样保留，未作任何修改。",
        f"- **适用范围**：{pack['scope']}",
        f"- **排除边界**：{pack['exclude']}",
        "",
        "## 2　固定版 MCS `3e7fe9f` 实跑核对结论",
        "",
        "在编写规则包前，已直接检视并实跑固定提交 `3e7fe9fe614fe2e626ae763e67066646aaaccd67` 的 `positions.py`、`common.py`、`B.md`、`kit/specs/CYCLE_AND_POST_TRADE.md`、`kit/contracts/READ_MODEL.md` 与 `api.py`，核实以下原生行为：",
        "",
        "1. **整腿预留、无原生部分转出**：`give`（`positions.py#L588-L607`）仅接收一整条 `ACTIVE` 且 `flag='OPEN'` 的成交腿，写入 `leg['reserved']=request` 并发出含 `request`/`leg`/`to`/`sender`/`status='PENDING'`/`day` 的 `GIVE_REQUEST`；提交后 `positions` 与 `gross` 仍归转出方，仅 `reserve` 增加、`available` 减少。若要部分转出，必须先经 `split`（`positions.py#L571-L585`）将父腿标为 `SPLIT` 并生成 `TRADEID:B:1` 等子腿。",
        "2. **接收确认原地替换、不发新交易号**：`take(accept=True)`（`positions.py#L610-L622`）仅受理 `PENDING` 请求，释放 `reserved` 后调用 `replace`（`positions.py#L538-L560`），发出 `LEG_REPLACED`、追加不可变 `replacements` 快照，并在**原地更新原腿**的 `account`/`flag`/`source` 且递增 `revision`（初建腿不含显式 `revision` 键，首次替换由隐含 `1` 增至 `2`）。**固定版 MCS 不生成新 trade ID，也不改变原腿的 `lots`、`price` 或 `series`。**",
        "3. **短回执缺接收方字段**：`take` 发出的 `GIVE_RECEIPT` 业务字段仅含 `request` 与 `status`（`common.py#L9-L23` 追加 `id`/`day`/`key`/`kind`/`event_at`/`seq`/`rule`），不包含 `receiver`；`on_close`（`positions.py#L821-L825`）释放未答复腿的 `reserved`，将状态置为 `EXPIRED` 并发出仅含 `request` 业务字段的 `GIVE_EXPIRED`。",
        "4. **扩展场景另立合成合同**：因此，涉及新结果交易号、显式 `rev 1 → rev 2` 查询映射、接收成功后注入字段偏差（如 `6 → 7` 手）或错误测试预期（如预期 `5` 手对实测/合同 `6` 手）的场景，全部独立归入 `SYNTH-GU-EXT` 合成合同，绝不冒充 MCS 原生行为或交易所现场规则。",
        "",
        "## 3　公开开发例演示：每条规则能改变什么",
        "",
        "### 3.1　主教学例（`SYNTH-GU-EXT` 公开合成例，业务日 `2026-09-11`，合约 `SIM-IF`，到期日 `2026-10-29`）",
        "",
        "| 同一原次与运行的可见观察 | 规则约束下可向 QA 说明的内容 | 涉及规则 |",
        "| --- | --- | --- |",
        "| ① 08:02 更替返回 `T17/L rev 1`（A、BUY、6 手、125 点）；08:04 选中该整腿并据以设预期 6 手 | 记录来源腿与预期构造来源（`expected_origin = T17/L rev 1`），业务日 `2026-09-11` 与到期日 `2026-10-29` 独立保存 | GU2R-01、GU2R-06、GU2R-08 |",
        "| ② 08:05 提交 G1（A→B），响应 `G1 accepted for processing`，状态 `PENDING` | 分别报告 G1 已获受理且处于 `PENDING`；接收确认前归属仍在 A | GU2R-01 |",
        "| ③ 09:11 B 发起 Take-Up；09:12 决定回执 `G1 / receiver B / ACCEPTED` | 唯一绑定至 G1，确认 B 已接受；仅命令本身不算确认 | GU2R-02 |",
        "| ④ 10:10 查询 G1 结果返回 1 行：`来源 T17/L rev 1 → 结果 T17/L rev 2`（B、SIM-IF、BUY、7 lots、125 points） | 依显式映射唯一绑定结果行；账户/合约/方向/价格相符，数量实测 7 手 − 预期 6 手 = `+1` 手；全账户持仓未证实 | GU2R-04、GU2R-05、GU2R-07 |",
        "| ⑤ 10:11 断言核对 `T17/L rev 2`：预期 6 手、实测 7 手 | 标明由 10:10 查询派生，不重复计为第二份独立读回；报告**接收成功与数量 +1 手并存**，首次可见差异在 10:10 查询，**不可确认变异步骤或系统根因**，建议核对预期来源与修订记录 | GU2R-06、GU2R-08 |",
        "",
        "### 3.2　只改一个因素：逐条演示每条规则如何改变结论",
        "",
        "| 规则 | 单因素变化（反例或删证） | 没有该规则的风险 | 启用该规则后的可复核变化 |",
        "| --- | --- | --- | --- |",
        "| `GU2R-01` | 删除显式 `status=PENDING` 或仅留孤立词 `accepted` / 未 `split` 直接申报部分转出 | 把受理或孤立词误判为接收成功，或误认 MCS 支持直接部分转出 | 仅留“提交获受理”；孤立 `accepted` 与未拆分部分转出直接拒收 |",
        "| `GU2R-02` | 将回执号 `G1` 改为 `G2`（接收方仍为 B），或删掉回执仅留 `take` 指令 | 按同接收方或命令文本错绑给 `G1` | `G1` 决定退回未知；`G2` 回执只归 `G2`，不污染 `G1` |",
        "| `GU2R-03` | 09:00 断言 `PENDING` + 20:31 读到 `G1 EXPIRED`；再加一条同号 `ACCEPTED` 回执 | 用晚到状态抹去早先断言，或按时间选一个终态覆盖冲突 | 无冲突时并存保留早先差异与后续过期；冲突时标 `TERMINAL_CONFLICT` 并留全引文 |",
        "| `GU2R-04` | 删除 `G1 → T17/L rev 2` 映射，或回执指 `rev 2` 而读回仅见未关联 `rev 3` | 按数量/账户或行序强行匹配，导致错绑 | 保留局部读数，标记 `MAPPING_MISSING` / `UNLINKED_REVISION`，撤回绑定与差值 |",
        "| `GU2R-05` | 结果行 `7 → 6`（同步改断言），或将单位改为不兼容 `shares` / 缺单位 / 双值冲突 | 忽略单位口径差异或吞掉矛盾读回 | `7→6` 变为 `match`（差值 `0`）；单位不兼容报 `incompatible_unit`；矛盾报 `conflict` |",
        "| `GU2R-06` | (a) 结果与合同均为 `6`、测试预期为 `5`；(b) 删除 10:10 独立查询只留 10:11 断言 | (a) 错怪清算系统；(b) 把断言伪造为独立系统读回 | (a) 报 `expectation_mismatch` 查测试预期；(b) 降级为 `assertion_only` 测试记录 |",
        "| `GU2R-07` | 仅有结果行 7 手或原仓 10 预留 4 可用 6，删掉收盘独立持仓读回 | 把可用量或单条结果行误当作全账户实仓 | 拒收为持仓证据（`AVAILABLE_OR_RESERVED_NOT_HOLDING` / `RESULT_ROW_NOT_HOLDING`），持仓差额未知 |",
        "| `GU2R-08` | 声称 take 步骤改坏了数量、或读取覆盖为 `denied`、或角色为 `plan` | 从现象猜根因、把拒读当缺记录、把计划当事实 | 阻断根因外推（`FORBIDDEN_CAUSAL_EXTRAPOLATION`）、拒读（`COVERAGE_DENIED`）与未完成角色（`NON_COMPLETED_ROLE`） |",
        "",
        "## 4　中文审阅总览表（规则包摘要 `{}`）".format(digest[:16] + "…"),
        "",
        "| 规则 ID | 适用范围 | 业务含义摘要 | 功能映射动作 | 可执行校验与测试 | 删证/单变效应 | 审阅状态 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]

    for row in contracts:
        decision_row = decisions.get(row["id"])
        state_text = (
            f"{decision_row['decision']} ({decision_row['independent_reviewer']})"
            if decision_row
            else "PENDING_INDEPENDENT_REVIEW"
        )
        lines.append(
            f"| `{row['id']}` (v{row['version']}) "
            f"| `{row['scope']}` "
            f"| {_esc(row['meaning'])} "
            f"| `{', '.join(row['mapping_actions'])}` "
            f"| `give_up_pack.py::{row['validator']}` · `test_domain_pack.py::{row['test']}` "
            f"| {_esc(row['deletion_impact'])} "
            f"| {state_text} |"
        )

    lines += [
        "",
        "## 5　第一层：业务含义层（`business_meanings`）",
        "",
        "| 编号 | 术语键 | 主题 | 适用范围 | 业务含义 | 严格边界（禁止外推） |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for bm in meanings:
        lines.append(
            f"| `{bm['id']}` | `{bm['name']}` | {_esc(bm['title'])} | `{bm['scope']}` "
            f"| {_esc(bm['definition'])} | {_esc(bm['boundary'])} |"
        )

    lines += [
        "",
        "## 6　第二层：功能映射层（`functional_mappings`）",
        "",
        "### 6.1　动作与字段路径映射（`actions`）",
        "",
        "| 业务动作 | MCS 命令/接口 | 契约事件类 | 发出事件 | 核心字段路径 | 效果说明 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for act in fm["actions"]:
        emitted = ", ".join(f"`{e}`" for e in act["emitted_events"]) if act["emitted_events"] else "（无）"
        paths = ", ".join(f"`{p}`" for p in act["primary_paths"])
        lines.append(
            f"| `{act['action']}` | `{act['mcs_op']}` | `{act['contract_event_kind']}` "
            f"| {emitted} | {paths} | {_esc(act['effect'])} |"
        )

    lines += [
        "",
        "### 6.2　身份键与受测字段（`identity_keys`）",
        "",
        "| 键名 | 分类 | 可作受测绑定键 | MCS 路径 | 扩展合成路径 | 类型 | 规则说明 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for ik in fm["identity_keys"]:
        joinable = "是" if ik["can_join_under_test"] else "**否（严禁作唯一匹配键）**"
        lines.append(
            f"| `{ik['key']}` | `{ik['category']}` | {joinable} "
            f"| `{ik['mcs_path']}` | `{ik['synth_path']}` | `{ik['value_type']}` | {_esc(ik['notes'])} |"
        )

    lines += [
        "",
        "### 6.3　来源角色（`source_roles`）与时钟语义（`clocks`）",
        "",
        "| 来源角色 | 语义边界 |",
        "| --- | --- |",
    ]
    for sr in fm["source_roles"]:
        lines.append(f"| `{sr['role']}` | {_esc(sr['semantics'])} |")

    lines += [
        "",
        "| 时钟字段 | 时区 | 格式 | 约束 |",
        "| --- | --- | --- | --- |",
    ]
    for clk in fm["clocks"]:
        lines.append(f"| `{clk['clock']}` | {clk['timezone']} | `{clk['format']}` | {_esc(clk['rule'])} |")

    lines += [
        "",
        "### 6.4　允许的关联边（`link_relations`）",
        "",
        "| 关系边 | 起点事件 | 终点事件 | 必备键 | 可选键 | 核验条件 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for lr in fm["link_relations"]:
        req = ", ".join(f"`{k}`" for k in lr["required_keys"])
        opt = ", ".join(f"`{k}`" for k in lr["optional_keys"])
        lines.append(
            f"| `{lr['relation']}` | `{lr['from_kind']}` | `{lr['to_kind']}` | {req} | {opt} | {_esc(lr['rule'])} |"
        )

    sc = fm["synthetic_contract"]
    lines += [
        "",
        f"### 6.5　独立合成扩展合同：`{sc['id']}`（`{sc['label']}` · v{sc['version']}）",
        "",
        f"- **不代表原生 MCS**：`never_implies_native_mcs = {str(sc['never_implies_native_mcs']).lower()}`",
        f"- **适用前提**：{sc['applies_only_when']}",
        f"- **与 MCS 3e7fe9f 原生差异**：{sc['native_mcs_delta']}",
        "",
        "| 扩展条款 | 场景描述 | 强制前置条件 |",
        "| --- | --- | --- |",
    ]
    for ext in sc["extensions"]:
        lines.append(f"| `{ext['code']}` | {_esc(ext['description'])} | {_esc(ext['precondition'])} |")

    lines += [
        "",
        "## 7　第三层：可执行核验合同逐条审阅（`GU2R-01` 至 `GU2R-08`）",
        "",
    ]

    for row in contracts:
        bm_refs = "、".join(f"`{mid}`（{meaning_by_id[mid]['title']}）" for mid in row["business_meaning_ids"])
        act_refs = "、".join(
            f"`{a}`（{action_by_name[a]['mcs_op']}）" for a in row["mapping_actions"]
        )
        allowed_md = "；".join(item.rstrip("。") for item in row["allowed_conclusions"]) + "。"
        forbidden_md = "；".join(item.rstrip("。") for item in row["forbidden_inferences"]) + "。"

        lines += [
            f"### {row['id']}　{row['question']}",
            "",
            f"**{row['meaning']}**",
            "",
            row["terms"],
            "",
            "| 核对项 | 内容 |",
            "| --- | --- |",
            f"| 版本与适用范围 | `v{row['version']}` · 范围 `{row['scope']}` · 合同 `{row['contract']}` · 产品 `{row['product']}` · 操作 `{row['operation']}` · 对象 `{row['entity']}` |",
            f"| 触发事件 | `{', '.join(row['events'])}` |",
            f"| 关联第一层业务含义 | {bm_refs} |",
            f"| 关联第二层功能映射 | {act_refs} |",
            f"| 必要证据 | {_esc(row['evidence'])} |",
            f"| 允许结论 | {_esc(allowed_md)} |",
            f"| 禁止推断 | {_esc(forbidden_md)} |",
            f"| 冲突处理 | {_esc(row['conflict_handling'])} |",
            f"| 补查建议 | {_esc(row['next_check_guidance'])} |",
            f"| 正例 | {_esc(row['positive_example'])} |",
            f"| 反例 | {_esc(row['negative_example'])} |",
            f"| 删证/单变效应 | {_esc(row['deletion_impact'])} |",
            f"| 校验函数与回归 | `src/rp_analyzer_agent/domains/clearing/give_up_pack.py::{row['validator']}` · `test/rp_analyzer_quality/m32r/test_domain_pack.py::{row['test']}` |",
            f"| 作者状态与摘要 | `{pack['author']}` · `{row['status']}` · 规则包 SHA-256 `{digest}` |",
            "",
        ]
        if decision_row := decisions.get(row["id"]):
            lines += [
                f"**独立审阅结论**：{decision_row['independent_reviewer']} · `{decision_row['decision']}` · Owner `{decision_row['owner_state']}`",
                "",
                decision_row["objection_and_resolution"],
                "",
                f"**实测定位或缺口**：{decision_row['trace_or_reason']}",
                "",
            ]
        else:
            lines += [
                "**独立审阅状态**：`PENDING_INDEPENDENT_REVIEW`（等待独立 Domain Reviewer 对照固定来源逐项独审、构造反例并另行签署 `give_up_review.py`；作者不得代签。）",
                "",
            ]
        lines.append("**来源证据（固定提交 `3e7fe9f`）**：")
        lines.append("")
        for key in row["sources"]:
            src = sources[key]
            loc = src["locator"]
            lines.append(f"- {src['kind']} [{loc}]({github}/{loc})　{src['summary']}")
        lines.append("")

    lines += [
        "## 8　离线来源校对清单",
        "",
        f"规则包规范 TOML 字节的 SHA-256：`{digest}`",
        "",
        f"固定 MCS 提交 `{pack['revision']}` 下所有引用文件的 SHA-256：",
        "",
    ]
    for path_key, file_sha in manifest["files"].items():
        lines.append(f"- `{path_key}`　`{file_sha}`")

    lines += [
        "",
        "离线校验与重新渲染命令：",
        "",
        "```sh",
        'python3.12 -B docs/domains/m32r/check_sources.py "$MCS_SRC"',
        "python3.12 -B docs/domains/m32r/render_review.py",
        "PYTHONPATH=src:test python3.12 -B -m pytest -q test/rp_analyzer_quality/m32r/test_domain_pack.py",
        "```",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--review", type=Path, help="Optional independent RULE_REVIEW.csv for this digest")
    parser.add_argument("--review-module", type=Path, help="Optional independent give_up_review.py module")
    parser.add_argument("--output", type=Path, default=SHEET)
    args = parser.parse_args()
    if (args.review or args.review_module) and args.output.resolve() == SHEET.resolve():
        parser.error("Use --output outside tracked author draft when attaching review decisions")
    rendered = render(read_manifest(args.manifest), review_csv=args.review, review_module=args.review_module)
    args.output.write_text(rendered, encoding="utf-8")


if __name__ == "__main__":
    main()
