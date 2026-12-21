# MCS LAB 规则与审阅

先看[中文审阅稿](MCS_LAB.zh-CN.md)。[清单](../../src/rp_analyzer_agent/domains/clearing/mcs_lab.py)内的 TOML 文本是业务释义的唯一来源。旧安装检查仅接收 Python 源文件，核对清单时读取其中的原始 UTF-8 字节，不执行清单。清单的初始状态、独立审查意见、二线评审、Owner 决定分别记录。只限本机实验，默认关闭。X03 留出与 X05 全状态覆盖仍无新结论。

## 此次交接

[0.1.2 中文逐条意见](../../../proof/domain/MCS_LAB.reviewed.zh-CN.md)和[独立审阅表](../../../proof/RULE_REVIEW.csv)仅在本机交接工作树可用。八项均为 LAB_REVIEWED，Owner 全部 PENDING。审阅绑定清单摘要 `bc20ab469f90252ce3b9a481e13dd8cf9161f60d4a16f279573d6d340a46ec2b`。原始作者状态保留。[联合交接](../phases/M3_1_FIX_M3_2_HANDOFF.md)记录规则审查通过后应用仍出现的错引与漏报。

## 离线复查

在仓库根目录使用 Python 3.12，令 `MCS` 指向固定修订的独立源码检出。以下第一步仅供编写和审阅时校对文件摘要与行号。调查端不访问该目录。

```sh
python3.12 -B docs/domains/check_sources.py "$MCS"
python3.12 -B docs/domains/render.py
PYTHONPATH=src python3.12 -B -m pytest -p no:cacheprovider -q test/rp_analyzer_quality/m32/domain
```

旧的四条子清单和审阅稿可从提交 `389dd7b97c05233132e450560d0767a43454ffd8` 取回。作者测试只在单个测试进程模拟审查状态，不能激活应用。独立复审通过后，集成负责人按实际摘要和逐条决定更新 [lab_review.py](../../src/rp_analyzer_agent/domains/clearing/lab_review.py)。审阅表的 `review_id` 与 `rule_ids` 应分别填相应条目号，`trace_or_reason` 可填核实过的本机 Markdown 链接或未运行原因。离线生成带独审意见的版本可执行以下命令，结果留在仓库外。

```sh
python3.12 -B docs/domains/render.py --review "$PROOF/RULE_REVIEW.csv" --output "$PROOF/domain/reviewed.zh-CN.md"
```

## 谁能决定什么

[lab.py](../../src/rp_analyzer_agent/domains/clearing/lab.py) 接收服务已授权的原次和单次运行，调查恢复时必须重传最初固定的版本与摘要，且重新核权。服务调用 `select_rules`，先核项目和环境，再按业务日、产品、操作及原文证据类型选条。CCD 的 IF 是调查目标，FO 只允许作为相关记录。成交转出可缺日期，同一运行有已知业务日时由服务传入统一上下文。停用配置、撤回审阅、原包不可用或条文有争议时，保留允许展示的原始观察，撤回依赖该解释的结论。重新加载配置时重启对应实验进程。

服务先验证原文区间、角色、主体和时点，再调用 `supports_fact` 检查事件允许的主张。不能把测试计划当成读回，也不能将模型输入当成授权。模型若获准，只取入选 Rule 的 meaning、evidence 和原次获准日志。主张另存原文引用和规则 ID、版本、包摘要。规则来源见清单，禁止把示例、审阅意见或测试答案加入上下文。

| 业务问题 | 函数与处理方法 | [回归](../../test/rp_analyzer_quality/m32/domain/test_lab.py) |
| --- | --- | --- |
| 提交成功能说明接收了吗？ | `supports_fact` 按提交、回执和快照分别限制角色和状态 | `test_submission_alone_cannot_decide_status` |
| 短回执能归入哪笔？ | `match_receipt` 核对运行、请求号及双方已知字段，重复相同数据仅计一次 | `test_short_receipt_needs_one_matching_request` |
| 后续过期和早先待处理矛盾吗？ | `terminal_outcome` 只汇总已绑定生命周期的实际终态，保留各条原始引文。换成同号接受回执即冲突 | `test_expiry_keeps_earlier_mismatch_and_conflicting_receipts` |
| 谁在等谁？ | `explain_check` 分离目标状态、清单覆盖和同轮等待项。删证后只留下可见状态 | `test_waiting_and_failed_rows_need_an_explicit_link` |
