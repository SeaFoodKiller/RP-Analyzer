# M3.2 合成清算输入

独立造数端只使用固定 MCS 的本地合成账本。独评另行决定准入、可证范围和评分。原生运行标识、历史、快照、删证组、清单、受限配方和通过对照均留在测试端。应用仅接收本次获准的日志原文和原次上下文。共享宿主账号只能提供逻辑隔离。

## 开发例

从 Analyzer 根目录启动，在 MCS_ROOT 指向干净的独立 MCS 检出后执行。固定提交为 `3e7fe9fe614fe2e626ae763e67066646aaaccd67`。首次按该项目说明用 Python 3.12 和 requirements.txt 准备独立 .venv。以下命令使用空闲的本机端口和全新目录，不需要 RP 或模型权限。

```sh
set -eu
umask 077
export MCS_ROOT
P="$PWD/test/rp_analyzer_quality/m32/producer"
py="$MCS_ROOT/.venv/bin/python"
work=$(mktemp -d /tmp/m32-producer.XXXXXX)
export MCS_HOME="$work/mcs" MCS_PORT=18932 MCS_URL=http://127.0.0.1:18932
export NO_PROXY=127.0.0.1,localhost
(cd "$MCS_ROOT" && ./mcs up --local)
trap '(cd "$MCS_ROOT" && ./mcs down --preserve)' EXIT
"$py" -B "$P/build.py" --out "$work/dev"
"$py" -B "$P/build.py" --adjacent --out "$work/adjacent"
printf '%s\n' next next next next | "$py" -B "$P/drive.py" J03 --receipt "$work/original.json"
(cd "$MCS_ROOT" && ./mcs down --preserve)
trap - EXIT
"$py" -BS "$P/checks.py" "$work/dev" -v
```

[drive.py](drive.py) 每收到一行 next 执行一个 Cucumber 步骤。可将 J03 换为 J19。另起运行加 --control 使用预先登记的通过预期，必须指定新的回执文件。只有 fragments 中的 text 进入测试日志。末步返回 expected、actual 和单位供 Ruby 真实比较。run_ref 和 revision 供测试端关联。测试失败来自故意错误的预期。J19 模板第七条手工行权必须被拒绝且不更改快照。

| 业务问题 | 复核入口 | 对照 |
|---|---|---|
| G2 的决定能解答 G1 吗 | [capture.py](capture.py) 的 Execution.advance 逐指令读取快照，reread 在收市后复读 09:00 的原时点。[logs.py](logs.py) 的 TestLog.transfer 和 compare 分别输出申请、回执和断言 | 09:00 G1 仍是 PENDING，20:31 读到 EXPIRED。相邻例为 09:05 接收 G1。两者各删一条终态证据后文本完全相同，不能由后台真值补写结论 |
| FO 检查失败是否阻塞 IF 第三次检查 | TestLog.batch 将任务状态与指明轮次的明细分行保存。[build.py](build.py) 的 paired_inputs 按原片段删去一条证据 | 删明细后仍保留两项任务状态和前两次 IF 检查。相邻例让 FO 完成后再查 IF。两类相邻例均不计入确认集 |

## 受限复核

在两个全新空库分别运行 build.py。将根输出名依次设为 first、cold。每轮在同一受限目录内先用 --private-plan 指定由造数端保存的冻结 JSON，再对同一库生成开发和相邻对照，输出名分别追加 -dev、-adjacent。每轮结束停机并保留库。配方已包含预先分配的匿名键，勿重新分配。commands、responses、history 数组从零开始，snapshots 从一开始。sources 指到日志的原始字段，removed_refs 仅作删证检查。以下离线复核使用两套同名目录、原配方 PLAN、首次 inputs.csv 的预先登记摘要 SHA 及旧 M3.1 造数目录 HISTORY。

```sh
"$py" -BS "$P/replay.py" "$D/first" "$D/cold" --private-plan "$PLAN" \
    --history "$HISTORY" --manifest-sha256 "$SHA"
```

[replay.py](replay.py) 复核历史命令、响应、逐步快照、引用映射、删证与通过对照。原生运行号、实例、系统时钟与 worker 身份不参与业务相等性。business_keys 排除运行号、移钟和文字样式，保留申请顺序、腿、数量、主体、操作与实际状态。进一步去除业务参数后以操作与关键状态序列分组。比较范围为 M3.1 两族 24 个已存业务事件及本轮四个公开开发事件。共用同一模拟器、起始指令和有限的状态空间，结构去重不能证明统计独立性，也不能外推至实际交易所或未覆盖的 X03、X05。
