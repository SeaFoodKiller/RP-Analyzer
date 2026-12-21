# M3.2 补充实验的服务回放

使用原 M3.2 LAB、macOS 沙箱、Python 3.12 和锁定的 service 依赖。运行目录为仓库根。LAB 指向本机专用实验目录，它与 proof、private、public、supp 同级。SUPP 下须已有 provider 的受限录制文件。原有 A/B 取自 proof/confirmation/trials.json，程序对齐每条可见日志、原次和报告版本。仅在未运行过的输出目录执行批次。已完成的实验可直接用文末命令核对。

```sh
umask 077
PY="$PWD/.venv/bin/python"
Q=test.rp_analyzer_quality.m32.supp_harness
SUPP="$LAB/../supp"
CANDIDATE=45c8882cdec0e284e566111b44c7084e0bc6f977
"$PY" -B -m unittest -v "$Q.test_packet"
```

## 隔离和运行

每组每轮使用新库。服务从 CANDIDATE 归档的 src 启动，显式加载实验适配器。每份报告单独启动子进程，只允许连接本次 PG 和本次 RP 端口。子进程没有模型凭据，不读参考、样例名或录制目录。保持 MCS 关闭，保留 macOS 提供的 TMPDIR，避免源码归档落入沙箱禁读的 /private/tmp。真实 RP 使用已有的只读项目绑定。其余输入由本地回放端提供。

```sh
run_supplement_group() (
    set -eu
    arm=$1
    shift
    store="pg-supp-${arm}-$$-${1:-first}"
    "$LAB/bin/pg32" "$store"
    trap '"$LAB/bin/pg32" --cleanup "$store"' EXIT
    if [ "$#" -gt 0 ]
    then
        set -- --dev "$1"
    fi
    "$PY" -B -m "$Q" --lab "$LAB" --root "$SUPP" --candidate "$CANDIDATE" \
        --store "$store" --arm "$arm" --rep 1 "$@"
)
run_supplement_group C live
run_supplement_group C replay
run_supplement_group B0
run_supplement_group Drop
run_supplement_group Swap
"$PY" -B -m "$Q.schedule" --lab "$LAB" --root "$SUPP" --candidate "$CANDIDATE" --workers 9
```

开发的两份 live 与两份 replay 分开计数。调度器等待每轮 24 份响应齐备，再启动 C0、C、Cblind 各三轮。每次服务执行均通过原授权流程核对重复提交、落库和两次读回。失败时保留日志和已封存的分项，调度器不会重新请求模型或覆盖已有批次。PG 工具清理后仍保留目录作为创建与回收凭据，库名不可复用。

## 核验已封存的批次

```sh
"$PY" -B -m "$Q.verify" --root "$SUPP" --candidate "$CANDIDATE" --dev
"$PY" -B -m "$Q.verify" --root "$SUPP" --candidate "$CANDIDATE" --controls-only
"$PY" -B -m "$Q.verify" --root "$SUPP" --candidate "$CANDIDATE"
```

- 核对封存的 A/B 摘要、可见日志与原次、执行身份、报告与授权投影、轨迹及记录来源。完整核对包含 72 份确定性对照、216 份录制回放和其中 72 对 C0/Cblind 原答。开发数据单列。
- Cblind 复用同轮 C0 的原始响应，校验与 C 使用同一领域包。proposal_sha256 绑定原录制文件的全部字节。按 s1 至 sN 对齐日志，scenario 对齐原失败条目。stages 保留候选、通过项、新增项和模型判定理由。
- model_mode 为 recorded 时，服务读取已有录制，服务调用数为零。实际模型调用、耗时与费用单独核对 provider 计量。Cblind 不重复计费。这里只校验实验记录，独立 CODE 评定和本地 Phoenix 导出另行完成。
