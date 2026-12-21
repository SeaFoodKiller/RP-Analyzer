"""Generate an offline Chinese review sheet directly from the candidate manifest."""

import hashlib
from pathlib import Path
import tomllib


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "src/rp_analyzer_agent/domains/clearing/mcs_lab.toml"
SHEET = Path(__file__).with_name("MCS_LAB.zh-CN.md")


def render(content: bytes) -> str:
    manifest = tomllib.loads(content.decode())
    pack, sources = manifest["pack"], manifest["sources"]
    digest = hashlib.sha256(content).hexdigest()
    github = "https://github.com/SeaFoodKiller/mini-clearing-system/blob/" + pack["revision"]
    title = "IF 成交转出" if len(manifest["rules"]) == 4 else "IF 成交转出与 CCD 批次"
    lines = [
        f"# {title} · 中文审阅稿 {pack['version']}",
        "",
        "**作者草案，待独立审查、二线评审及 Owner 决定。** 本稿的对照均为手写示例。"
        "服务读回、Trace 与评分尚未附入，验证函数和用例列出拟核对的位置。",
        "",
        "## 先看一笔失败",
        "",
        "| 同一原次与运行的观察 | 可向 QA 说明的内容 | 依据 |",
        "| --- | --- | --- |",
        "| ① G1 和 G2 均登记给 C，G1 提交获受理 | 受理没有提供接收方决定 | GU-01 |",
        "| ② C 的 GIVE_RECEIPT 记为 G2 ACCEPTED | C 接收的是 G2，G1 仍缺决定 | ①② · GU-02 |",
        "| ③ 09:00 G1 预期 ACCEPTED，实际 PENDING | 断言时 G1 仍待处理，与预期不同 | ①③ · GU-01、GU-03 |",
        "| ④ 20:31 读到 G1 EXPIRED | 另记后续过期，保留早先断言；没有独立持仓读回 | ①③④ · GU-03、GU-04 |",
        "",
        "只删④，G1 的终态恢复为未知。保留④并把②的请求号换为 G1，"
        "②与④就成了互斥终态。两条都要保留，不能选择其中一条作为最终结果。",
        "",
        "## 审阅基线",
        "",
        f"- 清单 `{pack['id']}` · SHA-256 `{digest}`",
        f"- 模拟器 `{pack['environment']}` · 修订 `{pack['revision']}`",
        f"- {pack['scope']}",
        f"- {pack['exclude']}",
        "- 业务约定来自模拟规格和契约。实现仅佐证字段。具体发生情况须引用原次可见日志，"
        "不可用本页替代。若来源冲突、版本不符或撤权，停止对应解释。",
        "",
    ]
    for rule in manifest["rules"]:
        lines += [
            f"## {rule['id']}　{rule['question']}",
            "",
            f"**{rule['meaning']}**",
            "",
            rule["terms"],
            "",
            "| 核对项 | 判断 |",
            "| --- | --- |",
            f"| 适用对象 | {rule['product']} · {rule['operation']} · {rule['entity']} |",
            f"| 必要证据 | {rule['evidence']} |",
            f"| 证据不足 | {rule['insufficient']} |",
            f"| 冲突 | {rule['conflict']} |",
            f"| 支持 | {rule['positive']} |",
            f"| 相邻反例 | {rule['negative']} |",
            f"| 只改一处 | {rule['remove']} |",
            f"| 相对预审稿 | {rule['change']} |",
            f"| 责任与结论 | {pack['author']} · {rule['status']} · v{rule['version']} · 替代版本 {rule['replaces']} |",
            f"| 程序与回归 | `lab.py::{rule['validator']}` · `test_lab.py::{rule['test']}` |",
            "",
        ]
        for key in rule["sources"]:
            source = sources[key]
            locator = source["locator"]
            lines.append(f"- {source['kind']} [{locator}]({github}/{locator})　{source['summary']}")
        lines.append("")
    lines += ["## 离线校对", "", "固定修订下各原文件的 SHA-256 如下。段落释义见各条来源。", ""]
    lines += [f"- `{path}`　`{digest}`" for path, digest in manifest["files"].items()]
    lines += [
        "",
        "仓库内清单位于 `src/rp_analyzer_agent/domains/clearing/mcs_lab.toml`，"
        "程序与清单同目录。用例在 `test/rp_analyzer_quality/m32/domain/`。"
        "在仓库根目录执行 `python3.12 -B docs/domains/render.py` 可重新生成本稿。",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    SHEET.write_text(render(MANIFEST.read_bytes()), encoding="utf-8")
