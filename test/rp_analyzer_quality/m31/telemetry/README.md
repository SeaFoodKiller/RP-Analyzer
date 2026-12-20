# H08 · 从匿名结果台账回读 Phoenix

默认仅本地核对输入。评价进程通过 Python 标准库调用 Phoenix 23.0.0 的本机 REST API，无自动捕获、模型客户端、调查调用或 Judge。应用进程不加载该目录或任何评价凭据。

## 准备专用服务

按 [M1.3 的独立环境](../../evals/experiments/m13/README.md)准备 CPython 3.12 环境，复用同目录 requirements.txt 中的固定版本。以下操作在本目录执行。设置 PY 指向该环境 python 的绝对路径，PX 指向仓库外专用目录。首次启动使用新目录。复用本次已经运行的服务时跳过启动命令。

```sh
umask 077
env -i PATH=/usr/bin:/bin "$PY" -I -B serve.py "$PX"
```

服务仅监听 127.0.0.1 的 HTTP 16131 和 gRPC 16132。实验使用 HTTP。独立 SQLite 保存在 PX 内。关闭外部资源、遥测、自动更新、MCP 和助手。初始化阶段生成独立的 Phoenix 系统 API 密钥，仅供此实例的评价进程使用。密钥具有系统权限，隔离边界是本轮独立实例。服务配置和密钥不进入台账、应用、版本库或实验。

## 写入与查验

LEDGER 指向经独立准入的 NDJSON。每行只允许以下六项。

| 字段 | 含义 |
| --- | --- |
| proof | 每次试验独立的匿名关联键，64 位小写十六进制，不能使用原始 ID |
| version | 本轮统一的 SHA-256，64 位小写十六进制 |
| arm | A、B 或 C |
| outcome | OK、PARTIAL、REFUSED、TIMEOUT、UNKNOWN、ERROR 或 INVALID |
| calls | 已记录的物理调用次数，A 必须为 0 |
| score | 既有独立代码评分，0 到 1，不得用布尔值代替 |

```sh
"$PY" -I -B publish.py --formal "$LEDGER"
"$PY" -I -B publish.py --formal --mode publish --receipts "$PX/formal" --key-file "$PX/evaluator.key" "$LEDGER"
"$PY" -I -B publish.py --formal --mode verify --receipts "$PX/formal" --key-file "$PX/evaluator.key" "$LEDGER"
```

--formal 绑定 A 96、B 224、C 224，逐项核对来源与计划键仍由独立评价者完成。第一条命令不读密钥、不发请求。publish.py 的 experiment 以匿名键、版本和组别组成数据集，按投影摘要单独创建实验和项目。每个匿名键对应一个已保存的试验，含原计划重复。reconcile_runs 核对输入、输出、Trace 和实验 CODE 分数。reconcile_spans 核对每条回放跨度，包括异常事件必须为空。跨度起止均为同一回放时刻，不能用于推算模型时延。reconcile_annotations 核对各跨度的独立 CODE 注释。successful_run_count 只表示回放成功，业务失败仍在 outcome 和独立评分中。

遇到不明确的上报回执时保留原文件和收据目录，先执行 verify，只读远端。若已完整则结束。若返回 MissingObservation，待索引稳定后再执行 verify 确认缺项，然后用原命令 publish，只补完整 GET 后仍缺少的对象。内容、分数或身份错配时停止核对。dispatch.ndjson 记录发送意图和确认摘要，outcomes.ndjson 保留每轮结果。禁止因上报重跑业务或模型。

## 用固定结果验证隔离与恢复

REPORT 指向获准的单条开发结果。controls.py 在本地只取文件摘要、outcome 和 calls，B 控制行沿用这两个字段，其他字段及分数为专门构造的测试值。两组命令均使用新目录，且都独立于正式实验。

```sh
"$PY" -I -B controls.py "$PX/check" --key-file "$PX/evaluator.key" --report "$REPORT"
"$PY" -I -B controls.py "$PX/scale" --key-file "$PX/evaluator.key" --scale
```

第一组逐次比较关闭、无监听器、正常上报时的固定结果和评分投影，限制所有连接仅到两处本机控制端口。另在服务端保存第一条实验运行后丢弃回执。此时 verify 必须检测到未完成，补报只能写入其余两条运行、三条实验评分和一批注释。随后重复执行应写入零条。故障测试只改变接收副本，检查异常事件、额外文本和伪造评分会否通过。第二组只验证 544 条合成记录的容量，独立记录正式台账的写入与回读结果。

停用时省略 --mode 或设为 off 即可。结束验收后核对 service.pid 仍为该专用服务，再用 kill -TERM 停止它，保留 PX 中的收据。
