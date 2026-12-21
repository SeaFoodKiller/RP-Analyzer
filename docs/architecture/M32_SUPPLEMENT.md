# M3.2 补充实验 · 业务判断实际落在哪里

[实验报告](../phases/M3_2_SUPPLEMENT.md) · [独立评价](../evaluation/M3_2_SUPPLEMENT.md) · [原架构契约](M32_CONTRACT.md)

## 读图之前

本次只变更实验。应用源码新增 [service/supplement.py](../../src/rp_analyzer_agent/service/supplement.py)，没有更改原服务路由、默认配置、领域包、解释器、历史评分器或原始报告。独立启动器逐次显式加载实验适配器，进程只处理一份原次。所有策略的发布权仍由服务掌握。现有四项工程失败保留。

~~~text
已准入的同一份可见证据
  ├─ 本地预处理 → 匿名行号 → 独立 Gemini 请求 → 计量回执与结构化候选
  │                                ↓ 只读原答，按原次摘要匹配
  └─ 隔离 RP 回放 → 重新核权 → FIX → 事件重建 → 可选的条文准入 → 增量核验
                                                           ↓
        独立 CODE ← 两次授权 GET ← 单次提交 ← 原服务披露边界
             ↓
        本机 Phoenix ← 计时、决策、回执摘要和匿名关联
~~~

原 A、B 完整复用。新运行的模型调用和服务验证分为两个进程。服务不能申请新的模型回答，也不能读取评测参考。评分依据为独立授权 GET。计时上，外部调用与服务重放分别计量，不能把服务端耗时当成在线 Gemini 的用户等待时间。

## 哪一个开关回答哪一个问题

| 组 | Python 事件重建 | 经审条文检索与准入 | 模型能看到的领域条文 | 模型候选来源 |
| --- | --- | --- | --- | --- |
| A | 关 | 关 | 无 | 无 |
| B0 | 开 | 关 | 无 | 无 |
| B | 开 | 开 | 无 | 无 |
| C0 | 开 | 关 | 无 | 三次独立请求 |
| C | 开 | 开 | 本次选中条文的含义与证据要求 | 三次独立请求 |
| Cblind | 开 | 开 | 无 | 与 C0 对应的同一份原答 |
| Drop / Swap | 开 | 选择后移除或替换 | 无 | 无 |

- B0−A 含确定性重建、其内嵌语义和报告组合。B−B0 衡量按摘要取规则、检查适用性和引用的净变化。B0 仍保留程序里的清算判断，无法把这一对照解释为通用事件模型与全部业务知识的比较。
- C0−B0 与 C−B 衡量相同程序背景下增加提议的净变化。C−C0 同时改变模型可见条文和程序端的知识处理。C−Cblind 固定后者，仅改变传给模型的领域文字。两组模型抽样仍有随机波动。Cblind−C0 固定原答，仅观察程序端的差异。
- Cblind 复用回答，不增加数据量或独立模型样本。C 与 C0 每次都是新上下文、相同配置。系统指令中关于证据、角色和时点的通用约束相同。模型自身的预训练知识不受控制。

## 从一份报告定位业务依赖

下面源码路径相对 `src/rp_analyzer_agent`。检查路径相对 `test/rp_analyzer_quality/m32`。

