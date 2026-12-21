# 原次观察与核验 · 实验接口 v1

绑定项目、原次、服务修订、已读证据摘要和允许的 LAB 版本。明确运行后才关联同一请求。局部事实保留 role、subject、value、unit、phase、evidence，时间和检查轮次属于 phase，未见生效时间不补。来源为原次可见日志、断言、派生或适用条文。转出按运行内唯一申请与交易双方，CCD 按业务日、周期、修订、对象及轮次，VA 按账户、总额、修订与币种，交付按交付号、腿与日期。范围不全不借其他事件。相同作用域冲突需并列引用。缺证说明对象、时点、证据类型、原因和下一步。拒绝、未读、部分读取、明确空、未见、冲突及不适用分开。

实验投影沿用 Report v1 的 Claim，摘要以单个竖线分隔主体、角色、值、单位、阶段。仅受控短值。超长字段保留明确缺口。原文坐标 item、page、log 与 Unicode 半开区间。实验条文另加 rule、ID、版本、清单摘要。无授权时按证据依赖撤回。项目授权消失停止读取。旧报告按旧绑定核权，不迁移、不覆盖。默认项目禁用实验。

测试外壳每次交 example、arm、rep、execution、report_version、mode、elapsed_ms、extraction_ms、visible、published、readback、pre_projection、decisions。visible 仅列原次许可内容与不含偏移的 ref。pre_projection 是已核实、尚未缩减的事实数组。decisions 为 decision、reason、rule、role、subject 字典数组。评分器只按授权 GET 评分，核对发布身份。CODE 输出单独保存。正反例见 M32_EXAMPLES.json，仅说明契约，不是实测。

调查事件含 trace_id、span_id、parent_id、name、start_ns、end_ns 与受控 attrs。匿名 investigation、revision、execution 连接恢复与异步查看。拒绝与缺口用原因码及不透明的对象、证据别名。质量端独立运行 evaluation.score，按执行与报告摘要核对并投递。应用不读取评分、造数来源或质量凭据。
