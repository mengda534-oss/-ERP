# ARCH 01 · 读懂旧版与迁移起点

第一次练习可以从一张工时表开始。旧版 [app.py](../../app.py) 接收浏览器表单、核对会话和 CSRF，调用 [timesheets.py](../../timesheets.py) 的 `submit` 或 `review`。后者校验员工与项目关系、日期、小时数和版本号，借助 [store.py](../../store.py) 的事务将工时和审计一起保存。[schema.sql](../../schema.sql) 的 `approved_project_hours` 视图把审批结果提供给月报。

v2 将页面交给 Vue，把表单提交改成 HTTP JSON 请求。FastAPI 路由解析请求，服务层复用原业务规则，PostgreSQL 持久化。用同一个跨月工时例子比较两版，更容易发现计算或权限差异。详见[架构设计](../ARCHITECTURE.md)。

## 自己验证

在 v0.5.0 对应的旧版根目录，使用工作区允许的 Python 解释器。以下命令中的 python 代表已选定的解释器。

~~~sh
git rev-parse v0.5.0
git show v0.5.0:timesheets.py
python -m unittest -v
~~~

2026-12-18 的开发机验收中，标签对应 `6ac74f6`，Python 3.10.8 运行 9 项测试全部通过。测试使用临时库。练习时在 [test_acceptance.py](../../test_acceptance.py) 找到 `test_weekly_review_history_and_cost_hours`，先预测退回、重提、核准三个时点的 4 月和 5 月汇总，再和代码中的断言比对。

## 对照一张真实测试里的工时表

先打开[请求和响应样例](../design/BACKEND.md#工时契约示例)，再看[审批状态](../design/BUSINESS.md#审批状态)。以下步骤用旧版函数名标出阅读顺序，右栏写出 v2 的责任归属。

| 你想回答的问题 | v0.5.0 去哪里看 | v2 由谁处理 |
| --- | --- | --- |
| 用户填写什么 | `app.py → time_fields` | Vue 按日表单把日期、说明、十进制小时组装成 entries |
| 提交人是谁 | `app.py → apply_post` 和 `store.py → current_account` | FastAPI 认证依赖从会话恢复身份，写操作检查 CSRF |
| 多个项目合计超时怎么办 | `timesheets.py → entries` | 工时服务先锁定员工，再按日期检查全项目占用 |
| 两人打开同一审批页怎么办 | `timesheets.py → review、check_revision` | 校验审批资格，以待核准状态和修订号执行条件更新 |
| 跨月数据去了哪里 | `timesheets.py → monthly、project_actual` | 由核准视图按工作日期和项目汇总，查询前过滤数据范围 |

**动手练习。** 在旧版仓库中运行 `python -m unittest -v test_acceptance.Acceptance.test_weekly_review_history_and_cost_hours`。把第一次提交、被退回、重新提交、核准画成四行，每行写出修订号、周总时数和成本可用小时。再回答，如果上一页签仍携带修订号 1，它在何处被拒绝？

**核对。** 初次提交 9.25 小时，版本 1，退回仍是版本 1。重提变为 8.35 小时，版本 2。前三个时点可计成本工时均为零，核准后才变成 8.35。旧页签由修订号检查拒绝。v2 同时用[数据库条件更新](../design/DATABASE.md#事务与并发)保护并发写入。

## 两个面试问题

**怎样保障架构迁移过程中可以继续使用旧版？** 用标签定位已验证的源代码，任务分支的变更先进入集成分支，稳定分支保留旧版。数据库另做一致备份，切换前用副本演练并对账。切换后的新增数据需要单独处理。

**为什么同一套审批规则换了数据库还要测并发？** SQLite 的写事务串行执行。PostgreSQL 允许多个写事务同时进行，两个审批人可能同时读到待核准状态。用状态和修订号约束更新，检查受影响行数，再在同一事务写审计。跨项目日累计还需要锁定员工等共享记录。

下一步回到[任务入口](../START-HERE.md)，打开 ARCH 02，跑通 Vue 到 FastAPI 的第一次请求。
