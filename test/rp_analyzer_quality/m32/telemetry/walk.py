"""Generate an offline Chinese guide solely from verified Phoenix IDs and approved categories."""

import argparse
from collections import defaultdict
from html import escape
from pathlib import Path
from urllib.parse import quote, urlencode

from .project import REASONS, read


HOST = "http://127.0.0.1:16231"
WHY = {
    "OTHER_REQUEST": "这份接收回执属于另一笔申请",
    "UNBOUND_RECEIPT": "没有唯一匹配的申请，不能绑定接收回执",
    "SAME_REQUEST": "回执与同一笔申请匹配",
    "NO_POSITION_READBACK": "缺少独立持仓读回，不能用测试预期代替",
    "NO_RECEIPT": "还缺目标申请的接收决定",
    "TERMINAL_CONFLICT": "同一申请的终态互相冲突",
    "EXPLICIT_OBSERVATION": "原次记录直接支持这项观察",
    "OTHER_TARGET_OR_ROUND": "目标或检查轮次不同，不能借用阻塞清单",
    "SAME_TARGET_AND_ROUND": "清单与目标处于同一轮检查",
    "BLOCKERS_UNKNOWN": "本轮没有充分的阻塞明细",
    "EARLIER_ROUND": "上一轮证据不能说明当前情况",
    "NO_STATUS": "未读到目标状态", "NO_DECISION": "没有明确决定",
    "NOT_OBSERVED": "缺少直接观察", "DISPLAY_LIMITS": "展示容量有限",
    "AMBIGUOUS_SCOPE": "不能唯一确定作用域", "SELECTED": "规则在当前范围适用",
    "DISABLED": "当前配置关闭规则", "OUT_OF_SCOPE": "不属于适用范围",
    "OTHER_PROJECT": "与固定项目不同", "RUN_UNPROVEN": "无法确认同一次运行",
    "OTHER_LAB_REVISION": "实验环境或修订不匹配", "BUSINESS_DAY_UNPROVEN": "无法确定业务日",
    "PACK_MISMATCH": "规则清单与固定版本不一致", "PACK_INVALID": "规则包格式无效",
    "REVIEW_REQUIRED": "尚未完成独立复审", "NO_APPLICABLE_RULE": "没有适用条文",
    "DISPUTED": "条文存在异议", "WITHDRAWN": "条文已撤回", "SOURCE_MISSING": "来源不全",
    "DUPLICATE_RULE": "条文编号重复", "ACCESS_DENIED": "无权使用证据", "ACCESS_REVOKED": "权限已撤回",
    "BUDGET_EXHAUSTED": "读取额度用尽", "DEADLINE_EXCEEDED": "已超时", "CLOCK_UNCERTAIN": "时钟异常",
    "INCOMPATIBLE": "输入不兼容", "STORAGE_ERROR": "存储失败", "UPSTREAM_ERROR": "上游读取失败",
    "INTERNAL_ERROR": "服务内部失败",
} | REASONS
LANES = {
    "live": "本机 RP 实链开发例", "development": "开发对照", "confirmation": "冻结确认",
    "probe": "受控负例 · 合成投递探针，排除在研究外", "control": "固定响应 · 导出对照",
}
HEADER = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>M3.2 · Phoenix 走读</title>
<style>
body{font:16px/1.65 system-ui;color:#172f40;background:#f6f7f5;max-width:1120px;padding:2vw;margin:auto}
section{margin:2em 0}article{padding:1em 1.3em;background:white;border-top:2px solid #d5dfdd}
a{color:#006d71;text-decoration:underline;text-underline-offset:3px;margin-right:1em}
b{color:#113d60} small,code{color:#405762;overflow-wrap:anywhere}
h1,h2{letter-spacing:.02em;line-height:1.35} h3{margin:.4em 0}
summary{cursor:pointer}p{margin:.5em 0} .metric{display:inline-block;margin:.3em .6em .2em 0}
.pass{color:#0a6659}.fail{color:#a53622}dt{font-weight:bold;font-family:monospace}
</style><body><small>RP Analyzer　 /　 M3.2　 /　 Phoenix 23.0.0　 /　 本机合成数据</small>
<h1>从一次拒绝追到最终评分</h1>
<p>先在同一浏览器登录 <a href="http://127.0.0.1:16231" target="_blank" rel="noreferrer">Phoenix</a>
再回到本页。每个链接打开一个已回读的对象。选择 Attributes 看判定，选择 Annotations 看 CODE。</p>
<ol><li>转出例先看申请受理，再看另一申请的回执。对照同一申请的状态和后续过期记录。缺少持仓读回时仍保留缺口。</li>
<li>批次例核对目标、轮次别名和同轮阻塞清单。另一轮清单不能填补当前缺口。遇到接管时先看中断，再看恢复剩余额度和核权。</li>
<li>同例对照里的 observations 只保留授权报告的受控类别和本次别名。A、B 共享一个输入，跨运行别名独立。选择评分过程查看四个步骤，再点终版 GET 核对六项注释。</li></ol>
<p>严格分由五个适用维度决定。空分表示不适用。缺失结束时间的跨度按起点显示，标为 missing_end，不能据此推算耗时。</p>"""


def anchor(url: str, label: str) -> str:
    return f'<a href="{escape(url)}" target="_blank" rel="noreferrer">{escape(label)}</a>'


def trace_link(row: dict, span: dict, label: str) -> str:
    query = urlencode({"selectedSpanNodeId": span["node"]})
    path = f'/projects/{quote(row["project"], safe="")}/traces/{span["context"]["trace_id"]}'
    return anchor(HOST + path + "?" + query, label)


def compare_link(index: dict, rows: list[dict]) -> str:
    query = urlencode(dict(experimentId=[r["experiment"] for r in rows],
                           selectedExampleId=rows[0]["dataset_example"]), doseq=True)
    label = "同例对照" if len(rows) > 1 else "终版输出"
    return anchor(f'{HOST}/datasets/{index["dataset"]}/compare?{query}', label)


def run_detail(row: dict) -> str:
    output = row["output"]
    links = []
    decisions = {}
    for span in row["spans"]:
        attrs = span["attributes"]
        name = span["name"]
        if name == "investigation.execute":
            links.append(trace_link(row, span, "中断前" if attrs["outcome"] == "missing_end" else "主执行"))
        if name in ("resume", "reauthorize", "project", "evaluation.score"):
            label = {"resume": "恢复", "reauthorize": "再次核权", "project": "投影", "evaluation.score": "评分过程"}
            links.append(trace_link(row, span, label[name]))
        if span["context"]["span_id"] == row["readback"]:
            label = "停止点 · CODE" if "terminal_status" in output else "终版 GET · CODE"
            links.append(trace_link(row, span, label))
        if name in ("bind_event", "verify_claim", "identify_gap", "check_conflict") and attrs.get("reason"):
            key = attrs["reason"], attrs.get("role"), attrs.get("state")
            label = " ".join(filter(None, (attrs.get("rule"), attrs.get("decision"), attrs["reason"],
                                           attrs.get("role"), attrs.get("state"))))
            decisions[key] = trace_link(row, span, label)
    scores = []
    for metric in ("strict", "scope", "evidence", "bounds", "gaps", "next_check"):
        grade = row["results"][metric]
        number = grade["score"]
        cls = "pass" if number == 1 else "fail" if number == 0 else ""
        explanation = grade["explanation"] if number != 1 else ""
        scores.append(f'<span class="metric {cls}">{metric} {number if number is not None else "—"} '
                      f'{escape(explanation)}</span>')
    visible = "　".join(decisions.values())
    outcome = (escape(output["terminal_status"]) if "terminal_status" in output
               else f'可见事实 {output["facts"]} · 报告 {escape(output["report"][:12])}')
    return (f'<p><b>{escape(row["arm"])} · {row["rep"]}</b>　{"".join(links)}</p>'
            f'<small>{escape(output["mode"])} · 模型 {escape(output["model_mode"])} · '
            f'{outcome}</small>'
            f'<div>{"".join(scores)}</div>' + (f"<p>{visible}</p>" if visible else ""))


def section(index: dict) -> str:
    group = defaultdict(list)
    for row in index["runs"]:
        group[row["example"]].append(row)
    body = [f'<section><h2>{LANES[index["lane"]]} · {len(group)} 个输入</h2>',
            '<details><summary>核对版本</summary>']
    for k in ("candidate", "pack", "grader", "dataset", "version", "batch"):
        body.append(f'<p>{k}　<code>{escape(index[k])}</code></p>')
    body.append("</details>")
    for example, rows in group.items():
        rows.sort(key=lambda r: (r["arm"], r["rep"]))
        rules = {s["attributes"].get("rule", "")[:2] for r in rows for s in r["spans"]}
        family = "J03 · 成交转出" if "GU" in rules else "J19 · 批次" if "CC" in rules else "输入"
        body.append(f'<article><h3>{family}　<code>{escape(example[:12])}</code>　{compare_link(index, rows)}</h3>')
        body.extend(run_detail(r) for r in rows)
        body.append("</article>")
    return "".join(body) + "</section>"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("receipts", nargs="+", type=Path)
    args = parser.parse_args()
    dictionary = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in sorted(WHY.items()))
    content = "".join(section(read(path / "index.json")) for path in args.receipts)
    args.out.write_text(HEADER + content + "<h2>原因码</h2><dl>" + dictionary + "</dl></body></html>")
