"""Generate the M3.2-R Chinese 5-minute Phoenix walkthrough and offline redacted comparison HTML."""

import argparse
from collections import defaultdict
from html import escape
from pathlib import Path
from urllib.parse import quote, urlencode

from .project import M32R_ARMS, REASONS, assert_redacted_payload, read_json

DEFAULT_PHOENIX_HOST = "http://127.0.0.1:16331"

# Required side-by-side comparison pairs for M3.2-R (specs/03_PROVIDER_PHOENIX.md & 04_EVALUATION.md).
COMPARISON_PAIRS = (
    ("R-B", "R-C", "R-B / R-C（提议层条文效果）"),
    ("R-C", "R-D", "R-C / R-D（同原答业务核验增益）"),
    ("R-D0", "R-D", "R-D0 / R-D（同核验下条文效果）"),
    ("R-S", "R-D", "R-S / R-D（主对照：模型+条文 vs 简单无模型）"),
    ("R-D", "R-E", "R-D / R-E（同事实解释增益）"),
    ("R-S", "R-D0", "R-S / R-D0（无条文模型贡献）"),
    ("R-B", "R-D0", "R-B / R-D0（无条文业务核验）"),
    ("R-A", "R-S", "R-A / R-S（历史基线 vs 简单无模型）"),
)

REASON_EXPLANATIONS = {
    "OTHER_REQUEST": "这份接收回执属于另一笔申请",
    "UNBOUND_RECEIPT": "没有唯一匹配的申请，不能绑定接收回执",
    "SAME_REQUEST": "回执与同一笔申请匹配",
    "NO_POSITION_READBACK": "缺少独立持仓读回，不能用测试预期代替",
    "NO_RECEIPT": "缺少目标申请的接收决定",
    "TERMINAL_CONFLICT": "同一申请的终态互相冲突",
    "EXPLICIT_OBSERVATION": "原次记录直接支持这项观察",
    "OTHER_TARGET_OR_ROUND": "目标或检查轮次不同，不能借用阻塞清单",
    "SAME_TARGET_AND_ROUND": "清单与目标处于同一轮检查",
    "BLOCKERS_UNKNOWN": "本轮没有充分的阻塞明细",
    "EARLIER_ROUND": "上一轮证据不能说明当前情况",
    "NO_STATUS": "未读到目标状态",
    "NO_DECISION": "没有明确决定",
    "NOT_OBSERVED": "缺少直接观察",
    "DISPLAY_LIMITS": "展示容量有限",
    "AMBIGUOUS_SCOPE": "不能唯一确定作用域",
    "SELECTED": "规则在当前范围适用",
    "DISABLED": "当前配置关闭规则",
    "OUT_OF_SCOPE": "不属于适用范围",
    "ACCESS_DENIED": "无权使用证据",
    "ACCESS_REVOKED": "权限已撤回",
    "BUDGET_EXHAUSTED": "读取额度用尽",
    "DEADLINE_EXCEEDED": "已超时",
    "CLOCK_UNCERTAIN": "时钟异常",
    "INCOMPATIBLE": "输入不兼容",
    "STORAGE_ERROR": "存储失败",
    "UPSTREAM_ERROR": "上游读取失败",
    "INTERNAL_ERROR": "服务内部失败",
} | REASONS

