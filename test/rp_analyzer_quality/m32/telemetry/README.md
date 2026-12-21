# M3.2 · 本机 Phoenix 23 走读与复验

用户先登录本机专用 Phoenix，再打开本地索引。通过 Compare 同一个匿名输入看 A、B 的受控终版类别和 CODE 分数。点击拒绝理由、授权 GET 或评分过程查看对应节点。各运行的主体别名独立，不能跨业务运行做主体匹配。投递进程只消费封存服务收据、匿名跨度与独立评分。不加载 RP、模型、私有参考或自动埋点。

## 复开原库

使用 Python 3.12 和旧实验的独立 Phoenix 23.0.0 环境。在仓库根执行。只在端口空闲、原库完好时复开，保留原始服务凭据、评价密钥及 SQLite。专用管理用户为 admin@localhost。本轮已完成初始重置，当前口令仅保存在服务私有目录的 ui.password，应在本机查看。请勿分享凭据。

```sh
umask 077
L=/Users/nick/.codex/worktrees/m32
PY=/Users/nick/.codex/worktrees/m31/lab/phoenix-env/bin/python
PX="$L/lab/phoenix"
E="$L/proof/phoenix"
test -s "$PX/server/phoenix.db" && test -s "$PX/server.json" && test -s "$PX/evaluator.key" &&
  env -i PATH=/usr/bin:/bin "$PY" -I -B test/rp_analyzer_quality/m32/telemetry/serve.py "$PX"
open http://127.0.0.1:16231
open "$E/index.html"
```

确保 HTTP 16231 与 gRPC 16232 均在 127.0.0.1。结束后如需停止，只对照 service.pid 和打开原库的进程，确认是该实例再发 TERM。无需启动 Analyzer、RP 或模型。首次新建独立探针库时，serve.py 用空的 0700 目录，管理用户初始密码见该目录 server.json 的 PHOENIX_DEFAULT_ADMIN_INITIAL_PASSWORD，首次登录需重置。

## 只读复验

先在质量端由独立人员核对候选、包、评分器、输入清单与文件摘要。用实际封存的 TRIALS、SCORES、CANDIDATE、PACK、LANE 和 RECEIPTS 路径及值，数组可由 A、B 的收据分别拼接。多组必须同版。新记录按执行键对齐，每份授权投影只计一次，独立输入只能出现一次。lane 可为 live、development、confirmation、control。确认要求同一数据集 24 输入，每输入各一份 A 和 B。

```sh
export PYTHONPATH=src:test
"$PY" -B -m rp_analyzer_quality.m32.telemetry.publish --trials "$TRIALS" --scores "$SCORES" \
  --candidate "$CANDIDATE" --pack "$PACK" --lane "$LANE" --mode verify \
  --key "$PX/evaluator.key" --receipts "$RECEIPTS"
```

新实验首次写入才设置 --mode publish，默认 off 只检查本地输入，省略密钥和收据即可。关闭应用埋点则取消 RPA_TRACE_DIR。启用时此变量必须指向每个试验独立的私有绝对目录，供该次所有工作进程和读取端共用。没有终点的中断执行只在起点留标记，不能将零长度解释为真实耗时。authorized_readback 是异步 GET，绑定报告及执行。evaluation.score 是独立程序的四步计时。delivery.ndjson 单独记载真实 CODE 投递与验证时间、实验运行键和注释键。index.json 留在质量端，不上传。运行失败时保留原始收据和处置原因，不给缺失终版构造键或分数。

收到不明确认后先 verify。若完整则停止。完整分页核查只缺少部分对象时，待索引稳定，再次 verify，只有 MissingObservation 才执行 publish 补缺。收到身份、内容、分页或版本错误时停止。禁止为补报重做业务。普通离线单测见 test_trace.py。联网控制只允许本机专用服务，使用新的目录。

```sh
"$PY" -B -m rp_analyzer_quality.m32.telemetry.controls "$E/new-probe" --key "$PX/evaluator.key"
"$PY" -B -m rp_analyzer_quality.m32.telemetry.walk "$E/walk.html" "$RECEIPTS" "$E/new-probe"
```

探针是手工构造的两例四次控制，标有 recorded 和 fixture，只检验分页、丢确认、错配与再投递。探针的分数只用于负例演示。UI 直达来自本机 REST 回读的项目、实验、样例、Trace 和 Span 节点 ID。受控原因码字典随索引生成。

## 四路失联对照

只使用固定响应封存后的独立结果。off 关闭异步网络投递，保留应用本地计时。normal 写专用本机实验。unreachable 与 timeout 各用新的本机端口和无权限的占位凭据，分别拒绝连接和停止应答，0.25 秒超时。核对独立评分、报告和证据摘要、请求成本、读取记录及发布次数。首次正常投递后再次运行应为零写入。

```sh
"$PY" -B -m rp_analyzer_quality.m32.telemetry.faults --proof "$L/proof" --out "$E/faults" \
  --key "$PX/evaluator.key" --candidate "$FIXTURE_CANDIDATE" --pack "$PACK"
```
