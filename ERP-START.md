# 伍德智营 ERP 工作入口

当前目录是正式仓库根目录。默认分支为 `main`。一次对话交付一张 [任务卡](docs/TASKS.md)，先核对 [GitHub 工单](https://github.com/mengda534-oss/-ERP/issues) 和 [合并记录](https://github.com/mengda534-oss/-ERP/pulls?q=is%3Apr+is%3Amerged)。

## 新对话提示词

~~~text
读取 ERP-START.md 和 docs/START-HERE.md，本次只完成 ERP-002（GitHub #2，PostgreSQL 数据库基础）。
检查工作树、远端 main、前置 PR 及在途分支，按 docs/TASKS.md 和架构、数据库、后端、部署、测试设计实施。使用 erp-002 分支，已有进度就接续。复用 E 盘已有 Python 环境和工具，先核实 PostgreSQL 或容器条件。
从空 PostgreSQL 库开始，交付版本基线、事务、就绪检查、隔离测试和 CI。写中文学习笔记并创建 PR，验收通过后合入 main，核对工单，给出下一张卡的提示词。
~~~

后续按 [路线](docs/ROADMAP.md) 替换编号和范围。若对话中断，提供任务编号和当前进度，先核对已存在的提交、PR 和检查，再继续未完成项。学习时打开 [ERP-001 笔记](docs/learning/ERP-001.md)，从第一条请求开始。
