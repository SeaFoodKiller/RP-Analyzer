# M3.2-R T2 · 信任边界修复一线交付与独立评价 · 2026-12-26

**本机 T2 信任边界修复与多角色独立复核已完成（`13 / 13` 门控 `PASS`，零新增真实模型 API 请求）；维持默认关闭（`log_profile="off"`），仅本地提交，未推送、未合并、未部署、未启动 M3.3，等待第二线 Architecture Review 与 Owner 决定。**

[T2 联合交接](docs/phases/M3_2_R_T2_HANDOFF.md) · [T2 独立评价](docs/evaluation/M3_2_R_T2_INDEPENDENT.md) · [运行与回退](docs/phases/M3_2_R_RUNBOOK.md) · [技术债更新](docs/phases/TECHNICAL_DEBT.md#m32-r-t2-local-evidence--26-december-2026)

- **固定版本与离线隔离**：起点基线 `B = H0 = c1ab6bd7046fa8a6ffc52eddb00d075f320fa855`（上轮实模对照 `T0 = 5f4c16d8dcb4fd6cc85cab0b0b351074a840f20d` 与历史成绩、失败性能目标完整保留）；第一轮中转候选 `T_r1 = 1e0fe96bd9bfe6bb5454cb99f621d7eac46ee96c`（独评检出 `D1`–`D4` 后继续修复）；**最终冻结受测候选 `T = de584a4bc08f2587177ec8b8be99bb3337a66b85`**（Tree `75e0a317209cb874c7612f670acd392222881c59`，非可编辑 Wheel `184234bc147f9ef07bc10b18f927e07415dc7b8127b7e7a8457578f172c3eb1d`，分支 `work/m32r-t2`）。文档交接提交 `H1` 相对 `T` 仅含 4 份文档更新（精确 `H1` SHA 见库外 `RUN/proof/HANDOFF_RECEIPT_T2.json`）。全程 `M32R_OFFLINE_ONLY=1`，交叉核验 **新增真实模型 API 请求 = `0`**。
- **独立复审与全量验证结果（均锁定于 `T = de584a4b`）**：
  - 独立领域审阅（`T2-04 = PASS`）：未改动 `test_t2_domain_review.py` + 既有领域包测试 **`117 / 117 PASS`**，`B1`–`B6` 全部关闭，`mcs_lab.give_up 0.2.0`（`4c71bd13…`）与 `MCS_LAB 0.1.2` 逐字节未动（仍为 `LAB_REVIEWED / owner_production_approval = PENDING`）。
  - 独立造数与版本化裁判（`T2-07 = PASS`、`T2-08 = PASS`）：Producer `t2-synth-v1.0.0`（58 例，`347cdd14…`）`ADMITTED` 且双进程冷重放 0 漂移；`grade_t2.py`（`m32r-t2-v2`，`e50ab637…`，AST 零导入应用代码）评价单测 **83 passed / 17 subtests**、私有参考 **33/33 谕示 + 202/202 单因素 GET 变异 100% 检出**；旧 `m32`/`m32r` `grade.py` 逐字节未改。
  - 定向探针与真实 PG 验收（`PROBE = PASS`、`SERVICE = PASS`、`DEFAULT = PASS`）：原件 `M32R_T2_PROBES.py` 由 `2/8` 升至 **`8/8 PASS`** 且补强核验全过；全量 `m32r` 套件 **`398 / 398 passed, 55 subtests passed`**（含真实 PG 18.6 `test_t2_service_acceptance.py` **37/37** + `harness + P21–P26` **22/22**，34 份原样授权 GET 独评 Track B **32 PASS + 2 非关键润色备注 + 0 FAIL**、`T2-06` 25/25 线缆边界通过、撤权 `200→403`）；`M31_SCOPE_REVIEW` **19/19**、`m30/m31` **117/117**、`m32` **93/93**、`check_sources.py` OK；干净非可编辑 `T` wheel 下 M3.0 43 项 PG 回归 **`{'PASS': 43}`** + **8 操作 OpenAPI** 全部通过。
- **保留边界与开放项**：不声称任何实模时延/Token/费用改善，保留上轮 `R-D - R-D0 = -14.58%`、6/8 性能超标、`R-E` 12 例有害、历史 21 例 `INVALID/schema` 原文未归档说明、`#18`/`#29` 2 项非关键润色备注、`GU2R-01/07` 非阻断领域边界、`H01/H02`、`M2-CO-10` 与 `owner_production_approval = PENDING`。

---

# M3.2-R · 本地一线交付与独立评价 · 2026-12-22

**本机 P0–P5 全部完成；实验有效（`VALID`），工程未通过（Gate `E06 = FAIL`、`D04 = FAIL`、`6/8` 本地性能/Token 目标超标）。维持默认关闭，待第二线 Architecture Review 与 Owner 决定。**

[联合交接](docs/phases/M3_2_R_HANDOFF.md) · [运行与回退](docs/phases/M3_2_R_RUNBOOK.md) · [独立评价](docs/evaluation/M3_2_R_INDEPENDENT.md) · [中文规则独审](docs/domains/m32r/INDEPENDENT_REVIEW.zh-CN.md) · [技术债更新](docs/phases/TECHNICAL_DEBT.md#m32-r-local-evidence--22-december-2026)

- **固定版本**：基线 `B = 34fc33c119a0cc40292e9111319da89a46809626`（远端 `origin/m3/3.2-r-business-investigation` 未移动）；冻结受测候选 `T = 5f4c16d8dcb4fd6cc85cab0b0b351074a840f20d`（Tree `2e4bc869febceb6cb91b7790ef8b828f16eb4f10`，非可编辑 Wheel `3dfaab52eaa01d759897dab086414c66b577b2c7f3308c18ccea045cf22dda62`）；历史只读对照 `R-A = 08c0b4ca9b114534e76102fa3934ca3195c68112`；固定 `MCS = 3e7fe9fe614fe2e626ae763e67066646aaaccd67`。交接提交 `H` 相对 `T` 仅含 7 份文档文件（最终 `H` 见仓库外 `RUN/proof/HANDOFF_RECEIPT.json`）。
- **独立确认实验（`study_id = m32r-20261221`）**：16 个未见主事件 × 2 版 = 32 输入、544 服务结果键（`489 OK / 43 FALLBACK / 12 NO_REPORT`，零隐式重试），在明确授权的公开合成材料上实发 `gemini-3.8-flash`（`google-genai 3.6.1`）共 **276 次**、总计 **2,782,785 tokens**（`cost_usd = UNKNOWN`）。`E03 = PASS`（27/27）、`E04 = PASS`（保留全部真实回退与 `NO_REPORT`）、`E05 = PASS`；原样冻结静态裁判（Track 1）为 `0/544`（20,972 条原子观察触发 `UNSUPPORTED`）；契约忠实裁决（Track 2）16 主事件严格可复核率为 `R-A 0.00%`、`R-S 0.00%`、`R-B 0.00%`、`R-C 0.00%`、`R-D0 45.83%`、`R-D 31.25%`、`R-E 35.42%`；`R-D - R-S = +31.25%` `[+14.58%, +47.92%]`，`R-D0 - R-S = +45.83%` `[+22.92%, +68.75%]`，**规则注入净效应 `R-D - R-D0 = -14.58%` `[-27.08%, -2.08%]`（显著负向）**，`reword` 变体全组 `0.00%`；`R-E` 事实锁 `84/84` 不变但产出 12 例 `harmful`（含 6 例对真实失败输出“无需进一步检查”），优先保留 `R-D` 确定性模板。
- **工程回归与阻断**：`M31_SCOPE_REVIEW` **19/19**、`m30/m31` **117/117**、`m32` **93/93**、`m32r` 离线 **210/210**、`V01` 行为/多页/恢复/P2 **53/53**、干净 `T` wheel M3.0 默认服务 PG 18.6 **43/43 首轮全过**；历史回归 `F03/F04/D05 = PASS`、**`D04 = FAIL`**；主路径 `R-D` 存在 16 项关键错误（**`E06 = FAIL`**）；专用本机 Phoenix `16331` 已发布 512 运行 / 9,191 spans / 3,072 CODE 并完成分页只读核验（`writes=0, continuations=97`）与四态故障矩阵（`O01/O02 = PASS`）。36 项验收表 **34 `PASS` / 2 `FAIL`（`E06`, `D04`）**。
- **边界与约束**：`mcs_lab.give_up 0.2.0` 保持 `LAB_REVIEWED / owner_production_approval = PENDING`；默认 `log_profile = "off"`；历史 `H01/H02` 与 `M2-CO-10` 保持开放；**仅获用户授权推送统一工作分支 `m3/3.2-r-business-investigation` 至 `origin`（`SeaFoodKiller/RP-Analyzer`）供第二线 Architecture Review，无 PR、未合并至 `dev`/`main`、未部署、未启动 M3.3**。

---

# M3.2-R · 工作分支准备 · 2026-12-21

**基线已整合，设计待独立评审，尚未启动实现。** 统一工作分支为 `m3/3.2-r-business-investigation`。本节首次写入的合并提交是开发起点。第一父提交保留[最新规划](https://github.com/SeaFoodKiller/RP-Analyzer/commit/83d6ea8592b72199c8c3fbcbc8af4e6ae6af249d)，第二父提交纳入 [M3.0 本地服务收口](https://github.com/SeaFoodKiller/RP-Analyzer/commit/02d1bc189ac038774e16659cb54a99a437a7c84d)。后续工作参照 [M3 规划](docs/phases/M3.md) 和 [M3.2-R 草案](docs/phases/M3_2_R.md)。

[PR #6](https://github.com/SeaFoodKiller/RP-Analyzer/pull/6) 仅合入 M3.0 本地工程范围。见[二线收口记录](docs/phases/M3_0_REVIEW.md)。普通权限 H01/H02、并发压力和 M2-CO-10 仍开放。保留 M3.1-FIX 与 M3.2 的 F03、F04、D04、D05 及原始失败结果。旧实验授权不延续。本次准备不启动新模型请求、M3.3 或部署。

## 实验冻结点

回归固定使用下列提交。保留原分支，仅将新工作提交到统一工作分支。已揭盲的事件只作回归，后续确认使用新事件。下表冻结版本与结果，不代表验收通过。

| 阶段 | 原分支 | 固定提交 | 用途 |
| --- | --- | --- | --- |
| M3.1 | `m3/3.1-log-understanding` | [`8150da008a97691751ca8934b636be9c10e1813a`](https://github.com/SeaFoodKiller/RP-Analyzer/commit/8150da008a97691751ca8934b636be9c10e1813a) | 原日志理解与模型实验 |
| M3.1-FIX | `m3/3.1-fix` | [`b597c011764aaa159eda3961a07ab34ff30a52e3`](https://github.com/SeaFoodKiller/RP-Analyzer/commit/b597c011764aaa159eda3961a07ab34ff30a52e3) | 独立 FIX 对照 |
| M3.2 含补充实验 | `m3/3.2-domain-semantics` | [`08c0b4ca9b114534e76102fa3934ca3195c68112`](https://github.com/SeaFoodKiller/RP-Analyzer/commit/08c0b4ca9b114534e76102fa3934ca3195c68112) | R-A 使用该版本的确定性 B 路径 |

以下为历史交接记录。原结论、执行限制与链接仅适用于各自的交接时点。

---

## 历史交接 · M3.2 补充实验 · 2026-12-21

**本机实验已执行，待第二线整体 Architecture Review 和 Owner 决定。**

[补充报告](docs/phases/M3_2_SUPPLEMENT.md) · [架构依赖](docs/architecture/M32_SUPPLEMENT.md) · [独立评价](docs/evaluation/M3_2_SUPPLEMENT.md) · [原机逐例核对](../supp/cases.html)

原 12 个合成事件用于探索性对比。Python 事件重建后完整可复核 8/24，加入经审领域包后仍为 8/24。Gemini 原始候选 F1 从 25.33% 到 33.36%，现有增量校验没有接纳模型新增事实。累计 148 次真实请求，258,592 个 token，实付未知。首轮四次服务失败单独计零，原答复验分开报告。F03、F04、D04、D05 继续开放。模型默认关闭。仅在本轮获准推送工作分支，没有 PR、合并、部署或 M3.3。

---

## 历史交接 · M3.1-FIX 与 M3.2 · 2026-12-21

**本机一线已执行，工程未通过。等待第二线 Architecture Review 与 Owner 决定。**

[联合交接](docs/phases/M3_1_FIX_M3_2_HANDOFF.md) · [运行与回退](docs/phases/M3_1_FIX_M3_2_RUNBOOK.md) · [中文规则](docs/domains/README.md) · [独立评价](docs/evaluation/M3_2_INDEPENDENT.md)

F `b597c011764aaa159eda3961a07ab34ff30a52e3` 可独立审查。受测 T `046046eeab3efa826482a2976312c598cd64c5c1` 的直接文档子提交为交接 H。原二线检查 19/19，默认服务回归 43/43。保留 F03、F04、D04、D05。确认集可复核 A 0/24、B 8/24，B 仍有关键角色错引。模型请求为零。八条实验规则均待 Owner。保持默认关闭，未推送、合并、部署或启动下一阶段。

---

## 历史记录 · M3.1 · 20 December 2026

## M3.1 当时的交接

**已完成一线执行，工程未通过。** 决策版本 T2 为 `cbe63eda7ed81561c43f14f83c42635ceba866ee`，本地交接 H 为该提交的文档子提交。没有推送、合并、部署或启动 M3.2。等待第二线 Architecture Review。原工作目录及两个独立受测检出不需要切换版本。

| 工作包 | 退出结果 |
| --- | --- |
| A | PASS。冷安装和基线方法清单一致，研究版本已冻结 |
| B | PASS。四族 48 个事件，96 份输入与 942 个检查点 |
| C | PASS。普通成员读取四条真实失败，另有一次首败重试和一次调查接管 |
| D | PASS。原次、范围、内容变更、读数和时限控制完成 |
| E | PASS。B 与 C 仅词表不同 |
| F | PASS。真实调用记录完整，保留一次未知送达，不补发 |
| G | FAIL。主体误绑、交付范围、反证与报告复核四项待处理 |
| H | PASS。两轮各 544/544 键独立评分及 Phoenix 回读，T2 的主差为 −5.21 个百分点 |

没有未完成的实验键。含开发的全部模型尝试为 924 次，已知 1,470,985 个 Token，3 次用量未知，费用未知。请勿启动新调度器。T2 历史兼容性 43/43，T1 的 reopened 首次超时后原限额复验通过。报告评分器退出 1 表示有需要复核的关键告警，工程检查器退出 1 表示存在失败。下一条安全命令是在本分支根目录执行 `git diff --name-only HEAD^ HEAD`。可使用[运行指南](docs/phases/M3_1_RUNBOOK.md)中的 status 命令复核原账本。

[联合交接](docs/phases/M3_1_HANDOFF.md) · [独立报告](docs/evaluation/M3_1_INDEPENDENT.md) · 证据目录 `/Users/nick/.codex/worktrees/m31/proof/cbe63eda7ed8`。以下是原始阶段记录，未完成数量只表示当时的进度。

## Initial checkpoint

Local branch `m3/3.1-log-understanding` in m31/rp-analyzer-agent. Analyzer B is `4363d693048ac64f10bc609a92e6c518f1a2991d`. MCS producer checkout is `3e7fe9fe614fe2e626ae763e67066646aaaccd67`, documentation child of `01a7db10710778dea0131a1d385e81744f53897c`. The earlier administrator exception is excluded. Dedicated loopback ports requested are 18931 for MCS, 18081 for RP and 16131 for Phoenix. Each disposable PostgreSQL and API chooses its own port.

| Package | Owner, initial status and evidence |
| --- | --- |
| A | Head, active. Python 3.12.16 on macOS arm64, uv 0.13.10. Cold B build in m31-base. Packet checks 8/8. |
| B | Producer in m31-producer, J02 first. Separate MCS instance. |
| C | Integration in m31-rp, isolated test writer and ordinary reader. |
| D | Head, opt-in original-attempt text context and content revalidation. |
| E | Head, one vocabulary switch and shared selection. |
| F | Head is the sole sender. Off unless explicitly enabled for admitted public synthetic inputs. |
| G | Head, controlled facts and field-specific support in the existing report. |
| H | Independent evaluator in m31-eval. Private references held separately. No development use of pilot or confirm. |

Use the private sibling directories proof, public, lab and private for receipts, dev inputs, lab state and sealed evaluation. No project writes by Analyzer. No judge, deployment, push, merge or M3.2. No cumulative call, cost or token cap. Stop on provider identity or availability faults. Freeze and reconcile 72 dev, 24 pilot and 448 confirm keys. C minus A is primary, paired by event. The two secondary contrasts are B minus A and C minus B. Keep initial failures and all meter records. Preflight has zero sends. All 544 formal keys outstanding. Next safe command is `uv --offline sync --frozen --extra service`. Never treat a missing reply as permission to send again.

## 20:39 CST integration checkpoint

B cold macOS groups passed at the pinned baseline, 553 collected plus CI / recovery checks. A and E ready for contract controls. Producer B finished J02 first and then J03, J19, J12. Stopped isolated MCS at 20:28. Independent H admitted 48 histories and 96 paired inputs, 23 coarse confirm groups. Sealed inputs.csv has SHA-256 `254f69449c2322b6a78c590dd20465181e176fe86ffa8d73b63cf83d9b4ed696`. RP C read 86 logs, including native J02 retry, with separate dedicated MEMBER identities. D / G reached live4 after the clock guard, a read timeout and nested flag mismatch. First fault sweep caught a missing owner indication and an apparent resolution after contrary evidence was withdrawn. See proof/live*, faults, parity. Fix verification pending. Phoenix on loopback 16131 and 16132 tested with anonymous controls only.

F development only. Two initial 400 replies, no recorded usage, then two individual probes and three four-family development rounds. Total 28 physical requests with 66,112 known tokens, two unknown, USD unknown. Preserve first invalid results, including a truncated reply and schema errors. Last MS3 has 12 keys with 8 real calls, 10,952 tokens. Still 544 formal keys outstanding. No blind material inspected. Re-enter using `.venv/bin/python -B -m test.rp_analyzer_quality.m31.study status --out ../proof/ms3-final`. Freeze T after independent integration checks and clean wheel install. Never replace a failure.

## Candidate for a clean rebuild

At 20:43 CST live5 at 76fc75b and network-denied replay agree on five readbacks, including an interrupted J02. The additional cash, stock, check number, missing input and amount controls now pass with 52 new offline tests. Server binding records original-log-v1 only for experimental projects. Independent H dry-run confirms the 96 selection maps, 544 planned keys and unchanged scorer. The ordinary service and CI still run with the model off. See proof/faults/replay.log for the controlled server rerun. No formal requests yet. Build a clean detached wheel before running the study. The pinned ledger in private/study-<short T> is authoritative after freeze. To inspect it safely use the status mode above with that path. Do not change a study or issue new attempts for existing debits.

## Formal ledger · 20:47 CST

Clean detached T `b3eb4061299ba6c0c8b0398cac59a23874f832dc` installed from wheel in m31-tested/rp-analyzer-agent. No implementation or test changes after this revision. Confirmed B and T collect identical 553 methods. T passed 13 CI controls and 14 FIX-04 plus the interrupted duplicate. T also passed 77 new unit and independent negative controls and 19 service tests. The 30 synthetic service controls passed before freeze, including the repaired loss of contrary evidence. T replica in progress. Live T first J02 original committed with 99 GETs, its next revision stopped with CLOCK_UNCERTAIN after one identity charge, before the scheduled interruption. Keep the first run, do not loosen the clock condition, repeat the entire drill at T after the remaining database tests.

Input, selection, wheel and scoring pins in `../proof/b3eb4061299b/pins.json`. Formal SHA-256 `59c8a654467e3ac03c1fc4bde46e052ccb659f3a8c147556347f907a6bcf1b16`. One scheduler started 20:45:07 CST. At 20:46:37 dev and pilot complete, 96 rows and 64 returned model calls, 96,525 tokens. 448 confirm rows to reconcile from that boundary. No results disclosed to developers. Check the latest count before any recovery. Never initiate a second study to work around an interruption. From m31-tested/rp-analyzer-agent use `.venv/bin/python -B -m test.rp_analyzer_quality.m31.study status --out ../../m31/private/study-b3eb4061299b`.

## 20:50 CST · preregistered revision decision before outcome access

First study T1 b3eb4061299ba6c0c8b0398cac59a23874f832dc, study 59c8a654467e3ac03c1fc4bde46e052ccb659f3a8c147556347f907a6bcf1b16, admitted 254f69449c2322b6a78c590dd20465181e176fe86ffa8d73b63cf83d9b4ed696, scorer ef86b1a9b08d05208d88ebf7cde6825b8bc00d615068433f4c8474401dea89a4. At 20:49:49 T1 had 281 complete, 217 completed model calls and 6 in flight. No outcomes viewed. Do not interrupt, discard, patch or replace a T1 slot. Do not read, score or reveal either study until both close.

Trigger for a new tested revision under section 6 is solely the offline public RP audit by parity31, saved as proof/b3eb4061299b/rp-qa.md. G02 incorrectly used J12 plan 128 as a request as well as 130. G03 missed a disagreement when only account total in report 76 changed from 800 to 801 with unchanged component and check 78. G06 omitted useful next checks for J19 and J12. Fix the plan boundary, corroborate same-scope amounts, distinguish the two edits and improve QA checks and scope. Retest adjacent controls and the full affected stack. No updates to enrollment, selection, model, schema, prompts, experimental settings, order, independent references or grading.

T2 is the sole decision study irrespective of relative results. A fresh full 544-key ledger at the new revision, including 448 physical model slots, is required. Separate pins, identities and receipts. Neither pool nor pick per-case results. Preserve T1 and report both in full including costs and errors. Same events mean repeated measurements, not twice the sample size. Holdout access remains limited to the independent roles and controlled execution, with logical separation on one host. Any change based on revealed outcomes would require fresh events. No live provider reruns outside these two formal plans.

## Pre-freeze recheck · 20:53 CST

The two-header counterexample initially associated the later amount with the first report revision. Bound each published amount and its code-point span to the corresponding header, tested both orders. Test plans cannot supply actions. The original assertion and same-revision account total now support the observation jointly, with conflict suppressing the amount and difference. Same-amount components cannot confirm or refute the total. Added more specific next checks for batches and exercise and kept the missing-receipt cases separate. Both archive and synthetic suites passed all eight public cases. See proof/parity/semantics-* and proof/second-analysis*. T1 30/30 service fault tests passed and the recorded first study has 496 entries, 403 complete sends and 6 in flight as of 20:53:37. T1 and T2 remain undisclosed. The study status command uses the first twelve characters of the corresponding tested commit in each output path.

## T2 · 20:57 CST

The decision study is frozen at T2 `cbe63eda7ed81561c43f14f83c42635ceba866ee`. Detached wheel installed in m31-verified/rp-analyzer-agent. Formal study `b5e3caf0bf7d88283785434fc8652f745bcf7b4463d1e948ebf8015142804bd5`. Only tested revision and wheel bytes differ between the two pre-execution manifests. See proof/cbe63eda7ed8/amendment.json. T1 sealed with 544 keys, 448 physical calls and 701,919 tokens. T1 recovered first revision but the second drill stopped before target with one unknown retry-link GET at charge 39. T1 controlled faults 30/30, legacy M3.0 replay 42/43 with a 45-second interruption timeout in reopened. Keep that evidence.

T2 got 88/88 offline tests including grading controls, another 19/19 service tests, 8/8 real archived RP counterexamples, 8 producer controls and identical 942 checkpoint results. T2 compiled 553/553 older methods and passed the native PostgreSQL controls. Both dev and pilot are sealed at 96 entries and 64 physical calls, 96,584 tokens before confirm. No inspection of candidate outputs. For scheduler health, use `.venv/bin/python -B -m test.rp_analyzer_quality.m31.study status --out ../../m31/private/study-cbe63eda7ed8` from m31-verified/rp-analyzer-agent. The first T1 drill reached the original and then stopped in revision 2 on the clock guard, the second did not reach the forced interruption after a different receipt. Use a fresh isolated database for the T2 drill, then controlled service faults and compatibility. Only documentation changes follow T2.

## 21:05 CST · formal execution closed

T2 had one delivery_unknown at 21:00:57. At the completed stop all 300 existing debits and original rows reconciled. Waited 64.998 seconds and manually authorized the frozen transient recovery mode. Existing debit identities exactly preserved. Resumed the 148 unattempted slots only. T1 and T2 both finished their 544 keys with 448 dispatches each. T2 ended 21:05:14 with 447 matching model receipts, 1 unobserved reply and 702,954 known tokens. Retained the unknown as a failure. Study and debug totals are 924 attempts, 1,470,985 known tokens, 3 unknown usages and unknown USD cost. No more real sends. Independent grading can now access both sealed runs.

At T2, all four live originals plus the J02 restored report committed with 507 charged HTTP reads. Replay matched all five consumer reports. 30/30 controlled service cases passed. 3,036 simulated HTTP entries reconcile to 2,343 worker reads and 693 report-view reads. 158 actions and 20 publications, 10 intentional preventions. One synthetic SDK POST, zero external calls from that suite. Evidence in proof/cbe63eda7ed8. Only the independent scoring, telemetry reconciliation, final legacy check and document handoff remain.
