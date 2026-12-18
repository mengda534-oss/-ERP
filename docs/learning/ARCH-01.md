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

## 两个面试问题

**怎样保障架构迁移过程中可以继续使用旧版？** 用标签定位已验证的源代码，任务分支的变更先进入集成分支，稳定分支保留旧版。数据库另做一致备份，切换前用副本演练并对账。切换后的新增数据需要单独处理。

**为什么同一套审批规则换了数据库还要测并发？** SQLite 的写事务串行执行。PostgreSQL 允许多个写事务同时进行，两个审批人可能同时读到待核准状态。用状态和修订号约束更新，检查受影响行数，再在同一事务写审计。跨项目日累计还需要锁定员工等共享记录。

下一步回到[任务入口](../START-HERE.md)，打开 ARCH 02，跑通 Vue 到 FastAPI 的第一次请求。
