# M3.1 独立评分与对账

[预登记](PROTOCOL.md) 固定主指标、判定门槛和失败处置。本目录只读研究材料，不连接业务服务、模型或 Phoenix。自检仅使用临时合成对照，不是产品实测结果。评分程序和参考均不得装入应用环境。

## 冷启动

在干净的受测 T 根目录，使用 Python 3.12 标准库。下面的自检可独立执行。

~~~sh
PY=$(uv python find 3.12)
E=test.rp_analyzer_quality.m31.evaluation
"$PY" -BS -m unittest -v "$E.test_grading" "$E.test_study"
"$PY" -BS -m "$E" pins
~~~

后续命令仅供独立评价者在私有环境使用。H 先以两次全新 MCS 运行的历史逐步比对指令、响应和每步快照，通过 [provenance.py](provenance.py) 核实来源路径和删除范围。再独立复核业务计算、近重复、日期和场景语义，分别冻结实际执行与可见参考。前者仅供来源审查。后者由 H 在私有环境持有。相同系统账号下的文件权限只能证明逻辑隔离。

- `ROOT/admitted/inputs.csv` 与 `ROOT/admitted/inputs/<case_id>.json` 保存核准清单和实际输入。每个输入的规范字节均为 UTF-8、对象键排序、紧凑无尾换行的 JSON。不得把表格或案例名称发给提取器。
- `ROOT/references/<case_id>.json` 保存私有独立参考。每个 `unit` 有稳定语义 ID、必答标志、等价形式、可替换的证据组合、分项标签和 QA 要求。每组证据均按原文 Unicode 码点的半开区间定位。别名须事前登记。独立给出禁止结论、未决项以及去除名称和时间平移后的来源指纹和同源簇。输入哈希和答案哈希一一绑定。仅具备公开输入无法评分。
- `STUDY/study.json` 固定 T、输入清单摘要、评分代码及协议摘要、允许的模型修订、选段映射和其他试验参数。评分代码摘要来自本目录所有 Python 文件及协议文件各自 SHA-256 的规范 JSON 映射。清单和配置摘要从事前冻结记录读取，禁止用事后结果反推。角色 H 独立核对真实身份、授权、时间顺序、配置、B/C 请求差异和敏感输出。
- `STUDY/rows/<case_id>.<arm>.<rep>.json` 仅记录已执行键。`STUDY/trials.db` 是物理发送账。评分前停止写入并保持原件。当前预登记样本每模型试验一个请求，只允许裁去无关的心跳片段。实际分块、额外请求或选段变更须另立适配研究。

任务包根目录设为 `KIT`，评价根目录设为 `ROOT`，受测修订、核准清单摘要、试验配置摘要和实际模型版本分别取冻结的 `T`、`INPUTS`、`CONFIG`、`MODEL`。每次复核使用新的私有输出目录 `NEW`，保留第一次结果。

~~~sh
umask 077
"$PY" -BS -m "$E" inventory "$ROOT" "$INPUTS"
"$PY" -IB "$KIT/tools/check_study.py" inventory "$ROOT/admitted/inputs.csv"
"$PY" -BS -m "$E" score "$ROOT" "$STUDY" "$NEW" --tested "$T" --study-sha256 "$CONFIG"
"$PY" -IB "$KIT/tools/check_study.py" score "$ROOT/admitted/inputs.csv" "$NEW/trials.csv" \
  --tested "$T" --study "$CONFIG" --model "$MODEL" --inventory-sha256 "$INPUTS"
~~~

`reconciliation.json` 列缺键、终态和物理账。缺键返回 2，仅保存已有观察，相关分区不汇总主要效果。全量核对通过后才使用包内 score。可疑关键错误返回 1，逐项审查报告错误与证据。版本或回执矛盾抛错并阻塞相应研究。`grades.jsonl` 保存逐键三层、错漏索引和 QA 条件，`summary.json` 保存分层、配对、缺证、稳定性和计量。分项计数按分子、分母列，分母为零时不适用。代码对未登记表达采取保守的未命中判定。复核所有关键错误和歧义时只提供私有的 `review.jsonl`，其中已去除组别和试验身份。复核完成后通过单独的 `review-links.json` 关联原试验并补充争议说明，保留原分数。退出码不能证明真实授权或推广资格。

## 走读一次评测

| 业务问题 | 代码与检查 | 相邻反例 |
| --- | --- | --- |
| 证据是否来自同一次输入 | [inventory.py](inventory.py) · `load_inventory` 校验分区、原始字节、参考和来源指纹 | [test_grading.py](test_grading.py) · `test_duplicate_holdout_after_renaming_is_rejected` |
| 发送后能否把超时换成成功 | [receipts.py](receipts.py) · `check_physical` 对照发送账、请求、回执、用量和原文坐标 | [test_study.py](test_study.py) · `test_ledger_catches_changed_receipts_or_missing_dispatch` |
| 引用 800 能否证明原次实际金额 | [grading.py](grading.py) · `grade_facts` 先匹配角色、主体、时点和币种，再核验决定性位置。正确引用命中，换为旧版或组件则错一项、漏一项 | [test_grading.py](test_grading.py) · `test_wrong_binding_rejects_the_false_claim_and_keeps_the_unaffected_three` |
| 确定性回退能否抬高模型分数 | [__main__.py](__main__.py) · `evaluate` 分开三层，[metrics.py](metrics.py) · `summarize_split` 在事件内配对 | [test_study.py](test_study.py) · `test_544_controls_pair_the_last_timeout_without_diluting_it_with_fallback` 保留一次超时，删除该行后阻塞该分区 |