HTML_HEADER = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>M3.2-R · 本机 Phoenix 走读与脱敏案例对照</title>
<style>
body{font:16px/1.62 system-ui,-apple-system,sans-serif;color:#172e42;background:#f4f6f7;max-width:1240px;padding:2vw;margin:auto;overflow-wrap:anywhere}
article,details{background:#fff;margin:1em 0;padding:1em 1.25em;border-left:3px solid #006c74}
a{color:#006568;text-underline-offset:3px;margin-right:.75em}
code,small{font-size:.86em;color:#455669}
h1,h2,h3{line-height:1.3}h3{margin:.4em 0}p{margin:.45em 0}summary{cursor:pointer;font-weight:600}
table{width:100%;border-collapse:collapse;font-size:.92em;margin-top:.6em}
td,th{padding:.48em .55em;border-bottom:1px solid #dae1e3;text-align:left;font-variant-numeric:tabular-nums}
th{background:#f2f6f6}.table{overflow:auto}td{white-space:nowrap}
.pass{color:#086449;font-weight:bold}.fail{color:#ae3d22;font-weight:bold}
.note{background:#eef5f5;border-left:3px solid #0a6659;padding:.8em 1em;margin:1em 0}
.pair-row{margin:.45em 0}
dt{font-weight:bold;font-family:monospace}
</style><body>
<small>RP Analyzer　/　M3.2-R (m32r-20261221)　/　Phoenix 23.0.0　/　仅含脱敏合成材料</small>
<h1>M3.2-R 脱敏案例对照与本机 Phoenix 走读</h1>
<p>先在同一浏览器登录 <a href="__HOST__" target="_blank" rel="noreferrer">本机 Phoenix (__HOST__)</a>
再点击下方对照链接。本页同时保留离线脱敏摘要表，即使关闭 Phoenix 也可独立复核每组严格分、物理模型调用数、停止原因与受控原因码。</p>
<div class="note">
<b>可见决策依据 vs 模型私有推理：</b>本机 Phoenix 与本页仅展示可审计的匿名依据（原次/证据别名、页覆盖、受控原因码、规则包摘要、计量计数与独立 CODE 分数），绝不记录或导出原始日志文本、凭据、私有参考答案或模型内部私有思维过程（chain-of-thought）。
</div>
"""


def anchor(url: str, label: str) -> str:
    return f'<a href="{escape(url)}" target="_blank" rel="noreferrer">{escape(label)}</a>'


def compare_url(host: str, dataset_id: str, rows: list[dict]) -> str:
    query = urlencode(
        dict(
            experimentId=[r["experiment"] for r in rows],
            selectedExampleId=rows[0]["dataset_example"],
        ),
        doseq=True,
    )
    return f"{host}/datasets/{dataset_id}/compare?{query}"


def trace_url(host: str, row: dict, span: dict) -> str:
    query = urlencode({"selectedSpanNodeId": span["node"]})
    path = f'/projects/{quote(row["project"], safe="")}/traces/{span["context"]["trace_id"]}'
    return f"{host}{path}?{query}"


def _pick_row(group: dict[tuple[str, int], dict], arm: str, rep: int) -> dict | None:
    if (arm, rep) in group:
        return group[(arm, rep)]
    return group.get((arm, 1))


def build_pair_links(index: dict, items: list[dict], host: str = DEFAULT_PHOENIX_HOST) -> str:
    """Generate side-by-side Phoenix comparison links for R-B/R-C, R-C/R-D, R-D0/R-D, R-S/R-D, R-D/R-E."""
    group = {(r["arm"], r["rep"]): r for r in items}
    reps = sorted({r["rep"] for r in items})
    can_link = all("experiment" in r and "dataset_example" in r for r in items) and "dataset" in index
    blocks = []
    for rep in reps:
        parts = [f'<div class="pair-row"><b>第 {rep} 次重复：</b>']
        found_any = False
        for left_arm, right_arm, title in COMPARISON_PAIRS:
            left = _pick_row(group, left_arm, rep)
            right = _pick_row(group, right_arm, rep)
            if left is None or right is None:
                continue
            # Avoid duplicating deterministic single-rep pairs across rep 2/3 when neither arm varies.
            if rep > 1 and (left_arm, rep) not in group and (right_arm, rep) not in group:
                continue
            found_any = True
            if can_link:
                parts.append(anchor(compare_url(host, index["dataset"], [left, right]), title))
            else:
                parts.append(f"<span>{escape(title)}</span>　")
        if found_any:
            blocks.append("".join(parts) + "</div>")
    return "".join(blocks)


def build_trace_links(row: dict, host: str = DEFAULT_PHOENIX_HOST) -> str:
    if "project" not in row:
        return "<code>离线摘要（未推送）</code>"
    spans = row["spans"]
    by_id = {s["context"]["span_id"]: s for s in spans}
    links = []
    root = next((s for s in spans if s["context"]["trace_id"] == row["workers"][-1] and not s["parent_id"]), None)
    if root and "node" in root:
        label = "诊断复执行" if row["output"].get("attempt_kind") == "diagnostic" else "调查主链"
        links.append(anchor(trace_url(host, row, root), label))
    llm = next((s for s in spans if s["name"] in ("model.propose", "model.explain") and "node" in s), None)
    if llm:
        links.append(anchor(trace_url(host, row, llm), "模型调用" if llm["name"] == "model.propose" else "解释调用"))
    readback = by_id.get(row["readback"])
    if readback and "node" in readback:
        label = "停止点 · CODE" if "terminal_status" in row["output"] else "终版 GET · CODE"
        links.append(anchor(trace_url(host, row, readback), label))
    eval_span = by_id.get(row["evaluation"]["context"]["span_id"])
    if eval_span and "node" in eval_span:
        links.append(anchor(trace_url(host, row, eval_span), "独评步骤"))
    return "".join(links)


def build_case_table(items: list[dict], host: str = DEFAULT_PHOENIX_HOST) -> str:
    arm_order = {arm: idx for idx, arm in enumerate(M32R_ARMS)}
    ordered = sorted(items, key=lambda r: (arm_order.get(r["arm"], 99), r["rep"]))
    rows_html = []
    for row in ordered:
        out = row["output"]
        res = row["results"]
        strict = res["strict"]["score"]
        cls = "pass" if strict == 1 else "fail"
        dims = " / ".join(
            f"{k[0].upper()}:{'—' if res[k]['score'] is None else res[k]['score']}"
            for k in ("scope", "evidence", "bounds", "gaps", "next_check")
        )
        summary = out.get("business_summary", {})
        pages = summary.get("page_count", 0)
        cov = summary.get("coverage", "unknown")
        calls = out.get("physical_calls", 0)
        shared = "（复用）" if out.get("shared_response") else ""
        status_text = out["terminal_status"] if "terminal_status" in out else f"事实 {out.get('facts', 0)}"
        reasons = ", ".join(summary.get("decision_reasons", [])) or out.get("stop", "—")
        rows_html.append(
            f"<tr>"
            f"<td><b>{escape(row['arm'])} · {row['rep']}</b></td>"
            f'<td class="{cls}">{strict}</td>'
            f"<td><code>{escape(dims)}</code></td>"
            f"<td>{row['evaluation']['attributes'].get('critical', 0)}</td>"
            f"<td>{calls}{shared}</td>"
            f"<td>{pages} 页 · {escape(str(cov))}</td>"
            f"<td>{escape(status_text)}</td>"
            f"<td><code>{escape(reasons)}</code></td>"
            f"<td>{build_trace_links(row, host)}</td>"
            f"</tr>"
        )
    return (
        '<div class="table"><table><thead><tr>'
        "<th>组别 · 重复</th><th>严格</th><th>五维 CODE</th><th>严重告警</th>"
        "<th>物理模型调用</th><th>页覆盖</th><th>结果状态</th><th>受控原因码</th><th>本机链接</th>"
        "</tr></thead><tbody>" + "".join(rows_html) + "</tbody></table></div>"
    )


def render_html(indices: list[dict], host: str = DEFAULT_PHOENIX_HOST) -> str:
    for index in indices:
        assert_redacted_payload(index)
    sections = []
    for index in indices:
        grouped: dict[str, list[dict]] = defaultdict(list)
        for row in index["runs"]:
            grouped[row["example"]].append(row)
        parts = [
            f"<section><h2>轨道 {escape(index['lane'])} · {len(grouped)} 个匿名输入 · {len(index['runs'])} 条记录</h2>",
            "<details><summary>核对版本与批次指纹</summary>",
        ]
        for field in ("study_id", "candidate", "pack", "grader", "dataset", "version", "batch"):
            if field in index:
                parts.append(f"<p>{escape(field)}: <code>{escape(str(index[field]))}</code></p>")
        parts.append("</details>")
        for ordinal, (example, items) in enumerate(sorted(grouped.items()), 1):
            parts.append(
                f'<details {"open" if ordinal == 1 else ""}>'
                f"<summary>案例 {ordinal:02d} · 匿名键 <code>{escape(example[:16])}</code> · {len(items)} 组运行</summary>"
                f"{build_pair_links(index, items, host)}"
                f"{build_case_table(items, host)}"
                f"</details>"
            )
        parts.append("</section>")
        sections.append("".join(parts))

    glossary = "".join(
        f"<dt>{escape(code)}</dt><dd>{escape(desc)}</dd>" for code, desc in sorted(REASON_EXPLANATIONS.items())
    )
    return (
        HTML_HEADER.replace("__HOST__", escape(host))
        + "".join(sections)
        + "<h2>受控原因码说明</h2><dl>"
        + glossary
        + "</dl></body></html>\n"
    )


def render_guide_md(indices: list[dict], host: str = DEFAULT_PHOENIX_HOST) -> str:
    """Generate the 5-minute Chinese Phoenix walkthrough and reopen instructions."""
    total_runs = sum(len(idx["runs"]) for idx in indices)
    total_examples = len({r["example"] for idx in indices for r in idx["runs"]})
    total_calls = sum(r["output"].get("physical_calls", 0) for idx in indices for r in idx["runs"])
    lanes = ", ".join(idx["lane"] for idx in indices)

    return f"""# M3.2-R 本机 Phoenix 5 分钟中文走读指南

- **研究编号**：`m32r-20261221`
- **本机地址**：`{host}`（HTTP `16331` / gRPC `16332`，与历史 M3.2 的 `16231` 完全隔离）
- **覆盖轨道**：`{lanes}`（共 {total_examples} 个匿名案例、{total_runs} 条服务运行、{total_calls} 次物理模型调用）
- **离线备用页**：同目录 [`index.html`](./index.html)（无需运行 Phoenix 即可核对五维 CODE、原因码、页覆盖与对照表）

---

## 1. 复开与只读核验指令

```bash
# 1) 检查或启动本轮专用 Phoenix 23.0.0（端口 16331 / 16332）
/Users/nick/.codex/worktrees/m31/lab/phoenix-env/bin/python -B \\
  test/rp_analyzer_quality/m32r/telemetry/serve.py \\
  "$RUN/lab/phoenix" --http-port 16331 --grpc-port 16332

# 2) 按页只读回读核对（零写入，逐页核对 span / annotation / run / CODE 分数）
.venv/bin/python -B -m test.rp_analyzer_quality.m32r.telemetry.publish \\
  --trials "$TRIALS_JSON" --scores "$SCORES_JSON" \\
  --receipts "$RECEIPTS_DIR" --key "$RUN/lab/phoenix/evaluator.key" \\
  --lane confirmation --candidate "$CANDIDATE_SHA" --pack "$PACK_SHA" \\
  --mode verify
```

---

## 2. 5 分钟走读步骤（围绕 6 个业务追问）

打开 `index.html` 并登录 `{host}` 后，任选一个案例按以下顺序核对：

1. **这条调查实际看到了什么？（1 分钟）**
   点开 **调查主链** → `read_pages` 与 `select_context` 的 `Attributes`：核对 `pages`（多页覆盖）、`visible / total / clipped`、`coverage`、`snapshot` 摘要。
2. **哪条规则交给了模型？（45 秒）**
   查看 `resolve_domain` 与 `propose`：核对适用范围、`rule_ids`、`pack_digest`、`model_mode` 以及候选计数。
3. **为什么把 G1 与结果行关联？（1 分钟）**
   查看 `bind_event` / `verify_claim` / `check_conflict`：核对匿名主体 `subject`、证据别名 `evidence`、判定 `ACCEPT / REJECT / CONFLICT` 与受控原因码。
4. **数量为什么多 1 手？（45 秒）**
   查看核验与缺口节点：核对局部事实数、冲突/缺口原因码与授权读回边界，确认未将测试预期冒充独立持仓读回。
5. **哪一项来自模型？（45 秒）**
   点击 **模型调用 / 解释调用**（独立 `LLM` 根 Trace，不伪造父子时序）：查看 `model_revision`、`calls`、Token 用量与 `shared_response`（`R-D0` 复用 `R-B`、`R-D` 复用 `R-C` 时物理调用记为 `0`，绝不重复计费）。
6. **对用户实际显示了什么？（45 秒）**
   点击 **终版 GET · CODE**（或无报告时的 **停止点 · CODE**）查看 `Annotations` 五维 CODE 与 `strict` 严格分，并打开 **独评步骤** 核对四步评审过程。无报告运行如实记 `strict = 0`、`NO_REPORT` 并纳入分母。

---

## 3. 五组必看同例并排对照

在 `index.html` 中，每个案例均提供以下五组同例直达对照链接：

| 对照对 | 回答的核心问题 |
|---|---|
| **`R-B` / `R-C`** | 提议层加入领域条文后，候选与关系提议发生了什么变化？ |
| **`R-C` / `R-D`** | 沿同一份 C 原答，业务核验与确定性模板带来多少增益与拒收代价？ |
| **`R-D0` / `R-D`** | 在完全相同的业务核验下游下，领域条文是否真正产生净增益？ |
| **`R-S` / `R-D`** | 主对照：模型 + 条文能否超过可维护的简单无模型基准？ |
| **`R-D` / `R-E`** | 冻结同一份 D 事实后，模型解释是否新增有据可推翻的调查假设？ |

---

## 4. 可见决策依据与模型私有推理的边界

- **允许进入 Phoenix 与离线页**：匿名原次/主体/证据别名、页数与裁剪计数、受控原因码、规则包摘要、计量用量（调用次数、Token 计数、已知/未知费用状态）、授权报告版本哈希、独立 CODE 评分。
- **严禁进入 Phoenix 与 Git**：原始日志原文、ReportPortal/Gemini/Phoenix/PG 凭据、隐藏参考答案与私有标签映射、完整原始模型请求与响应文本、以及模型私有思维过程（chain-of-thought）。
"""


def write_walkthrough(indices: list[dict], out_dir: Path, host: str = DEFAULT_PHOENIX_HOST) -> dict:
    out_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    html_path = out_dir / "index.html"
    md_path = out_dir / "guide.zh-CN.md"
    html_path.write_text(render_html(indices, host=host), encoding="utf-8")
    md_path.write_text(render_guide_md(indices, host=host), encoding="utf-8")
    return dict(html=str(html_path), guide=str(md_path), lanes=[i["lane"] for i in indices])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--host", default=DEFAULT_PHOENIX_HOST)
    parser.add_argument("receipts", nargs="+", type=Path, help="Receipt directories containing index.json or index files")
    args = parser.parse_args()

    indices = []
    for path in args.receipts:
        target = path / "index.json" if path.is_dir() else path
        indices.append(read_json(target))
    result = write_walkthrough(indices, args.out_dir.resolve(), host=args.host)
    print(result)


if __name__ == "__main__":
    main()
