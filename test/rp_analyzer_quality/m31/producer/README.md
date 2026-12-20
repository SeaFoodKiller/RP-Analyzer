# M3.1 合成清算数据

这里是独立测试端。真实 MCS 指令和回执保存在本机实验目录。只有 `inputs/*.json` 的允许内容可以进入候选抽取。文件名、分区、生成参数、原生运行号、对照值和来源映射全部留在测试端。独立评价者另行决定准入、可证范围和评分。每个失败均由测试侧错误预期引出。

## 本机开发集

在 Analyzer 仓库根目录运行。准备干净的本机 [MCS 交接检出](https://github.com/SeaFoodKiller/mini-clearing-system/commit/3e7fe9fe614fe2e626ae763e67066646aaaccd67)，把绝对路径赋给环境变量 `MCS_ROOT`。该检出与受测父提交 `01a7db10710778dea0131a1d385e81744f53897c` 仅有文档差异。使用 Python 3.12，MCS 自带的 `requirements.txt` 固定依赖。脚本会检查版本、工作树、回环地址及实例身份。请在本机 18931 空闲时运行，使用无 RP、模型或公司凭据的终端。

```sh
set -eu
umask 077
export MCS_ROOT
test -d "$MCS_ROOT"
export PATH="$(dirname "$(uv python find 3.12)"):$PATH"
export MCS_PORT=18931 MCS_URL=http://127.0.0.1:18931
export NO_PROXY=127.0.0.1,localhost
P="$PWD/test/rp_analyzer_quality/m31/producer"
work="$(mktemp -d /tmp/m31-inputs.XXXXXX)"
export MCS_HOME="$work/mcs"
(cd "$MCS_ROOT" && ./mcs install && ./mcs up --local)
trap '(cd "$MCS_ROOT" && ./mcs down --preserve)' EXIT
(cd "$MCS_ROOT" && ./mcs doctor)
py="$MCS_ROOT/.venv/bin/python"
"$py" "$P/build.py" --out "$work/dev"
printf '%s\n' next next next next | "$py" "$P/drive.py" J02 --receipt "$work/original.json"
printf '%s\n' next next next next | "$py" "$P/drive.py" J02 --control --receipt "$work/retry.json"
(cd "$MCS_ROOT" && ./mcs down --preserve)
trap - EXIT
"$py" -BS "$P/checks.py" "$work/dev" -v
```

`drive.py` 用四次 `next` 对应四个 Cucumber 步骤。第一步建立初始账本，第二步执行指令，第三步读取业务检查点，第四步重读同一快照并输出断言两端。Ruby 对 `expected` 和 `actual` 作真实比较。终端示例只驱动 MCS，不上报 RP。上报时只记录各步 `fragments` 的 `text`。末行的 `run_ref` 与 `revision` 仅供测试端关联。每次调用都会创建独立运行，拒绝覆盖旧回执。

## 样本与复核

| 业务问题 | 入口与方法 | 开发对照 |
|---|---|---|
| 测试和报表是否在比较同一个金额 | [recipes.py](recipes.py) 的 `quote_commands` 生成跨日指令。[logs.py](logs.py) 的 `TestLog.quote` 按业务日和指定已发布报告的 ID、修订选取账户总额，另列系列组件。测试用 Decimal 单独计算预期 | A-HOUSE 于 2026-09-14 的 R2 修订 2。试算 V2 得 900 HKD，账户和唯一组件各显示 800 HKD，二者不能相加。控制试算 V1 得 800 HKD。删掉试算行后仍能核对金额。两版均未披露实用报价。另一次不同报价时序与后台选择产生相同日志，见 `twin.json`，不占正式槽位 |
| 受理后发生了什么 | [logs.py](logs.py) 的 `transfer` 分开读取拆分、PENDING、接收方决定和收市状态 | 10 张拆成 4 与 6，申请转 4。无接收决定的申请在收市后变成 EXPIRED。去掉决定和截止结果，仍保留受理和仓位断言 |
| IF 在等什么 | [capture.py](capture.py) 的 `Execution.advance` 检查每条命令及即时快照。[logs.py](logs.py) 的 `batch` 逐次保留状态和阻塞项 | 同时出现 TIME 和 FO:SCHEDULED，稍后只剩 FO，另有检查失败。删去阻塞项时保留轮次与可见状态 |
| 提前行权交付了什么 | [logs.py](logs.py) 的 `exercise` 按交付 ID 区分提前和到期分配，逐腿记录状态 | 持有 6 张、提前行权 5 张，每张 533.33 股。整股为 5 × 533，测试错误地将总股数向上取整。另有 B 应付 A 的 16.50 HKD 尾差。删去尾差回执时仍保留股票状态和应付方向 |

[build.py](build.py) 的 `plan` 在写日志前划分父事件。`source_group` 对真实命令序列做摘要，`operation_signature` 去除运行号、样式、无关输出和单纯时钟移动，保留指令次序、业务参数、检查点和关键状态。每个父事件派生两版，保留原引用，少证版只删除 `removed_refs` 标记的一组。日志文字由测试包装层按观测改写，长日志另有明确标注的测试端噪声。两版的 `coverage=complete` 表示所提供日志读取完整，业务事实可能仍缺失。库内开发配方可重建 12 个事件、24 份输入。`inputs.csv` 的开发集 SHA-256 为 `b2f5450b43f9a738e9ff97c212bbc062c54d4bdef14f6cfeda8d5721c325ede5`。

[checks.py](checks.py) 用真实开发回执做 8 项离线检查，覆盖删除报价、修订错配、替换命令、拒绝后状态变化、改名重复以及三个业务族的相邻观察。J19 原模板第七条手工行权按 MCS 合约必须返回 `MANUAL_NOT_APPLICABLE`。首次探针将其误当环境错误。现在只接受指定指令的该拒绝码并要求账本未变，其他意外拒绝立即停止。

## 受限重建

受限参数和未公开写法由造数与评价人员保管。令 `PLAN` 指向冻结的受限 JSON。对两个全新私有目录分别按上述步骤启动独立空库，执行 `"$py" "$P/build.py" --private-plan "$PLAN" --out "$NEW"`，完成后停机。输出包括 `plan.json`、`inputs.csv`、两版可见文件、逐事件回执及独立同表象对照。回执中命令与响应数组从 0 开始，`snapshots` 键为从 1 开始的指令序号。`sources` 给出每个片段的字段路径。失效时保留原目录并在新目录重跑。

在停机后用 [replay.py](replay.py) 重算片段和摘要，核对两次运行的原生身份互不重用。将 `FIRST`、`COLD` 设为两次输出路径，`SHA` 为造数方原始 `inputs.csv` 的预先冻结摘要。独立评价者另行填写参考列，评分清单摘要会随之变化。

```sh
"$py" -BS "$P/replay.py" "$FIRST" --cold "$COLD" --private-plan "$PLAN" --manifest-sha256 "$SHA"
```

本轮 48 个事件、96 份输入。每族开发 3 个、先导 1 个、确认 8 个，另有不计分的同表象对照。两次生产使用独立数据库。942 个命令检查点均可对照，包含 12 条预期拒绝。业务指纹共 48 个。忽略业务参数、只按家族、指令序列与关键状态分组时共有 30 种结构，存在模板相关性。共享宿主机同一用户下仅能证明逻辑隔离。独立准入、真实 RP 回读、模型效果均需其他环节的证据。
