# 开发任务卡

[路线和依赖](ROADMAP.md) · [启动与交接](START-HERE.md) · [需求](REQUIREMENTS.md) · [架构](ARCHITECTURE.md)

编号采用 ERP-001 至 ERP-020。每次交付一张卡。以下是目标和验收条件，实际进度以合并的 PR 和工单为准。

## ERP-001

**项目重建与架构设计** · [工单 #1](https://github.com/mengda534-oss/-ERP/issues/1) · 分支 `erp-001` → `main`

让开发者从空白检出跑通 Vue 和 FastAPI，建立单一主分支和可交接的任务体系。

- 前置任务为 项目起点（可直接开始）。对应[用户故事](REQUIREMENTS.md) 50,53。
- 设计参考 [接口](design/BACKEND.md) · [前端](design/FRONTEND.md) · [测试](design/TESTING.md)。
- **开发与数据**　交付锁文件、环境示例、CI、架构决策、需求与 20 张任务卡。服务存活检查独立于业务存储。
- **接口**　GET /health 在开发和生产均返回 200 与 {"status":"ok"}，开发环境提供 /docs。 路径前缀为 `/api/v1`。
- **页面**　首页展示后端状态和检查按钮，连接失败可原地重试。

### 验收与交接

- [ ] 从干净检出执行锁定安装、Ruff、Pytest、ESLint、格式、严格类型、Vitest、构建和 Playwright。
- [ ] 开发模式与构建预览均经同源代理，停服提示失败，恢复后再次读取 JSON。核对 54 条故事和任务编号。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-001.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　画出浏览器到 API 的请求路径，说明 HTML 为什么不能作为健康响应。

## ERP-002

**PostgreSQL 数据库基础** · [工单 #2](https://github.com/mengda534-oss/-ERP/issues/2) · 分支 `erp-002` → `main`

为后续业务模块提供可重复建库、回滚及隔离测试的基础。

- 前置任务为 [ERP-001](#erp-001)。对应[用户故事](REQUIREMENTS.md) 53。
- 设计参考 [数据库](design/DATABASE.md) · [接口](design/BACKEND.md) · [部署](design/DEPLOYMENT.md) · [测试](design/TESTING.md)。
- **开发与数据**　在 backend 接入 SQLAlchemy 2 同步 Session、psycopg 3、Alembic 单版本链和首版空库基线。根 compose.yaml 提供开发及隔离测试 PostgreSQL，连接配置进入 Settings 和环境示例，锁定依赖。业务表由各模块创建。
- **接口**　GET /ready 检查连接与当前版本，匹配返回 200，断连或版本落后返回 503 和请求编号。GET /health 只测进程。 路径前缀为 `/api/v1`。
- **页面**　通过 /docs 和命令行核对两个端点，补充建库、重启、测试及销毁测试库的命令。

### 验收与交接

- [ ] 在独立空库执行 upgrade head 两次、downgrade base、再次升级。真实数据库验证两个连接、提交可见、异常回滚、连接释放及开发库保护。
- [ ] CI 启动 PostgreSQL，验证版本落后和恢复、断连超时、服务日志脱敏。记录版本号、事务调用和测试夹具。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-002.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　用两个 Session 观察提交前后的可见性。

## ERP-003

**前端设计系统** · [工单 #3](https://github.com/mengda534-oss/-ERP/issues/3) · 分支 `erp-003` → `main`

让员工在桌面和手机上用同一套交互完成导航、查询和表单操作。

- 前置任务为 [ERP-001](#erp-001)。对应[用户故事](REQUIREMENTS.md) 50。
- 设计参考 [前端](design/FRONTEND.md) · [测试](design/TESTING.md)。
- **开发与数据**　建立布局、颜色与间距、中文组件、分页、表单、状态反馈和路由元数据。页面状态用本地状态或 URL，使用虚拟数据演示通用组件。
- **接口**　沿用 GET /health，定义分页及 401、403、404、409、422 和请求编号的客户端处理。 路径前缀为 `/api/v1`。
- **页面**　桌面侧栏、移动抽屉、标题和键盘焦点，保留状态页，按已交付功能显示入口。

### 验收与交接

- [ ] Vitest 验证筛选、过期请求、重复提交和字段错误保留。
- [ ] Playwright 覆盖 360、375、768、1280 像素，刷新可还原路径，窄屏操作按钮可达。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-003.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　给长表设计手机端查看关键列的方式。

## ERP-004

**认证与会话管理** · [工单 #4](https://github.com/mengda534-oss/-ERP/issues/4) · 分支 `erp-004` → `main`

让首位管理员安全初始化，员工可登录、改密和退出。

- 前置任务为 [ERP-002](#erp-002)、[ERP-003](#erp-003)。对应[用户故事](REQUIREMENTS.md) 2,3,42。
- 设计参考 [权限](design/SECURITY.md) · [接口](design/BACKEND.md) · [前端](design/FRONTEND.md)。
- **开发与数据**　建立 accounts、sessions 和登录事件记录。唯一登录名、密码散列、令牌摘要、过期和撤销时间。由本机一次性命令创建首位管理员。
- **接口**　POST /auth/login、/auth/change-password、/auth/logout 与 GET /auth/me。写操作核对可信来源和适用的 CSRF 令牌。 路径前缀为 `/api/v1`。
- **页面**　登录、首次改密、会话恢复、过期提示和本站路径回跳。

### 验收与交接

- [ ] 并发初始化仅成功一次。验证错误密码、首次改密限制、过期、退出、改密后旧会话失效。
- [ ] 浏览器检查 Cookie 属性、刷新、跨账号清理，日志屏蔽敏感字段。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-004.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　画出一次登录到退出的会话生命周期。

## ERP-005

**权限与审计体系** · [工单 #5](https://github.com/mengda534-oss/-ERP/issues/5) · 分支 `erp-005` → `main`

按岗位能力和记录范围限制访问并追溯每次关键变更。

- 前置任务为 [ERP-004](#erp-004)。对应[用户故事](REQUIREMENTS.md) 4,5,6,7,8,24,42,43。
- 设计参考 [权限](design/SECURITY.md) · [数据库](design/DATABASE.md) · [业务](design/BUSINESS.md)。
- **开发与数据**　建立角色、能力、账号授权和 audit_events，统一权限依赖、范围查询与业务同事务审计。员工层级和项目成员关系由后续模块接入。
- **接口**　GET /auth/me 返回能力，GET /audit-events 仅管理员可查，PUT /accounts/{id}/roles 校验最后一位管理员。 路径前缀为 `/api/v1`。
- **页面**　角色配置、权限菜单和审计列表，展示对象、时间、操作者及脱敏摘要。

### 验收与交接

- [ ] 使用虚拟关系验证自己、同部门、上下级、跨部门成员及管理员的范围。撤权后列表和详情即时生效。
- [ ] 检查无权访问、分页总数、本人禁批、并发撤销最后管理员及审计写入异常回滚。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-005.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　解释为何隐藏菜单后还要过滤服务端查询。

## ERP-006

**组织与员工管理** · [工单 #6](https://github.com/mengda534-oss/-ERP/issues/6) · 分支 `erp-006` → `main`

维护单企业组织树、员工任职、汇报关系和账号生命周期。

- 前置任务为 [ERP-005](#erp-005)。对应[用户故事](REQUIREMENTS.md) 1,2,4,6,8,44,45。
- 设计参考 [业务](design/BUSINESS.md) · [权限](design/SECURITY.md) · [数据库](design/DATABASE.md)。
- **开发与数据**　建立公司、分支、部门、岗位、员工和任职历史，账号关联员工。唯一工号，直属上级无环，岗位能力接入鉴权。
- **接口**　GET/POST /employees、PATCH /employees/{id}、POST /accounts/{id}/disable 与 /accounts/{id}/reset-password，提供组织资源维护。 路径前缀为 `/api/v1`。
- **页面**　组织树、员工列表、任职编辑、账号停用和重置确认。

### 验收与交接

- [ ] 测试重复工号、跨部门调动、循环上级、停用后会话失效及保留最后管理员。
- [ ] 浏览器创建组织和员工，重置后首次改密，核对经理范围、历史归属和审计。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-006.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　画出部门树和汇报链不一致时的查询范围。

## ERP-007

**客户与联系人** · [工单 #7](https://github.com/mengda534-oss/-ERP/issues/7) · 分支 `erp-007` → `main`

让销售共享可见客户和联系人，安全转交责任。

- 前置任务为 [ERP-006](#erp-006)。对应[用户故事](REQUIREMENTS.md) 5,6,9,44,45。
- 设计参考 [业务](design/BUSINESS.md) · [权限](design/SECURITY.md) · [数据库](design/DATABASE.md)。
- **开发与数据**　建立 customers、contacts、负责人历史。联系人归属唯一客户，负责人变更写入审计并刷新整条商务链权限。
- **接口**　GET/POST /customers、POST /customers/{id}/contacts 和 /customers/{id}/handover。 路径前缀为 `/api/v1`。
- **页面**　客户筛选、详情、联系人编辑、移交确认与历史。

### 验收与交接

- [ ] 验证不可见客户的列表、总数和嵌套资源，拒绝跨客户修改联系人。
- [ ] 交接后原负责人失去范围，新负责人能继续处理，过期版本返回 409。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-007.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　按客户写一条限定范围的联系人查询。

## ERP-008

**商机与报价** · [工单 #8](https://github.com/mengda534-oss/-ERP/issues/8) · 分支 `erp-008` → `main`

跟踪线索和商机阶段，留存可追溯的报价版本。

- 前置任务为 [ERP-007](#erp-007)。对应[用户故事](REQUIREMENTS.md) 10,11,29。
- 设计参考 [业务](design/BUSINESS.md) · [接口](design/BACKEND.md) · [数据库](design/DATABASE.md)。
- **开发与数据**　建立 opportunities、quotes、quote_lines。客户与商机复合归属，报价按版本保存明细、税率与币种快照。
- **接口**　POST /opportunities、/opportunities/{id}/transition、/opportunities/{id}/quotes 和 GET /quotes/{id}。 路径前缀为 `/api/v1`。
- **页面**　商机阶段、跟进记录、报价编辑和版本对比。

### 验收与交接

- [ ] 覆盖有效流转、赢单或丢单、错配客户、并发改版、金额精度及越权。
- [ ] 核对含税 1060 元、税率 6% 的拆分，后续修改保留历史版本。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-008.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　说明为什么保存报价当时的税率。

## ERP-009

**合同管理** · [工单 #9](https://github.com/mengda534-oss/-ERP/issues/9) · 分支 `erp-009` → `main`

从赢单商机签约并将应收计划分解到付款节点。

- 前置任务为 [ERP-008](#erp-008)。对应[用户故事](REQUIREMENTS.md) 12,26,29,42。
- 设计参考 [业务](design/BUSINESS.md) · [数据库](design/DATABASE.md) · [测试](design/TESTING.md)。
- **开发与数据**　建立 contracts、payment_milestones。唯一合同号、有效日期、币种、条款及税率，锁定合同后校验节点合计。
- **接口**　POST /contracts、PATCH /contracts/{id}、POST /contracts/{id}/payment-milestones，变更附修订号。 路径前缀为 `/api/v1`。
- **页面**　合同列表、签约、付款计划、变更原因与历史。

### 验收与交接

- [ ] 拒绝未赢单、错配客户、日期倒置、节点超额、已有节点后改币种或降额越界。
- [ ] 两个连接并发新增节点时总额仍受约束，修改节点时正确扣除原值。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-009.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　给 1000 元合同设计两个并发写入用例。

## ERP-010

**项目管理** · [工单 #10](https://github.com/mengda534-oss/-ERP/issues/10) · 分支 `erp-010` → `main`

按合同立项，支持跨部门协作、阶段计划和负责人交接。

- 前置任务为 [ERP-009](#erp-009)。对应[用户故事](REQUIREMENTS.md) 7,13,14,15,16,44,45。
- 设计参考 [业务](design/BUSINESS.md) · [权限](design/SECURITY.md) · [数据库](design/DATABASE.md)。
- **开发与数据**　建立阶段模板、projects、project_members、阶段和里程碑。建项复制模板，计划工时与实际核准值分开。
- **接口**　POST /projects、/projects/{id}/members、/projects/{id}/handover，PATCH /projects/{id}/stages/{stage_id}。 路径前缀为 `/api/v1`。
- **页面**　项目列表、阶段进度、里程碑、成员管理、交接预览和结果。

### 验收与交接

- [ ] 核对跨项目 ID、移除有待办成员、模板变更、并发交接及历史归属。
- [ ] 成员可处理本人事项，商务金额单独判权。交接可转交未完成事项或保留原成员。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-010.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　列出一次负责人交接需要锁定的记录。

## ERP-011

**工时管理** · [工单 #11](https://github.com/mengda534-oss/-ERP/issues/11) · 分支 `erp-011` → `main`

按项目提交每周工时，核准后按工作日进入月报和实际投入。

- 前置任务为 [ERP-010](#erp-010)。对应[用户故事](REQUIREMENTS.md) 16,17,18,19,24,25,42。
- 设计参考 [业务](design/BUSINESS.md) · [数据库](design/DATABASE.md) · [测试](design/TESTING.md)。
- **开发与数据**　周表按员工、项目、周一唯一。逐日明细、修订快照、决定历史分表，员工日累计以稳定顺序加锁。
- **接口**　POST /timesheets、/timesheets/{id}/review、/timesheets/{id}/resubmit，GET /timesheets/summary?month=2027-04。 路径前缀为 `/api/v1`。
- **页面**　周一至周日填报、退回意见、重提、待核准和月度汇总。

### 验收与交接

- [ ] 核对直属经理与项目负责人资格、本人禁批、退回释放额度、每日跨项目最多 24 小时和并发重复审批。
- [ ] 跨月周表核准后 4 月 7.10 小时、5 月 1.25 小时。未核准记录排除，旧版本决定可查。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-011.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　写出按工作日期分组的月度汇总。

## ERP-012

**采购管理** · [工单 #12](https://github.com/mengda534-oss/-ERP/issues/12) · 分支 `erp-012` → `main`

按项目或公共支出提交采购，超过门槛追加管理员复核。

- 前置任务为 [ERP-011](#erp-011)。对应[用户故事](REQUIREMENTS.md) 20,21,22,23,24,25,31,33,43。
- 设计参考 [业务](design/BUSINESS.md) · [权限](design/SECURITY.md) · [数据库](design/DATABASE.md)。
- **开发与数据**　采购申请、类别、明细、审批策略和版本化决定。提交保存归属、币种、税率与门槛快照。
- **接口**　POST /purchases、/purchases/{id}/review、/purchases/{id}/resubmit 和 /purchases/{id}/void。 路径前缀为 `/api/v1`。
- **页面**　申请、审批队列、决定时间线、门槛设置及带原因的作废。

### 验收与交接

- [ ] 验证低于、等于、高于门槛，禁止自批和跳级，退回重提用新版本。
- [ ] 并发终审只生效一次，公共支出单列，追溯作废前后记录。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-012.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　画出超额采购的两级审批状态图。

## ERP-013

**费用管理** · [工单 #13](https://github.com/mengda534-oss/-ERP/issues/13) · 分支 `erp-013` → `main`

员工按类别申请报销，财务追溯归属、审批与更正。

- 前置任务为 [ERP-012](#erp-012)。对应[用户故事](REQUIREMENTS.md) 20,21,22,23,24,25,31,33,43。
- 设计参考 [业务](design/BUSINESS.md) · [权限](design/SECURITY.md) · [数据库](design/DATABASE.md)。
- **开发与数据**　费用单、逐项明细、类别配置。复用门槛和审批历史机制，保留更正来源和原因。
- **接口**　POST /expenses、/expenses/{id}/review、/expenses/{id}/resubmit 和 /expenses/{id}/corrections。 路径前缀为 `/api/v1`。
- **页面**　报销明细、项目选择、公共支出、退回修订和更正对照。

### 验收与交接

- [ ] 测试金额合计、超额复核、无项目资格、重复审批、本人禁批及审计失败回滚。
- [ ] 浏览器核对项目和公共费用分流，更正产生可追溯记录并保留原单。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-013.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　追踪一笔更正对直接成本的影响。

## ERP-014

**财务往来** · [工单 #14](https://github.com/mengda534-oss/-ERP/issues/14) · 分支 `erp-014` → `main`

按已确认来源跟踪发票、应收应付、分期收付款与未结余额。

- 前置任务为 [ERP-013](#erp-013)。对应[用户故事](REQUIREMENTS.md) 26,27,28,29,42,43,54。
- 设计参考 [业务](design/BUSINESS.md) · [数据库](design/DATABASE.md) · [权限](design/SECURITY.md)。
- **开发与数据**　发票、往来、资金流水和分摊独立建模，业务幂等键唯一，锁定来源和余额。先确认付款授权、税额舍入、逾期和退款规则。
- **接口**　POST /invoices、/settlements、/settlements/{id}/allocations，GET /balances，写入带幂等键。 路径前缀为 `/api/v1`。
- **页面**　开票、收付款、分摊、余额、冲销与明细追溯。

### 验收与交接

- [ ] 手算 1060 元分两笔收 400 和 660，核对剩余 660 与 0。并发分摊防超额，重复请求只记一次。
- [ ] 拒绝跨币种分摊和无付款能力的操作，更正后追溯单据、资金、余额和审计。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-014.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　解释开票额、到账额和未结余额的关系。

## ERP-015

**项目成本与毛利** · [工单 #15](https://github.com/mengda534-oss/-ERP/issues/15) · 分支 `erp-015` → `main`

让经理从毛利追溯收入、逐日人工成本和项目直接支出。

- 前置任务为 [ERP-014](#erp-014)。对应[用户故事](REQUIREMENTS.md) 30,31,32,33,54。
- 设计参考 [业务](design/BUSINESS.md) · [数据库](design/DATABASE.md) · [测试](design/TESTING.md)。
- **开发与数据**　岗位费率按有效期保存，成本来源唯一，保留规则版本。签认收入分配、历史重算、不可计费工时和退款口径。
- **接口**　POST /cost-rates，GET /projects/{id}/costs 和 /projects/{id}/margin。 路径前缀为 `/api/v1`。
- **页面**　岗位费率维护、成本明细、缺失费率提示和毛利追溯。

### 验收与交接

- [ ] 验证费率生效边界、缺失与重叠、跨月、作废和公共支出排除。已终审支出付款后只计一次。
- [ ] 用独立手算样例核对一合同多项目分配与重算，金额权限覆盖明细和总计。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-015.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　计算两种费率下的人工成本并标明来源。

## ERP-016

**经营分析与工作台** · [工单 #16](https://github.com/mengda534-oss/-ERP/issues/16) · 分支 `erp-016` → `main`

按授权查看经营趋势和待办，支持从汇总下钻到来源。

- 前置任务为 [ERP-015](#erp-015)。对应[用户故事](REQUIREMENTS.md) 19,32,34,35,36。
- 设计参考 [前端](design/FRONTEND.md) · [业务](design/BUSINESS.md) · [测试](design/TESTING.md)。
- **开发与数据**　各事实表先按期间、部门、负责人、币种聚合，再关联报表投影。接入 ECharts 和已有审批待办。
- **接口**　GET /dashboard、/reports/{name} 和 /reports/{name}/details，共用范围和筛选参数。 路径前缀为 `/api/v1`。
- **页面**　工作台、合同、进度、工时、采购、费用、余额和毛利报表，图表提供等价表格。

### 验收与交接

- [ ] 多笔收入与多笔支出联合查询防重复，核对汇总、明细、分页和空结果。
- [ ] 浏览器切换经理和员工、筛选与刷新，验证授权总数及无权限下钻。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-016.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　演示多对多连接导致重复计价的原因。

## ERP-017

**Excel 导入导出** · [工单 #17](https://github.com/mengda534-oss/-ERP/issues/17) · 分支 `erp-017` → `main`

提供员工、客户、合同、项目、采购、费用和应收应付的标准模板与数据交换。

- 前置任务为 [ERP-016](#erp-016)。对应[用户故事](REQUIREMENTS.md) 39,40,41,42,53。
- 设计参考 [业务](design/BUSINESS.md) · [权限](design/SECURITY.md) · [测试](design/TESTING.md)。
- **开发与数据**　记录模板版本、批次、行标识、结果和错误，复用各业务校验及权限。预检与提交分开，成功行可幂等重试。
- **接口**　GET /templates/{resource}、POST /imports/preview、/imports/{id}/commit、GET /exports/{resource}。 路径前缀为 `/api/v1`。
- **页面**　模板下载、上传预检、行列错误、修正重试和授权导出。

### 验收与交接

- [ ] 有效行、重复行、错误引用、空值、格式错误、公式文本及提交前权限变化均有断言。
- [ ] 用虚拟表格往返验证精度、日期、授权列与审计，失败重试避免重复入账。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-017.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　设计一份三行混合错误的导入样例。

## ERP-018

**附件与通知** · [工单 #18](https://github.com/mengda534-oss/-ERP/issues/18) · 分支 `erp-018` → `main`

按来源权限访问本地附件并接收业务及运行提醒。

- 前置任务为 [ERP-017](#erp-017)。对应[用户故事](REQUIREMENTS.md) 36,37,38,45,47。
- 设计参考 [权限](design/SECURITY.md) · [部署](design/DEPLOYMENT.md) · [测试](design/TESTING.md)。
- **开发与数据**　附件元数据、内容摘要、存储键、提醒事件和已读记录分开。生成备份清单接口，运行状态从部署模块读取。
- **接口**　POST /attachments、GET /attachments/{id}/content、GET /notifications 和 POST /notifications/{id}/read。 路径前缀为 `/api/v1`。
- **页面**　报价、合同、发票、报销凭证，待办、到期、逾期、服务及备份状态提醒。

### 验收与交接

- [ ] 覆盖转交后权限变化、非法路径、超限、写入中断、孤立文件处理、重复调度及撤权。
- [ ] 核对授权下载摘要，未接入备份时显示未知，关联单据不可见时同步收回提醒。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-018.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　说明怎样让文件和数据库快照一一对应。

## ERP-019

**全系统测试** · [工单 #19](https://github.com/mengda534-oss/-ERP/issues/19) · 分支 `erp-019` → `main`

用虚拟数据验证从组织到毛利的完整经营流程、权限隔离和并发行为。

- 前置任务为 [ERP-018](#erp-018)。对应[用户故事](REQUIREMENTS.md) 1-45,50-54。
- 设计参考 [测试](design/TESTING.md) · [业务](design/BUSINESS.md) · [权限](design/SECURITY.md)。
- **开发与数据**　建立可重复清空的独立测试数据集、基准结果和回归报告。记录版本、规模、时长、资源与锁等待。
- **接口**　通过公开 API 和浏览器验收，检查错误状态、修订号和幂等重试。 路径前缀为 `/api/v1`。
- **页面**　按管理员、员工、经理、财务切换场景，覆盖桌面和手机及表格往返。

### 验收与交接

- [ ] 自动跑完整业务链、双连接竞态、失败回滚、越权及附件摘要，核对手算结果和审计。
- [ ] 记录 10 并发常用页面及写入 P95、错误率、应用常态内存和报表延迟，列出与目标机差异及待复测项。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-019.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　从一次失败追踪到具体请求编号及回归用例。

## ERP-020

**部署与最终验收** · [工单 #20](https://github.com/mengda534-oss/-ERP/issues/20) · 分支 `erp-020` → `main`

在 Windows 公司内网交付可启动、可恢复、可观测的 ERP。

- 前置任务为 [ERP-019](#erp-019)。对应[用户故事](REQUIREMENTS.md) 36,38,46-53。
- 设计参考 [部署](design/DEPLOYMENT.md) · [测试](design/TESTING.md) · [权限](design/SECURITY.md)。
- **开发与数据**　固定构建版本，交付 Compose、Caddy、本地卷、版本升级、备份与恢复脚本及回退手册。先核实目标资源和证书。
- **接口**　检查 /health、/ready、前端路由回退、服务状态与最近一次成功备份。 路径前缀为 `/api/v1`。
- **页面**　电脑和手机 HTTPS 访问，查看状态、异常提醒和手动备份结果。

### 验收与交接

- [ ] 冷启动验证无人登录可用，断外网访问。每日自动备份保留 30 天，手动导出后在隔离空目录恢复数据库及附件并核对摘要。
- [ ] 复测 10 并发 P95 ≤ 2 秒和应用常态内存 ≤ 500 MB，记录负载与分项资源。目标机缺测时保留待验项。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-020.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　演练备份失败告警和恢复后首次业务查询。
