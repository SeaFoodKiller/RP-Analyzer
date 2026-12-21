"""Build a Chinese comparison guide from verified local IDs. No network or browser dependency."""

import argparse
from collections import defaultdict
from html import escape
from pathlib import Path
from urllib.parse import urlencode

from ..telemetry.project import read
from ..telemetry.walk import HOST, anchor, trace_link
from .project import STRATEGIES


HEADER = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>M3.2 补充实验 · 逐例核对</title><style>
body{font:16px/1.6 system-ui;color:#172e42;background:#f4f6f7;max-width:1230px;padding:2vw;margin:auto}
article,details{background:#fff;margin:1em 0;padding:1em;border-left:3px solid #006c74}
a{color:#006568;text-underline-offset:3px;margin-right:.65em}
code,small{font-size:.86em;color:#455669;overflow-wrap:anywhere}body{overflow-wrap:anywhere}
h1,h2,h3{line-height:1.28}h3{margin:.5em 0}p{margin:.45em 0}summary{cursor:pointer}
table{width:100%;border-collapse:collapse;font-size:.94em}td,th{padding:.5em;border-bottom:1px solid #dae1e3;
text-align:left;font-variant-numeric:tabular-nums}th{background:#f2f6f6}.table{overflow:auto}td{white-space:nowrap}
.pass{color:#086449;font-weight:bold}.fail{color:#ae3d22;font-weight:bold}.contrast{margin:.7em 0}
</style><body><small>RP Analyzer　 /　 M3.2 补充实验　 /　 Phoenix 23.0.0　 /　 本机合成数据</small>
<h1>同一份可见证据，结论和评分怎样变化？</h1>
<p>先登录 <a href="http://127.0.0.1:16231" target="_blank" rel="noreferrer">本机 Phoenix</a>
再回到此页。逐例对照直接打开同一输入的两份运行。Trace 的 Attributes 展示判定与匿名证据，授权 GET 的 Annotations 展示 CODE。</p>
<article><h3>如何读一条结果</h3>
<p>A 为原 FIX，B0 增加事件重建，B 再增加领域条文。C0 在 B0 上加入模型，C 在 B 上加入模型。
Cblind 复用 C0 的同一份模型回答，使用 C 的程序校验。Drop 删除选定规则，Swap 替换选定规则。</p>
<p>模型调用是独立的实测 Trace。服务读取固定回答时，worker 显示 off，propose 显示 recorded，
两者均不另发请求。A、B 为历史运行的隔离副本，原执行键和时间保留。正式模型组的三次重复各有独立实验。</p>
<p>F1 依次列出原始候选、通过核验的候选、新增项、投影前全部事实、最终授权报告。
模型组前三列只评价模型部分。空白表示不适用。严格分来自终版五维 CODE，报警数供独立复核。</p></article>"""


def compare(index: dict, rows: list[dict], title: str) -> str:
    query = urlencode(dict(experimentId=[r["experiment"] for r in rows],
                           selectedExampleId=rows[0]["dataset_example"]), doseq=True)
    return anchor(f'{HOST}/datasets/{index["dataset"]}/compare?{query}', title)


def trace_links(row: dict, group: dict) -> str:
    spans = row["spans"]
    by_id = {s["context"]["span_id"]: s for s in spans}
    root = next(s for s in spans if s["context"]["trace_id"] == row["workers"][-1] and not s["parent_id"])
    results = [trace_link(row, root, "诊断复执行" if row["output"].get("previous_failure") else "调查")]
    if row["output"].get("provider_trace"):
        owner = group[row["output"]["provider_origin"], row["rep"]]
        provider = next(s for s in owner["spans"] if s["name"] == "model.propose")
        results.append(trace_link(owner, provider, "共享回执" if row["arm"] == "Cblind" else "模型调用"))
    for label, match in (("条文", lambda s: s["name"] == "resolve_domain" and "topic" in s["attributes"]),
                         ("判定", lambda s: s["attributes"].get("decision") == "REJECT"),
                         ("回放", lambda s: s["name"] == "propose")):
        selected = next((s for s in spans if match(s)), None)
        if selected:
            results.append(trace_link(row, selected, label))
    results.append(trace_link(row, by_id[row["readback"]], "GET 注释"))
    results.append(trace_link(row, by_id[row["evaluation"]["context"]["span_id"]], "评分"))
    if "source" in row:
        source = row["source"]
        url = f'{HOST}/projects/{source["project"]}/traces/{source["workers"][-1]}'
        results.append(anchor(url, "原调查"))
    return "".join(results)


def comparison_table(items: list[dict]) -> str:
    group = {(r["arm"], r["rep"]): r for r in items}
    rows = []
    for key in sorted(group, key=lambda x: (list(STRATEGIES).index(x[0]), x[1])):
        row = group[key]
        fields = row["output"]["stages"]
        metrics = []
        for field in ("raw", "verified", "added", "combined", "final"):
            value = fields.get(field, {}).get("f1")
            metrics.append(f"<td>{value:.3f}</td>" if value is not None else "<td>—</td>")
        score = row["results"]["strict"]["score"]
        cls = "pass" if score == 1 else "fail"
        alarms = row["evaluation"]["attributes"]["critical"]
        rows.append(f'<tr><td>{escape(row["arm"])} · {row["rep"]}</td><td class="{cls}">{score}</td>'
                    f'<td>{alarms}</td>{"".join(metrics)}<td>{trace_links(row, group)}</td></tr>')
    return ('<div class="table"><table><thead><tr><th>策略 · 重复</th><th>严格</th><th>报警</th>'
            '<th>候选</th><th>核验</th><th>新增</th><th>全部</th><th>终版</th><th>执行与评分</th>'
            '</tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>")


def contrasts(index: dict, items: list[dict]) -> str:
    group = {(r["arm"], r["rep"]): r for r in items}
    if len(group) == 1:
        return compare(index, items, "打开开发运行")
    text = [compare(index, [group["A", 1], group["B0", 1]], "B0 − A"),
            compare(index, [group["B0", 1], group["B", 1]], "B − B0"),
            compare(index, [group["B", 1], group["Drop", 1]], "删除规则"),
            compare(index, [group["B", 1], group["Swap", 1]], "替换规则")]
    for rep in (1, 2, 3):
        controls = [f'<p>第 {rep} 次　']
        for left, right in (("C0", "B0"), ("C", "C0"), ("C", "B"), ("C", "Cblind"), ("Cblind", "C0")):
            pair = [group[a, rep if a.startswith("C") else 1] for a in (right, left)]
            controls.append(compare(index, pair, f"{left} − {right}"))
        text.append("".join(controls) + "</p>")
    return "".join(text)


def section(index: dict, title: str) -> str:
    groups = defaultdict(list)
    for row in index["runs"]:
        groups[row["example"]].append(row)
    body = [f'<h2>{title} · {len(groups)} 个输入 · {len(index["runs"])} 份报告</h2>',
            f'<small>补充候选 {escape(index["candidate"])}　评分器 {escape(index["grader"])}</small>']
    if index["lane"] == "supplement":
        first = {r["arm"]: r["experiment"] for r in index["runs"] if r["rep"] == 1}
        for title, arms in (("六组首轮诊断概览", ("A", "B0", "B", "C0", "C", "Cblind")),
                            ("规则对照概览", ("B", "Drop", "Swap"))):
            query = urlencode({"experimentId": [first[arm] for arm in arms]}, doseq=True)
            body.append(anchor(f'{HOST}/datasets/{index["dataset"]}/compare?{query}', title))
    for number, (example, items) in enumerate(groups.items(), 1):
        rules = {s["attributes"].get("rule", "")[:2] for r in items for s in r["spans"]}
        family = "J03 转出申请" if "GU" in rules else "J19 批次检查" if "CC" in rules else "输入"
        mode = "实链" if items[0]["output"]["mode"] == "live_service" else "回放"
        body.append(f'<details {"open" if number == 1 else ""}><summary>{number:02}　{family} · {mode}　'
                    f'<code>{escape(example[:16])}</code></summary><div class="contrast">'
                    f'{contrasts(index, items)}</div>{comparison_table(items)}</details>')
    return "".join(body)


def failure_section(index: dict, diagnostic: dict | None) -> str:
    recoveries = {r["output"]["execution"]: r for r in diagnostic["runs"]} if diagnostic else {}
    lines = [f'<h2>首轮未发布 · {len(index["runs"])} 次</h2><article>',
             '<p>这些执行在回放候选前停止，严格分为 0，五维不适用。CODE 绑定停止节点。'
             '下方完整对照采用同一份已计量回答做诊断复执行，保留首败记录。</p>']
    for row in index["runs"]:
        out = row["output"]
        by_id = {s["context"]["span_id"]: s for s in row["spans"]}
        links = [compare(index, [row], "故障运行"), trace_link(row, by_id[row["readback"]], "停止与 CODE"),
                 trace_link(row, by_id[row["evaluation"]["context"]["span_id"]], "无报告评分")]
        if diagnostic:
            matched = recoveries[out["diagnostic_execution"]]
            if matched["output"].get("previous_failure") != out["execution"]:
                raise ValueError("unmatched diagnostic execution")
            worker = next(s for s in matched["spans"] if not s["parent_id"]
                          and s["context"]["trace_id"] == matched["workers"][-1])
            links.append(trace_link(matched, worker, "诊断复执行"))
        label = f'{out["arm"]} · {out["rep"]}　{out["example"][:16]}　{out["stop"]}'
        lines.append(f'<p><code>{escape(label)}</code>　{"".join(links)}</p>')
    return "".join(lines) + "</article>"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory
    pages = [section(read(folder / lane / "index.json"), title)
             for lane, title in (("confirmation", "探索性对照"), ("development", "开发联调"))
             if (folder / lane / "index.json").exists()]
    fault_index = folder / "faults/index.json"
    matched_index = folder / "confirmation/index.json"
    if fault_index.exists():
        pages.insert(0, failure_section(read(fault_index), read(matched_index) if matched_index.exists() else None))
    if not pages:
        raise ValueError("No verified receipts")
    (folder / "index.html").write_text(HEADER + "".join(pages) + "</body></html>")
