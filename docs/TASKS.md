# 分对话任务卡

[返回任务索引](START-HERE.md) · [架构与接口约定](ARCHITECTURE.md)

只读本次编号对应的卡片即可。GitHub 工单记录最新验收和状态。每个实现任务将中文学习笔记、操作说明和测试证据随代码交付，下一张卡在新对话中启动。ARCH 01 的学习材料在[分支和交接说明](START-HERE.md#分支和交接)。

## ARCH 01

**[版本归档与架构设计 · #17](https://github.com/mengda534-oss/-ERP/issues/17)**

### 设计与交接

[选型取舍](ARCHITECTURE.md#选型依据与取舍) · [旧版验收映射](design/TESTING.md#新旧验收映射)

以 v0.5.0 和 9 个旧版场景为基准。交给 ARCH 02 的内容包括工程根目录约定、健康检查路径、命名方式及最小 CI 验收。

### 目标

固定 ERP 05 的业务基准和回退点，让后续每个任务能从一段独立对话启动。

前置任务为 ERP 05 (#6)。从 `architecture/v2` 创建 `arch-01-design`，PR 目标为 `architecture/v2`。

### 实施范围

核对 main、ERP 01～05 测试、开发环境与远端工单。创建 v0.5.0 和 architecture/v2，记录模块边界、权限、数据迁移、测试和部署决策。

### 验收

- [ ] 标签指向 6ac74f6，旧版 9 项验收通过。
- [ ] 12 张 ARCH 卡片与 GitHub 编号一一对应，ERP 06～12 保留原验收标准并补充 v2 实施要求。
- [ ] 提交操作说明、验证结果和下一步。

### 学习练习

演示怎样从任务入口选择下一张卡，解释版本标签、任务分支和集成分支的区别。

## ARCH 02

**[前后端工程初始化 · #18](https://github.com/mengda534-oss/-ERP/issues/18)**

### 设计与交接

[前端入口](design/FRONTEND.md#应用入口) · [后端分层](design/BACKEND.md#目录和调用边界) · [端口](design/DEPLOYMENT.md#两条访问路径) · [CI](design/TESTING.md#github-actions)

先在 backend 交付 GET /api/v1/health，再由 frontend 的 api/client.ts 调用。记录两端的启动位置、锁文件、代理配置、成功响应和失败界面。交给 03 的是配置入口和测试命令，交给 04 的是路由出口与请求封装。

### 目标

从浏览器跑通 Vue → FastAPI 的第一条真实请求。

前置任务为 ARCH 01 (#17)。从 `architecture/v2` 创建 `arch-02-bootstrap`，PR 目标为 `architecture/v2`。

### 实施范围

建立 backend/、frontend/ 和 tests/e2e/。后端使用 FastAPI、Uvicorn、Pydantic 2，前端使用 Vite、Vue 3、TypeScript 严格模式、Element Plus、Pinia、Vue Router 和 Axios。配置 Vite 同源代理、环境示例、锁文件、Ruff、ESLint、Prettier 和最小 CI。隔离旧版运行入口与新包的导入路径。

### 验收

- [ ] 从干净检出按说明启动，GET /api/v1/health 返回 200，开发环境 /docs 可见。浏览器通过 /api 代理展示真实状态，停后端时显示可恢复的错误。
- [ ] 前端类型检查、构建、Vitest、Pytest 和一条 Playwright 冒烟测试通过。旧版仍可运行，忽略依赖目录、密钥和本地配置。
- [ ] 提交操作说明、验证结果和下一步。在 `docs/learning/ARCH-02.md` 写一份中文学习笔记。

### 学习练习

画出 5173 到 8000 的请求路径，自己增加一个响应字段并在页面显示。

## ARCH 03

**[PostgreSQL 模型与版本迁移 · #19](https://github.com/mengda534-oss/-ERP/issues/19)**

### 设计与交接

[逐表映射](design/DATABASE.md#逐表映射) · [并发控制](design/DATABASE.md#事务与并发) · [服务配置](design/DEPLOYMENT.md#服务与配置)

从 02 的配置读取数据库连接，建立同步 Session、首版 Alembic 迁移、测试库和 /api/v1/ready。交付实际版本号、建库命令、模型清单、事务接口与测试夹具，标出旧会话等映射例外。

### 目标

建立可重复初始化的 PostgreSQL 数据库，固定新旧数据映射。

前置任务为 ARCH 02 (#18)。从 `architecture/v2` 创建 `arch-03-database`，PR 目标为 `architecture/v2`。

### 实施范围

只负责 backend 的数据层、Alembic、开发测试用 PostgreSQL 服务和映射清单。对照 schema.sql 逐表记录键、索引、视图、空值、大小写、时间和数值转换。使用 SQLAlchemy 2 同步会话与 psycopg 3，明确事务归属。

### 验收

- [ ] 空库升级到 head，再次升级无变化。一次性测试库验证回退再升级、外键、大小写唯一性、金额及工时精度。
- [ ] 真实 PostgreSQL 集成测试验证异常回滚，验证仅核准工时进入汇总。给出可复现命令与映射清单，供 ARCH 10 使用。
- [ ] 提交操作说明、验证结果和下一步。在 `docs/learning/ARCH-03.md` 写一份中文学习笔记。

### 学习练习

对照一张合同表解释主外键、迁移版本和事务回滚。

## ARCH 04

**[前端布局与交互规范 · #20](https://github.com/mengda534-oss/-ERP/issues/20)**

### 设计与交接

[菜单和组件](design/FRONTEND.md#导航和页面) · [移动端与错误](design/FRONTEND.md#错误与移动端) · [会话契约](design/BACKEND.md#会话与错误)

在 02 的页面骨架上接入布局和通用表单。用测试身份验证角色菜单与加载、空态和失败恢复。交给 05 的内容包括当前用户类型、路由元数据、页面访问守卫及表单错误约定。

### 目标

在桌面和手机上建立一套可复用的中文业务页面。

前置任务为 ARCH 02 (#18)。从 `architecture/v2` 创建 `arch-04-frontend`，PR 目标为 `architecture/v2`。

### 实施范围

负责 frontend 的布局、公共组件、路由元数据和样式。基于 Element Plus 实现导航、分页列表、表单校验、反馈、空态及错误重试。先用测试夹具验证不同菜单，和 ARCH 05 协商用户及权限接口。

### 验收

- [ ] 360、375、768、1280 像素下验证导航、表单、弹窗和长表格。手机可操作，页面无整体横向溢出。
- [ ] 类型检查、构建、组件测试与浏览器冒烟通过。未实现业务入口不对用户开放，记录组件和接口约定。
- [ ] 提交操作说明、验证结果和下一步。在 `docs/learning/ARCH-04.md` 写一份中文学习笔记。

### 学习练习

从路由找到页面组件，跟踪一次表单校验和请求失败后的重试。

## ARCH 05

**[认证、会话与数据权限 · #21](https://github.com/mengda534-oss/-ERP/issues/21)**

### 设计与交接

[会话与错误](design/BACKEND.md#会话与错误) · [角色、范围和动作](design/BUSINESS.md#角色与数据权限) · [事务](design/DATABASE.md#事务与并发)

把 03 的账号和会话实体接到 04 的登录及路由守卫。提交可信来源、会话过期、CSRF、强制改密和撤销的接口证据。给 06～09 提供身份依赖、数据过滤入口、测试账号和能力清单。

### 目标

跑通首次初始化、登录、改密、退出与跨部门权限。

前置任务为 ARCH 03 (#19)、ARCH 04 (#20)。从 `architecture/v2` 创建 `arch-05-auth`，PR 目标为 `architecture/v2`。

### 实施范围

迁移 store.py 与 app.py 的认证流程，保留旧密码校验。定义用户、权限标识与数据范围，集中处理 Cookie、CSRF、可信来源和会话撤销。前端从当前用户接口生成导航，后端在每次业务操作判权。

### 验收

- [ ] 验证仅本机受控初始化、并发首次创建、临时密码强制修改、停用和角色改变后会话撤销、最后管理员保护。
- [ ] 员工、经理、管理员覆盖本人、同部门、直接及间接下属和范围外记录。对同源 HTTPS、无会话、错误 CSRF、越权请求做正反测试。
- [ ] 提交操作说明、验证结果和下一步。在 `docs/learning/ARCH-05.md` 写一份中文学习笔记。

### 学习练习

跟踪一次登录及后续请求，解释身份、功能权限和数据权限分别在哪里验证。

## ARCH 06

**[迁移 ERP 01～02 组织、账号与审计 · #22](https://github.com/mengda534-oss/-ERP/issues/22)**

### 设计与交接

[权限矩阵](design/BUSINESS.md#角色与数据权限) · [组织表映射](design/DATABASE.md#逐表映射) · [验收映射](design/TESTING.md#新旧验收映射)

在 05 的会话上验证组织调整后的动态范围。交付员工选择接口、汇报关系查询、审计追加和查询入口，以及后续可复用的跨部门测试数据。

### 目标

让管理员完整维护组织与账号，并可追溯关键变更。

前置任务为 ARCH 05 (#21)。从 `architecture/v2` 创建 `arch-06-organization`，PR 目标为 `architecture/v2`。

### 实施范围

对照 #2、#3 和旧版组织页面，迁移企业、分支、部门、岗位、员工、汇报链、账号管理与审计列表。复用 ARCH 05 鉴权和 ARCH 03 事务边界。

### 验收

- [ ] 浏览器完成建组织、建员工、开账号、首次改密、调岗、改上级、停用和重置密码。验证汇报环路、最后管理员与数据隔离。
- [ ] 关键修改与审计同事务，模拟失败后两者均回滚。管理员能按原规则查看审计，记录中排除密码和令牌。
- [ ] 提交操作说明、验证结果和下一步。在 `docs/learning/ARCH-06.md` 写一份中文学习笔记。

### 学习练习

解释递归汇报关系和一次调岗前后的数据范围。

## ARCH 07

**[迁移 ERP 03 客户商务 · #23](https://github.com/mengda534-oss/-ERP/issues/23)**

### 设计与交接

[商务链](design/BUSINESS.md#商务到交付) · [类型与精度](design/DATABASE.md#类型与约束) · [并发样例](design/TESTING.md#并发样例)

使用 06 的员工范围过滤客户链。交付含税拆分、合同和付款节点约束的测试与一份赢单合同夹具，供 08 验证合同建项及商务字段隔离。

### 目标

复现客户到合同付款节点的整条业务链。

前置任务为 ARCH 06 (#22)。从 `architecture/v2` 创建 `arch-07-sales`，PR 目标为 `architecture/v2`。

### 实施范围

对照 #4、sales.py 和旧验收测试，交付客户、联系人、商机、报价、合同、付款节点页面及 API。提取金额、税率和日期处理，复用审计与范围过滤。

### 验收

- [ ] 浏览器走通报价、赢单、签约、分期付款节点。验证跨客户关联、未赢单、合同期限、舍入、币种和负责人转交。
- [ ] 两个会话并发新增付款节点或调低合同额时，节点总额始终不超过合同额。列表、详情和写入均遵守客户链权限。
- [ ] 提交操作说明、验证结果和下一步。在 `docs/learning/ARCH-07.md` 写一份中文学习笔记。

### 学习练习

用含税金额、税率和两笔付款演示精确计算与锁定合同的原因。

## ARCH 08

**[迁移 ERP 04 项目与交接 · #24](https://github.com/mengda534-oss/-ERP/issues/24)**

### 设计与交接

[项目交接](design/BUSINESS.md#商务到交付) · [路由清单](design/BACKEND.md#路由清单) · [并发样例](design/TESTING.md#并发样例)

使用 07 的合同和跨部门账号完成从建项到转交的流程。交给 09 的是本人参与项目查询、当前负责人判断、任务交接前后可见范围样例。

### 目标

恢复合同建项、交付跟踪和跨部门授权。

前置任务为 ARCH 07 (#23)。从 `architecture/v2` 创建 `arch-08-projects`，PR 目标为 `architecture/v2`。

### 实施范围

对照 #5 与 projects.py，迁移模板快照、计划、阶段、里程碑、成员及负责人转交。保持商务授权和项目授权独立。

### 验收

- [ ] 覆盖旧模板变更、跨部门加入和移除、成员只能维护获授权任务、跨项目关联拒绝、负责人交接两种模式及历史。
- [ ] 浏览器验证交接前后双方可见范围及待办归属。两个会话并发交接只能有一次成功，失败操作不写成功审计。
- [ ] 提交操作说明、验证结果和下一步。在 `docs/learning/ARCH-08.md` 写一份中文学习笔记。

### 学习练习

用一个跨部门成员解释为何能处理项目且看不到合同金额。

## ARCH 09

**[迁移 ERP 05 周工时与审批 · #25](https://github.com/mengda534-oss/-ERP/issues/25)**

### 设计与交接

[工时页面](design/FRONTEND.md#工时编辑与审批) · [JSON 样例](design/BACKEND.md#工时契约示例) · [状态与汇总](design/BUSINESS.md#审批状态) · [并发控制](design/DATABASE.md#事务与并发)

基于 08 的项目权限把前后端按同一组示例联调。交给 10 的内容包括已核准视图结果和审核历史，给 ERP 06 保留通用决定记录与版本冲突处理方法。

### 目标

保留周工时、月汇总与成本输入的原有规则。

前置任务为 ARCH 08 (#24)。从 `architecture/v2` 创建 `arch-09-timesheets`，PR 目标为 `architecture/v2`。

### 实施范围

对照 #6、timesheets.py 和 approved_project_hours，迁移员工按项目填报、退回重提、版本校验、审批快照与月度汇总。提取可复用的审批决定记录，工时路由独立。

### 验收

- [ ] 验证本人禁批，项目负责人或直属经理审批，转交后即时生效。跨周拒绝、退回释放工时、同一人跨项目每日上限 24 小时。
- [ ] 并发提交、重复审核和旧版本审批覆盖真实 PostgreSQL。跨月样例 7.10 + 1.25 = 8.35 小时，仅核准记录进入实际与成本。
- [ ] 提交操作说明、验证结果和下一步。在 `docs/learning/ARCH-09.md` 写一份中文学习笔记。

### 学习练习

解释周一归周、工作日期归月、修订号与跨项目并发控制。

## ARCH 10

**[SQLite 数据迁移演练与对账 · #26](https://github.com/mengda534-oss/-ERP/issues/26)**

### 设计与交接

[演练顺序](design/DATABASE.md#结构迁移与数据演练) · [切换和回退](design/DEPLOYMENT.md#备份与切换)

接收 03 的映射和 06～09 的虚拟业务样例。提交脱敏的逐表数量、重复键、金额和工时差异、重跑结果与恢复记录。向 11 交付可自动运行的演练入口。

### 目标

在副本上验证旧系统数据可完整迁移并可回退。

前置任务为 ARCH 09 (#25)。从 `architecture/v2` 创建 `arch-10-migration`，PR 目标为 `architecture/v2`。

### 实施范围

按 ARCH 03 映射编写只读源库、预检、导入、校验和重跑工具。使用虚拟数据及获准副本，记录旧 ID、序列、时间、币种、审批历史、凭据兼容策略。提供停写、备份、切换和回退步骤。

### 验收

- [ ] 验证旧库只读、失败注入、回滚、重复导入、空库与缺表旧版处理。逐表核对数量、外键、员工关系、合同分币种金额、工时及审计历史。
- [ ] 旧账号可重新登录，旧会话失效，新建记录无 ID 冲突。对账报告脱敏，差异可定位。演练恢复到隔离目录。
- [ ] 提交操作说明、验证结果和下一步。在 `docs/learning/ARCH-10.md` 写一份中文学习笔记。

### 学习练习

用一条付款节点和一张周工时表展示如何证明迁移准确。

## ARCH 11

**[自动化测试与持续集成 · #27](https://github.com/mengda534-oss/-ERP/issues/27)**

### 设计与交接

[9 项映射](design/TESTING.md#新旧验收映射) · [并发样例](design/TESTING.md#并发样例) · [流水线](design/TESTING.md#github-actions)

在 02 的最小检查上汇总前序测试，固定测试数据和构建产物。交付通过的 Actions 运行链接、失败排查步骤和可供 12 在同一提交上复现的命令。

### 目标

让每个后续 PR 自动验证旧版业务等价性及新架构质量。

前置任务为 ARCH 10 (#26)。从 `architecture/v2` 创建 `arch-11-ci`，PR 目标为 `architecture/v2`。

### 实施范围

汇总前序测试，在 GitHub Actions 覆盖任务分支到 architecture/v2 以及集成到 main 的 PR。配置真实 PostgreSQL 服务、迁移验证、Ruff、Pytest、类型检查、ESLint、Vitest、构建及 Playwright。

### 验收

- [ ] 旧版 9 项场景有逐项映射，包括旧库升级、业务权限、并发和审计。空环境使用锁文件可复现，CI 使用虚拟数据。
- [ ] 检查实际 PR 结果、失败日志和脱敏测试产物。验证测试失败可阻止流水线通过，记录本地复现方法。
- [ ] 提交操作说明、验证结果和下一步。在 `docs/learning/ARCH-11.md` 写一份中文学习笔记。

### 学习练习

从一个失败的浏览器用例定位到请求、事务和数据库断言。

## ARCH 12

**[容器部署与架构验收 · #28](https://github.com/mengda534-oss/-ERP/issues/28)**

### 设计与交接

[部署拓扑](design/DEPLOYMENT.md#两条访问路径) · [启动与排查](design/DEPLOYMENT.md#启动与排查) · [测量清单](design/TESTING.md#性能与现场验收)

在 11 验证的提交上演练启动、升级、故障恢复和设备访问。记录实际镜像、迁移版本、证书、资源测量和剩余现场项，随集成总 PR 交接给 ERP 06。

### 目标

在目标环境验证整套运行方式，准备 v2 合入 main。

前置任务为 ARCH 11 (#27)。从 `architecture/v2` 创建 `arch-12-deploy`，PR 目标为 `architecture/v2`。

### 实施范围

交付 Compose、Caddy、构建镜像、显式迁移任务、健康检查和持久卷。验证同源 HTTPS、内网证书信任、断网运行、重启及恢复。区分 Windows 登录后运行和无人登录启动。

### 验收

- [ ] 在目标机或注明等效条件的机器记录 ERP 01～05 浏览器流程、10 并发、P95、错误率、后端常态内存及整套资源开销。保留原验收目标，列出待目标机验证项。
- [ ] 复核数据演练、备份回退、CI 与核心功能。提交集成验收记录，ARCH 12 先合到 architecture/v2，再单独准备 architecture/v2 → main 的总 PR。
- [ ] 提交操作说明、验证结果和下一步。在 `docs/learning/ARCH-12.md` 写一份中文学习笔记。

### 学习练习

从浏览器的 443 入口跟踪请求，解释容器、持久卷与故障恢复。

<a id="erp-next"></a>

## ERP 06～12 技术补充

在 v2 总 PR 合并到 main 后按 ERP 06 到 ERP 12 的顺序推进。每个任务沿用原工单中的交付内容及业务验收，开发分支从最新 main 创建，PR 回到 main。每张工单补充对应的 Pytest、浏览器验收及 `docs/learning/ERP-NN.md`。

### ERP 06

[审批路径](design/BUSINESS.md#采购与费用) · [并发测试](design/TESTING.md#并发样例)

[ERP 06: 采购与费用审批 · #7](https://github.com/mengda534-oss/-ERP/issues/7)

沿用 ARCH 09 的版本校验和审计能力。单据区分项目直接支出与公司公共支出，保存提交时类别、金额和门槛规则快照。经理初审，超过门槛追加管理员复核。验证门槛下、等于、超过三种金额，以及本人禁批、退回重提、重复审批和并发终审。仅终审通过的项目支出进入项目成本。

### ERP 07

[结算样例](design/BUSINESS.md#结算与成本报表) · [幂等事务](design/DATABASE.md#事务与并发)

[ERP 07: 开票、应收应付与收付款 · #8](https://github.com/mengda534-oss/-ERP/issues/8)

以 ERP 06 已批准单据和合同付款节点为来源。给发票、应收应付、每次收付款及分摊记录建立可追溯关联。复用精确金额、税率和币种规则。在 PostgreSQL 事务中锁定相应余额来源，验证分期、部分结算、并发超额、重复提交、越权和审计。逾期口径、财务权限和付款授权按业务确认结果实现。

### ERP 08

[成本来源和签认项](design/BUSINESS.md#结算与成本报表) · [工时口径](design/BUSINESS.md#审批状态)

[ERP 08: 项目成本与毛利计算 · #9](https://github.com/mengda534-oss/-ERP/issues/9)

复用 ARCH 09 核准工时和 ERP 06 终审项目成本，关联 ERP 07 的业务数据。记录岗位费率适用期和计算依据，保留来源明细。测试跨期调价、退回记录排除、项目与公共支出隔离、不同币种隔离。对照财务签认样例逐笔核验，保留原工单列出的开工条件。

### ERP 09

[汇总与下钻](design/BUSINESS.md#结算与成本报表) · [页面与组件](design/FRONTEND.md#导航和页面)

[ERP 09: 经营报表 · #10](https://github.com/mengda534-oss/-ERP/issues/10)

通过 FastAPI 的范围过滤和 PostgreSQL 聚合查询提供汇总与分页明细。Vue 3 和 ECharts 展示期间、部门、负责人筛选及来源单据下钻。核对 ERP 08 成本和毛利，检查越权、筛选前后汇总一致及大数据量查询耗时。

### ERP 10

[导入预检](design/BUSINESS.md#数据交换与提醒) · [错误定位](design/BACKEND.md#会话与错误)

[ERP 10: 表格导入导出 · #11](https://github.com/mengda534-oss/-ERP/issues/11)

基于同一业务服务和数据范围实现表格模板、预检、确认导入、错误行下载与导出。标明模板版本、列名、行号、字段、重复处理和提交范围。用虚拟数据验证重试不会重复入库、权限及金额日期精度，并核对导出结果。

### ERP 11

[附件授权](design/BUSINESS.md#数据交换与提醒) · [备份及恢复](design/DEPLOYMENT.md#备份与切换)

[ERP 11: 业务附件与备份恢复 · #12](https://github.com/mengda534-oss/-ERP/issues/12)

沿用 Compose 持久卷与业务记录授权。附件 API 校验关联记录、大小及访问权限，数据库保存元数据和校验信息。采用 PostgreSQL 一致性备份与配套附件清单，验证每日执行、30 天保留、手动备份、失败可见及全新环境恢复后的数量与内容校验。

### ERP 12

[启动排查](design/DEPLOYMENT.md#启动与排查) · [现场验收](design/TESTING.md#性能与现场验收)

[ERP 12: 提醒、自动启动与运行验收 · #13](https://github.com/mengda534-oss/-ERP/issues/13)

在 ARCH 12 部署基线上补齐 ERP 06～11 和全流程验收。原验收中的 SQLite 锁指标用于旧版基线，v2 记录 PostgreSQL 锁等待、连接池、失败率与事务重试。对目标 Windows 主机验证无人登录启动、重启、受信 HTTPS、断网和备份提醒。分别报告 API 常态内存、数据库、代理及 Docker/WSL 总开销，保留原 500 MB 目标、10 并发和 P95 指标。
