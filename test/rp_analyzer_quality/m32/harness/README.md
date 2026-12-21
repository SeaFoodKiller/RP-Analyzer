# M3.2 授权报告演练

从候选仓库根目录执行。使用 Python 3.12、锁定的 service 依赖、macOS 沙箱，以及本轮 LAB 的本地 pg32 引导器。确认 18932 的 MCS 已关闭。真实 RP 限定 127.0.0.1 的 18081 端口，只给子进程当前项目普通成员的读取凭据。先跑公开检查。

```sh
umask 077
PY="$PWD/.venv/bin/python"
Q=test.rp_analyzer_quality.m32.harness
"$PY" -B -m unittest -v "$Q.test_harness"
```

每个新批次与配置使用一个新的专用库名和一个从未用过的输出目录。服务固定库名和最低权限角色，pg32 因而为各组分别创建隔离实例。下面的 shell 函数只清理本次成功创建的实例。将 `LAB` 指向专用工作目录，把 `RUN` 指向新建的受限结果目录。

```sh
run_service_trial() (
    set -eu
    store=$1
    arm=$2
    shift 2
    "$LAB/bin/pg32" "$store"
    trap '"$LAB/bin/pg32" --cleanup "$store"' EXIT
    "$PY" -B -m "$Q" --lab "$LAB" --store "$store" --arm "$arm" --out "$RUN/$store" "$@"
)
run_service_trial dev-live-b B --live --interrupt J19
run_service_trial dev-replay-a A --inputs "$LAB/../public/dev"
run_service_trial dev-replay-b B --inputs "$LAB/../public/dev"
```

- 实链从 `rp` 的 run.json 和 readback.json 定位两条原次，按开发清单核对输入摘要。回放接受输入目录或其 inputs 子目录。每份 JSON 只含 fragments 列表，外壳只把逐行 text 放入响应。回放的摄取时间仅用于 RP 排序。业务时间保留在原文中。
- 调用者通过 FastAPI TestClient 走真实 HTTP 路由。服务执行时只准连接本次 PG 和 RP。提交后重复同键检查排队身份，再经 run_one、发布、授权 GET、同键重交、第二次授权 GET。计时起止为首次提交和首次授权 GET 返回。中断在 interpreted 之后退出整个子进程，等真实租约到期，由新进程接管原工作。
- 服务端只持有原次定位。外壳核对发布记录、版本、执行、两次授权、日志条目摘要与可见原文。例子见 `test_harness.py` 中同一条日志从原次 5 的子步骤 6 改挂到另一原次。即使文本、ID 和页号相同，`receipts.verify_original` 也会拒绝接纳。
- `trials.json` 仅在本组通过上述检查后生成。每次的 `verification.json` 保存本地核对收据，`trace` 留待独立投递。原文、密钥、定位和原始账本始终留在受限目录。失败先查 `process.log` 和已封存的分项，保留失败目录。确认期间仅看完成状态。

## 固定响应

`--fixture` 只与回放 B 搭配。固定无效答复触发回退。四组共用同一个开发文件目录和候选版本，分别保存相同范围的本地轨迹。off、normal、unreachable、timeout 的差异由独立异步导出程序实施。外壳不接触 Phoenix 或评分参考。

```sh
for route in off normal unreachable timeout
do
    run_service_trial "harness-$route" B --fixture --inputs "$ONE_DEV_INPUT"
done
"$PY" -B -m "$Q.compare_fixture" --proof "$RUN"
```

比较程序检查已封存记录，保留业务事实、证据引用、版本号、读数、拒绝及费用。报告归一化只去掉独立调查 ID、报告 ID 和提交时间，并另验报告与原批次的绑定。零模型费用来自固定本地替身、真实调用为零。独立 CODE 一致性和实际投递情况需另核。

## 核验 A 与 F

用独立干净 F 检出重跑开发日志，按明确的证据坐标与授权 GET 核对。外壳只把可见原文、片段类型和临时编号交给禁网 F。每个回放场景的占位标题 Check status 会产生一条标题意图，核对标题和来源后单列。其余业务事实逐项比对主体、角色、值、单位、阶段、原文区间、投影前记录和最终授权事实，并对齐缺口、下一步。此处比较的是同一输入下的语义保留，独立评分另行运行。

```sh
"$PY" -B -m "$Q.compare_fix" --fix "$F" --trials "$RUN/dev-replay-a/trials.json"
```
