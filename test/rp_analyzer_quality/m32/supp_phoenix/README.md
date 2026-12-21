# M3.2 补充实验的本机 Phoenix 对照

只读取已封存的服务收据、独立评分和模型计量。导出器没有模型客户端、评分执行器或业务重跑入口。沿用 M3.2 的认证回环实例和页面。凭据、提交收据及可点击索引都保留在仓库外。

## 从仓库根目录复验

使用已有 Python 3.12 环境。令 `L` 指向本机 M3.2 工作目录，该目录包含 `proof`、`supp` 和 `lab/phoenix`。输入修订是封存的服务候选。修改当前检出版本不会改变它。

```sh
export PYTHONPATH=src:test
REV=45c8882cdec0e284e566111b44c7084e0bc6f977
for lane in development faults confirmation
do
  python -B -m rp_analyzer_quality.m32.supp_phoenix \
    --root "$L/supp" --candidate "$REV" --lane "$lane" --mode verify
done
python -B -m rp_analyzer_quality.m32.supp_phoenix.walk "$L/supp/phoenix"
```

用浏览器登录 [本机 Phoenix](http://127.0.0.1:16231)，打开 `$L/supp/phoenix/index.html`。多组概览展示各实验汇总。逐例对照只打开两条运行，便于同时看到两端的输出。点击同一输入的对照，从调查、模型、判定追到终版授权读取的六项 CODE 注释。选择评分查看五维判定过程和各阶段统计。表中分数展示到小数点后三位，JSON 保留原值。

默认 `off` 仅做离线检查。首次创建独立实验用 `--mode publish`，完成后自动以 GET 逐页回读。再次执行相同投递应为零写入。`verify` 只发送 GET，将本机核对记录追加至 `outcomes.ndjson` 和 `delivery.ndjson`。不同策略的项目最多三个并发，span 每批最多 250 个。每个项目单独记录写入意图。遇到中断或回执丢失，先以 `verify` 查清状态。只有核对完成或确认缺少对象后，才允许再次投递。报告、匿名引用、时钟、分数或 ID 对不上时保留现场。索引只在完整核对后生成。

## 计数与回溯

- 开发的四份 C 输入单列。诊断对照的 24 份输入在同一个数据集中比较，策略与重复号构成 14 个实验。A、B0、B、Drop、Swap 各一次，C0、C、Cblind 各三次，共 336 份报告。
- A、B 沿用原始 48 份报告、评分与实测时钟。先校验旧文件摘要和原索引，再生成独立 span ID，避开 Phoenix 实例全局 ID 冲突。可通过 `source_span`、`source_trace` 和原调查链接回查。实验元数据中的修订指补充实验，运行输出中的 `candidate` 指该服务实际执行的修订。
- C0、C 的实际调用各 72 次。模型回执绑定来源、输入、重复号和文件摘要。调用及服务回放按各自的真实时钟记录。模型在 `model.propose` 中计量，服务根节点记录 worker 自身的 `off`，服务端 `propose` 记录 `recorded` 和零次调用。Cblind 另走程序校验和授权报告，复用同一 C0 回执，指向同一条模型 Trace。索引的 `physical_calls` 按原始调用计数。命令输出中的 `model_calls` 是归档计量总数。
- 授权报告保留受控类别、别名和摘要。阶段 F1 与计数来自独立产出的 `stages.json`。严格分和五个适用性维度来自 `scores.json`，分别绑定实验运行和授权读取。模型原文、请求正文、密钥、参考答案与评分输入全文不进入 Phoenix。

## 首败和诊断复执行

`faults` 单列首轮停止且未发布的执行。每条首败以组别、重复号、输入、原执行键组成独立匿名样本，属于同一个 `NoReport-1` 实验。输出中的 `arm` 和 `rep` 对应原任务。服务未到提议步骤，未使用模型回执。严格分 0、五维不适用。索引的 `readback` 字段在这个实验里指向终结 worker，便于回查六项 CODE。没有授权 GET、投影摘要或虚构评分步骤。

`confirmation` 是完整配对诊断集。离线检查要求首败和对应复执行引用同一个模型回执文件摘要。按 `previous_failure` 和 `diagnostic_execution` 双向回查。首轮统计保留原始失败，不能直接使用诊断集替代。
