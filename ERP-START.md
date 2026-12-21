# 伍德项目成本管理系统 工作入口

当前目录是正式仓库根目录。默认分支为 `main`。一次对话交付一张 [任务卡](docs/TASKS.md)，先核对 [GitHub 工单](https://github.com/mengda534-oss/-ERP/issues) 和 [合并记录](https://github.com/mengda534-oss/-ERP/pulls?q=is%3Apr+is%3Amerged)。

## 新对话提示词

~~~text
读取 ERP-START.md 和 docs/START-HERE.md，本次只完成 ERP-005（GitHub #5，权限与审计体系）。
检查工作树、远端 main、ERP-004 合并记录及在途分支，按 docs/TASKS.md、需求、架构、安全、数据库、前后端及测试设计实施。使用 erp-005 分支，已有进度就接续。复用 E 盘已有 Python 环境、工具和 PostgreSQL 实例，保护开发库和本机配置。
接续 current_account 与 /auth/me，完成五类角色、能力、数据范围、同事务审计、授权页面和最后管理员并发保护。按任务卡验收并回归 ERP-001 至 ERP-004 和 /demo。写中文学习笔记并创建 PR，验收通过后合入 main，核对工单，给出下一张卡的提示词。
~~~

后续按 [路线](docs/ROADMAP.md) 替换编号和范围。若对话中断，提供任务编号和当前进度，先核对已存在的提交、PR 和检查，再继续未完成项。学习时打开 [ERP-001 笔记](docs/learning/ERP-001.md)，从第一条请求开始。

## 项目成本主线

已完成 ERP-001～004，下一张为 ERP-005。先核对[修订范围与业务待决项](docs/产品修改方案.md)。ERP-007 从客户直接签基础合同，008 立项，009～012 完成首演，013～015 接入成本与最终决算。/demo 是独立虚拟原型，正式页面通过会话及服务端权限取数。
