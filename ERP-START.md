# 伍德项目成本管理系统 工作入口

当前目录是正式仓库根目录。默认分支为 `main`。一次对话交付一张 [任务卡](docs/TASKS.md)，先核对 [GitHub 工单](https://github.com/mengda534-oss/-ERP/issues) 和 [合并记录](https://github.com/mengda534-oss/-ERP/pulls?q=is%3Apr+is%3Amerged)。

## 新对话提示词

~~~text
读取 ERP-START.md 和 docs/START-HERE.md，本次只完成 ERP-004（GitHub #4，认证与会话管理）。
检查工作树、远端 main、ERP-002 和 ERP-003 合并记录及在途分支，按 docs/TASKS.md、需求、架构、安全、数据库、前后端及测试设计实施。使用 erp-004 分支，已有进度就接续。复用 E 盘已有 Python 环境、工具和 PostgreSQL 实例，保护开发库和本机配置。
完成首位管理员初始化、登录、首次改密、会话恢复、过期提示、本站回跳及退出。按任务卡验收并回归 ERP-001 至 ERP-003。写中文学习笔记并创建 PR，验收通过后合入 main，核对工单，给出下一张卡的提示词。
~~~

后续按 [路线](docs/ROADMAP.md) 替换编号和范围。若对话中断，提供任务编号和当前进度，先核对已存在的提交、PR 和检查，再继续未完成项。学习时打开 [ERP-001 笔记](docs/learning/ERP-001.md)，从第一条请求开始。

## 项目成本主线

已合并 ERP-001～003，下一张为 ERP-004。先核对[修订范围与业务待决项](docs/产品修改方案.md)。ERP-007 从客户直接签基础合同，008 立项，009～012 完成首演，013～015 接入成本与最终决算。/demo 是独立虚拟原型，正式页面通过会话及服务端权限取数。
