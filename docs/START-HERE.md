# 伍德智营 ERP · 新对话从这里开始

[架构设计](ARCHITECTURE.md) · [按编号读任务卡](TASKS.md) · [GitHub 工单](https://github.com/mengda534-oss/-ERP/issues) · [PR 记录](https://github.com/mengda534-oss/-ERP/pulls?q=is%3Apr) · [业务规格 #1](https://github.com/mengda534-oss/-ERP/issues/1)

## 怎么开始

每次只处理一张卡。初始交接为 ERP 01～05 已完成，ARCH 01 交付本套文档，ARCH 02 交付前后端工程。请从表中选择前置 PR 均已合入且尚未完成的第一项。多人或多个对话同时开发时，先查已有分支和 PR，避免重复。

把下面这段复制给新对话，后续只需更换第一行的编号。

~~~text
本次只完成 ARCH 03（GitHub #19）。先读 docs/START-HERE.md 和 docs/TASKS.md 对应任务卡，按卡片的设计链接读取相关章节，用 docs/ARCHITECTURE.md 核对全局约定。查看对应 GitHub Issue、前置 PR 和当前改动。
从最新 architecture/v2 创建任务分支，已有任务分支则接续。按工单实现并测试，写中文学习笔记，创建目标为 architecture/v2 的 PR，验收和检查通过后合入该集成分支，确认工单状态。
最后告诉我改了什么、验证结果、PR、未解决事项和下一段可复制的提示词。完成本卡后停下，后续任务另开对话。
~~~

接续中断的工作时复制下面这段。

~~~text
继续 ARCH NN。读 docs/START-HERE.md、对应任务卡和 Issue，检查现有工作目录、分支、PR、最近的交接记录及未提交修改。从第一个未完成的验收项继续，保留已有工作，完成本卡后交接。
~~~

## 如何在独立对话中使用设计

1. 从下方任务索引打开本卡。卡片中的「设计与交接」给出专题章节、需要接收的前序成果和本次交给下一张卡的内容。先确认本卡的可执行条件，再开始实现。
2. 根据需要查阅[前端](design/FRONTEND.md)、[后端与 API](design/BACKEND.md)、[业务权限](design/BUSINESS.md)、[数据库](design/DATABASE.md)、[部署](design/DEPLOYMENT.md)及[测试](design/TESTING.md)。这些文档描述目标行为。实际接口、命令、已通过的测试以该分支的代码和验证记录为准。
3. 将实际选型、使用命令、接口变化和验证证据随本卡交付。涉及共享结构时明确下一张卡需要同步的字段、迁移版本或配置项。合并后用新对话接续。

例如 ARCH 02 需要让 Vue 经由代理读取健康检查，并在后端离线时显示重试。ARCH 03 随后为数据库增加就绪检查，ARCH 04 可同时用既定接口开发加载和失败状态。ARCH 05 再把当前用户数据接入真实会话。

## 分支和交接

[ARCH 01 学习笔记 · 跟踪一次工时提交与回退演练](learning/ARCH-01.md)

[ARCH 02 启动与验收 · 从 Vue 检查 FastAPI 状态](learning/ARCH-02.md)

- `v0.5.0` 指向 [6ac74f6](https://github.com/mengda534-oss/-ERP/commit/6ac74f6a8dc3eead71bfc3aa955b82088b456ebd)，固定旧版的代码和 9 项测试基准。旧版仓库根目录运行 `python -m unittest -v`，测试使用临时数据库。
- `main` 保存稳定版。`architecture/v2` 汇集已通过验收的架构任务。任务分支负责单次改动，例如 `arch-02-bootstrap` → `architecture/v2`。如当前位于 main，可以用 `git show origin/architecture/v2:docs/START-HERE.md` 查看本文件。
- 第一轮按 01 → 02 → **03 与 04** → 05 → 06 → 07 → 08 → 09 → 10 → 11 → 12 顺序。03 与 04 可在 02 合入后并行。03 管后端数据库、迁移和数据库服务，04 管前端布局与组件。接口约定以 ARCH 02 和架构文档为准，根配置改动先协调。
- 同一个检出目录同一时刻只运行一个写代码的对话。并行时使用独立工作树或检出目录，各自使用独立端口、测试数据库和 Compose 项目名。启动前看 `git status -sb`、`git worktree list`、远端集成分支及在途 PR。工作区有其他人的修改时只暂存本任务文件。
- PR 写清对应工单、改动、复现命令、结果、剩余事项。集成分支并非默认分支，合并后核对 GitHub 工单状态，必要时显式关闭已通过验收的对应工单。验收未完成时记录阻塞和下一个动作。
- ARCH 12 通过后单独发起 `architecture/v2 → main` 总 PR，复核业务等价、旧库迁移、部署、恢复和 CI。总 PR 合入后切至 main，按 [ERP 06～12 技术补充](TASKS.md#erp-next) 和原工单逐张交付。正式数据切换另按[迁移方案](ARCHITECTURE.md)执行。

## 任务索引

| 本地卡片 | GitHub | 前置任务 | 开发分支 |
| --- | --- | --- | --- |
| [ARCH 01 · 版本归档与架构设计](TASKS.md#arch-01) | [#17](https://github.com/mengda534-oss/-ERP/issues/17) | ERP 05 | `arch-01-design` |
| [ARCH 02 · 前后端工程初始化](TASKS.md#arch-02) | [#18](https://github.com/mengda534-oss/-ERP/issues/18) | ARCH 01 | `arch-02-bootstrap` |
| [ARCH 03 · PostgreSQL 模型与版本迁移](TASKS.md#arch-03) | [#19](https://github.com/mengda534-oss/-ERP/issues/19) | ARCH 02 | `arch-03-database` |
| [ARCH 04 · 前端布局与交互规范](TASKS.md#arch-04) | [#20](https://github.com/mengda534-oss/-ERP/issues/20) | ARCH 02 | `arch-04-frontend` |
| [ARCH 05 · 认证、会话与数据权限](TASKS.md#arch-05) | [#21](https://github.com/mengda534-oss/-ERP/issues/21) | ARCH 03、ARCH 04 | `arch-05-auth` |
| [ARCH 06 · 迁移 ERP 01～02 组织、账号与审计](TASKS.md#arch-06) | [#22](https://github.com/mengda534-oss/-ERP/issues/22) | ARCH 05 | `arch-06-organization` |
| [ARCH 07 · 迁移 ERP 03 客户商务](TASKS.md#arch-07) | [#23](https://github.com/mengda534-oss/-ERP/issues/23) | ARCH 06 | `arch-07-sales` |
| [ARCH 08 · 迁移 ERP 04 项目与交接](TASKS.md#arch-08) | [#24](https://github.com/mengda534-oss/-ERP/issues/24) | ARCH 07 | `arch-08-projects` |
| [ARCH 09 · 迁移 ERP 05 周工时与审批](TASKS.md#arch-09) | [#25](https://github.com/mengda534-oss/-ERP/issues/25) | ARCH 08 | `arch-09-timesheets` |
| [ARCH 10 · SQLite 数据迁移演练与对账](TASKS.md#arch-10) | [#26](https://github.com/mengda534-oss/-ERP/issues/26) | ARCH 09 | `arch-10-migration` |
| [ARCH 11 · 自动化测试与持续集成](TASKS.md#arch-11) | [#27](https://github.com/mengda534-oss/-ERP/issues/27) | ARCH 10 | `arch-11-ci` |
| [ARCH 12 · 容器部署与架构验收](TASKS.md#arch-12) | [#28](https://github.com/mengda534-oss/-ERP/issues/28) | ARCH 11 | `arch-12-deploy` |

任务进度以 GitHub Issue 状态和实际合并的 PR 为准，避免多个对话同时改同一张进度表。查询示例：

~~~sh
gh issue list --state all --search "ARCH in:title" --limit 30
gh pr list --state all --base architecture/v2 --limit 30
~~~

## 每次交付

在 `docs/learning/ARCH-NN.md` 写一份面向熟悉 Python 和 SQLite 的实习生的中文笔记。说明业务目标、代码入口、一次完整请求或数据流、关键决策、可复现命令、一个可自己动手的小练习和两个面试问答。把结果和下一步放在本卡对应 PR，避免粘贴敏感配置或业务数据。

~~~text
任务编号与对应 Issue、分支、PR、合并提交
已完成的验收项和证据（命令、通过数量、关键场景）
未完成项、阻塞原因和下一步操作
学习笔记路径及建议先阅读的源码
下一张已解除依赖的卡片和可复制的新对话提示词
~~~
