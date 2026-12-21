# 伍德项目成本管理系统 工作入口

当前目录是正式仓库根目录。默认分支为 `main`。一次对话交付一张 [任务卡](docs/TASKS.md)，先核对 [GitHub 工单](https://github.com/mengda534-oss/-ERP/issues) 和 [合并记录](https://github.com/mengda534-oss/-ERP/pulls?q=is%3Apr+is%3Amerged)。

## 新对话提示词

~~~text
继续伍德项目 E:\shixixiangmu\ERP，完成 ERP-006 组织与员工管理（Issue #6）。读 AGENTS.md、ERP-START.md、docs/START-HERE.md、任务卡、设计和 ERP-005 笔记，核实 main 与在途进度，接续 erp-006 分支。复用认证、授权范围和审计，完成组织树、员工任职历史、账号关联、停用和重置，验证调动、汇报无环、会话撤销及最后管理员保护。复用 E 盘环境和一次性测试库，保护开发数据及 .env。已授权开发、全量回归、文档与中文笔记、提交推送、PR、跟踪 CI 并修复，全部通过后合并、核对工单、同步 main，简报并给出 ERP-007 提示词。
~~~

后续按 [路线](docs/ROADMAP.md) 替换编号和范围。若对话中断，提供任务编号和当前进度，先核对已存在的提交、PR 和检查，再继续未完成项。学习时打开 [ERP-001 笔记](docs/learning/ERP-001.md)，从第一条请求开始。

## 项目成本主线

已完成 ERP-001～005，下一张为 ERP-006。先核对[修订范围与业务待决项](docs/产品修改方案.md)。ERP-007 从客户直接签基础合同，008 立项，009～012 完成首演，013～015 接入成本与最终决算。/demo 是独立虚拟原型，正式页面通过会话及服务端权限取数。