| 业务问题 | 判断和依赖 | 可推翻该判断的检查 |
| --- | --- | --- |
| 谁看到了哪条数据 | `service/log_context.py::materialize` 限定原次成功读取。`service/supplement.py::numbered` 拒绝不完整、被改写和未准入输入。`supp_model/prepare.py::prepare` 固定历史工件与独评准入摘要，模型只收到标题、覆盖状态、行类型、匿名编号及原文。 | `supp_model/test_supplement.py::test_unreadable_context_not_exported`。换输入或伪造 Cblind 规则摘要会停止，见 `test_cannot_rebind_blind_proposal_to_wrong_snapshot_or_rules`。 |
| 提交成功能否当成接收 | `domains/clearing/rebuild.py::Investigation.give_up` 识别请求、断言、接收、查询等分支。`domains/clearing/lab.py::match_receipt` 按请求与可见业务维度关联。`terminal_outcome` 按硬编码状态判断冲突。B0 保留这些 Python 调用。 | 两笔申请同一对手方仍须分开。`domain/test_integration.py::test_same_party_not_same_request`。错引收市快照的历史 D04 原样保留。 |
| 等待、时间门槛和上游检查失败能否相互推出 | `understanding/scope.py::events` 解析子句和表格。`rebuild.py::Investigation.batch` 按修订、目标、检查号建立状态与清单。`lab.py::explain_check` 区分本轮、前轮、空列表和未见明细。B0 同样执行。 | `domain/test_lab.py::test_only_same_round_blockers_count_and_coverage_survives`。删本轮清单后仍可保留 FO 状态。暂停及取消断言漏报见 D05。 |
| 规则文本决定了什么 | `lab.py::select_rules` 检查项目、环境、修订、来源与独立审阅。`rebuild.py::Investigation.admit` 再核规则 ID，`lab.py::supports_fact` 用程序中的事件、角色和值集合限制可用事实。条文文字可供审阅及 C 阅读。B 不把中文释义编译成条件。 | `supp_model/test_supplement.py::test_no_catalog_reads_or_citations_when_disabled` 对 B0 禁止选择调用。`test_wrong_clause_cannot_satisfy_required_identifier` 验证错误条文不能借位。 |
| 为什么模型读对了也可能进不了报告 | `service/lab_fixture.py::propose` 规定补充边界。`service/supplement.py::consider` 用真实录制的结构化候选复现该边界。`understanding/verify.py::supports` 核原文、角色、主体和时点。 | 见下文逐步走读和[逐条候选](../../../supp/cases.html)。拒绝理由与 CODE 是否认可引文分别保留。 |
| 最终决定和评分如何关联 | `service/lab_analysis.py::attach`、`display` 控制投影。`service/projection.py::read_report` 再核权。`supp_eval/stages.py::stage_outcome` 对照原判。`supp_phoenix/project.py` 只消费计量与授权结果。 | `supp_harness/verify.py` 核对原次、版本、执行、两次 GET 和共享回答身份。检查 Phoenix 走[逐例索引](../../../supp/phoenix/index.html)。 |

## 走读一次 Gemini 补充

以 J19 原次为例。IF 第三轮 WAITING，FO 自身第二轮 CHECKING_FAILED。若 IF 第三轮阻塞清单明确列出 FO，Python 能记录该依赖。删掉明细时只能保留两项局部状态。即使 Gemini 给出了听起来合理的解释，也无权补写该关联。具体顺序如下。

1. 领域启用时只传 `applicable` 选出的 meaning 与 evidence。模型无权读取 MCS、后台回执、实验标签、评分参考或其他申请的不可见记录。没有工具调用。每条候选须带定位到本原次的引文。
2. 录制摘要不符直接拒绝。完整回复只有满足原有 OK 条件才能送入增量核验。已存在同主体、角色和阶段时不再加入，即使值不同也不能替换。该分支只代表槽位已占用，不能直接把它计为模型正确。
3. 剩余候选只允许 `observed`。通过引文校验后，还必须是 CCD 下的 IF 或 FO，且同一任务、同检查号已有同值 `actual`。因此 J03 的接收、过期与持仓候选不能经此通路增加报告内容。J19 的 `blocked_by`、`gap` 和 `actual` 也不能通过。模型输出有据与模型能改进终版是两个独立问题。
4. 新候选再经事件准入。没有新增时保留原确定性事实并显示 `model_fallback`。即使 API 请求成功也可能出现这个标记。历史实现的内部角色 `fixture` 在此仅沿用其回退显示逻辑，真实调用身份以独立发送账本和 Phoenix 的 `model.propose` 为准。
5. 终版单独核事实、引文、缺口和下一步。原始及核验阶段按同一事实参考计分，无须提前具备报告条文引文。终版启用包时仍要核对条文范围与摘要。不同阶段的分母和报告职责不同。

## 撤除与错误替换

`Experiment.choose` 只操作通过原审阅的本次选择结果。Drop 从选择结果移除 GU-02、CCD-02。Swap 将受影响条目分别换成真实存在的 GU-04、CCD-04，按 ID 去重。不会伪造签名、修改原条文、替换受审文件或把新内容冒充原包。两个控制分别核对受影响的事实撤回、独立事实保留和补查变化。被替换的规则可以支持自身原有命题，不能作为缺失 ID 的替代依据。

这是对条文选择与程序依赖的实验。相同 ID 下篡改已批准文字会破坏包摘要，未作为有效规则放行。只看总分可能漏掉撤回真实决定后产生的新补查，须同时查看[逐输入差异](../../../supp/dependency-diff.json)。
