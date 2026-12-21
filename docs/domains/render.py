"""Generate an offline Chinese review sheet directly from the candidate manifest."""

import argparse
import csv
import hashlib
from pathlib import Path
import tomllib


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "src/rp_analyzer_agent/domains/clearing/mcs_lab.py"
SHEET = Path(__file__).with_name("MCS_LAB.zh-CN.md")


def read_manifest(path: Path) -> bytes:
    """The review digest is for the literal TOML, independent of packaging."""
    data = path.read_bytes()
    if path.suffix == ".py":
        if not data.startswith(b"TOML = r\'\'\'") or not data.endswith(b"\'\'\'\n"):
            raise ValueError("Malformed LAB data container")
        return data[len(b"TOML = r\'\'\'"):-4]
    return data


def render(content: bytes, review: Path | None = None) -> str:
    manifest = tomllib.loads(content.decode())
    pack, sources = manifest["pack"], manifest["sources"]
    digest = hashlib.sha256(content).hexdigest()
    decisions = {}
    if review:
        with review.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                key = row["review_id"]
                if key in decisions or row["pack_digest"] != digest or key not in row["rule_ids"].split(","):
                    raise ValueError(f"Unmatched review or duplicate rule: {key}")
                decisions[key] = row
        if decisions.keys() != {r["id"] for r in manifest["rules"]}:
            raise ValueError("Incomplete review")
    github = "https://github.com/SeaFoodKiller/mini-clearing-system/blob/" + pack["revision"]
    title = "IF 成交转出" if len(manifest["rules"]) == 4 else "IF 成交转出与 CCD 批次"
    notice = (
        "独立代理意见见各条。待二线评审及 Owner 决定。审阅意见不能启用默认服务。"
        if decisions else
        "作者草案，待独立审查、二线评审及 Owner 决定。服务读回、Trace 与评分尚未附入。"
    )
    lines = [
        f"# {title} · 中文审阅稿 {pack['version']}",
        "",
        f"**{notice}** 下列日志对照均为手写示例，实测材料须另行核对。",
        "",
        "## 先看一笔失败",
        "",
        "| 同一原次与运行的观察 | 可向 QA 说明的内容 | 依据 |",
        "| --- | --- | --- |",
        "| ① G1 和 G2 均登记给 C，G1 提交获受理 | 受理没有提供接收方决定 | GU-01 |",
        "| ② C 的 GIVE_RECEIPT 记为 G2 ACCEPTED | C 接收的是 G2，G1 仍缺决定 | ①② · GU-02 |",
        "| ③ 09:00 G1 预期 ACCEPTED，实际 PENDING | 断言时 G1 仍待处理，与预期不同 | ①③ · GU-01、GU-03 |",
        "| ④ 20:31 读到 G1 EXPIRED | 另记后续过期，保留早先断言。没有独立持仓读回 | ①③④ · GU-03、GU-04 |",
        "",
        "只删④，G1 的终态恢复为未知。保留④并把②的请求号换为 G1，"
        "②与④就成了互斥终态。两条都要保留，不能选择其中一条作为最终结果。",
        "",
        "## 同一轮里，谁在等谁",
        "",
        "在同一原次与运行、同一业务日、周期和修订下，① IF 第三轮为 WAITING，"
        "断言预期 COMPLETED。② FO 的独立记录为 CHECKING_FAILED。"
        "③ IF 第三轮的清单列有 TIME 与 FO:CHECKING_FAILED。",
        "",
        "①② 只分别证明目标等待和上游检查失败。加上③才支持这轮既有时间门又受 FO 阻塞。"
        "删掉③，保留目标差异和上游观察，补查本轮明细。换成第二轮的清单也不能补齐。"
        "FO 哪项检查失败仍未知。依据见 CCD-01 至 CCD-04。",
        "",
        "## 审阅基线",
        "",
        f"- 清单 `{pack['id']}` · SHA-256 `{digest}`",
        f"- 模拟器 `{pack['environment']}` · 修订 `{pack['revision']}`",
        "- 0.1.1 在 0.1.0 子清单（SHA-256 `c097a493854217d576e607ddc6a8443f4afeac4cb359c27fc1fa990a214d8a4e`）基础上合入批次条文。"
        "GU-01、GU-02、GU-03、GU-04 及其来源不变。新增 CCD-01、CCD-02、CCD-03、CCD-04 及所引来源。",
        "- 0.1.2 修订 0.1.1（SHA-256 `05c3f7b2d71c7bb74d1cf90a7a24257958d9810981d1b0cd080681351331f69c`）。"
        "GU-01 明确整条开仓腿。GU-02 区分回执业务字段与事件公共字段。GU-03、GU-04 仅更新共用来源释义或定位。"
        "CCD-01 采纳独审异议，修正检查通过就能解除依赖的歧义。CCD-03 标注手写修订边界，补充开账和报表更正的映射。"
        "CCD-02、CCD-04 未改。完整新摘要须重新独审。",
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
            f"| 作者与初始状态 | {pack['author']} · {rule['status']} · v{rule['version']} · 替代版本 {rule['replaces']} |",
            f"| 程序与回归 | `lab.py::{rule['validator']}` · `test_lab.py::{rule['test']}` |",
            "",
        ]
        if row := decisions.get(rule["id"]):
            lines += [
                f"**独立审阅**　{row['independent_reviewer']} · {row['decision']} · Owner {row['owner_state']}",
                "",
                row["objection_and_resolution"],
                "",
                f"**实测定位或缺口**　{row['trace_or_reason']}",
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
        "仓库内清单位于 `src/rp_analyzer_agent/domains/clearing/mcs_lab.py`，"
        "程序与清单同目录。用例在 `test/rp_analyzer_quality/m32/domain/`。"
        "在仓库根目录执行 `python3.12 -B docs/domains/render.py` 可重新生成本稿。",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", type=Path, help="Local RULE_REVIEW.csv for this digest")
    parser.add_argument("--output", type=Path, default=SHEET)
    args = parser.parse_args()
    if args.review and args.output.resolve() == SHEET.resolve():
        parser.error("Use --output outside the repository to keep local evidence private")
    args.output.write_text(render(read_manifest(MANIFEST), args.review), encoding="utf-8")
