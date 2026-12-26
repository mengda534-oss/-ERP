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
- [ ] 开发模式与构建预览均经同源代理，停服提示失败，恢复后再次读取 JSON。核对初版 54 条故事和任务编号。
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

- 前置任务为 [ERP-004](#erp-004)。对应[用户故事](REQUIREMENTS.md) 4,5,6,7,8,24,42,43,62,63,66。
- 设计参考 [权限](design/SECURITY.md) · [数据库](design/DATABASE.md) · [业务](design/BUSINESS.md)。
- **开发与数据**　建立角色、能力、账号授权和 audit_events，统一权限依赖、范围查询与业务同事务审计。预置员工、项目经理、总经理、财务、系统管理员，拆分预算确认、决算更正、预警知悉、费率和警戒线配置能力。员工层级和项目成员关系由后续模块接入。
- **接口**　GET /auth/me 返回能力，GET /audit-events 仅管理员可查，PUT /accounts/{id}/roles 校验最后一位管理员。 路径前缀为 `/api/v1`。
- **页面**　角色配置、权限菜单和审计列表，展示对象、时间、操作者及脱敏摘要。

### 验收与交接

- [ ] 使用虚拟关系验证自己、同部门、上下级、跨部门成员及管理员的范围，验证项目经理仅操作负责项目、总经理可跨项目确认预警、费率需独立授权。撤权后列表和详情即时生效。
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

**客户及基础合同管理** · [工单 #7](https://github.com/mengda534-oss/-ERP/issues/7) · 分支 `erp-007` → `main`

从客户资料直接签约，为立项提供金额依据。

- 前置任务为 [ERP-006](#erp-006)。对应[用户故事](REQUIREMENTS.md) 5,6,9,12,29,42,44,45。
- 设计参考 [业务](design/BUSINESS.md) · [数据库](design/DATABASE.md) · [规则与签认](产品修改方案.md) · [测试](design/TESTING.md)。
- **开发与数据**　customers、contacts、contracts 继承负责人范围，合同号唯一，保留客户、有效期、币种、含税金额、税额和修订历史。按 Q01 确认比较口径。
- **接口**　GET/POST /customers、/contracts，PATCH /contracts/{id}。路径前缀为 /api/v1。
- **页面**　客户、联系人、基础合同与交接记录。

### 验收与交接

- [x] 无需商机即可签约，拒绝重复合同号、无效日期和越权客户。
- [x] 检查税额勾稽、并发修改冲突、人员转交和审计。
- [x] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-007.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　用 1060 元含税合同核对 6% 税额。

## ERP-008

**项目立项与项目管理** · [工单 #8](https://github.com/mengda534-oss/-ERP/issues/8) · 分支 `erp-008` → `main`

已交付从可见合同立项、指定项目经理和成员及阶段交接。[ERP-008 操作与复现](learning/ERP-008.md)

- 前置任务为 [ERP-007](#erp-007)。对应[用户故事](REQUIREMENTS.md) 7,13,14,15,16,44,45,55,61。
- 设计参考 [业务](design/BUSINESS.md) · [数据库](design/DATABASE.md) · [规则与签认](产品修改方案.md) · [测试](design/TESTING.md)。
- **开发与数据**　projects、project_members、stage_templates、milestones、handovers。生成编号，保存类型、周期、计划工时和警戒线。复制阶段模板，立项进入待编预算。
- **接口**　GET/POST /projects、GET/PATCH /projects/{id}、POST /projects/{id}/handover。路径前缀为 /api/v1。
- **页面**　列表、立项、项目概览、成员及交接，链接已交付的项目操作。

### 验收与交接

- [x] 拒绝客户合同错配、逆序日期和无资格负责人，验证跨年项目。
- [x] 交接仅转移未完成任务，成员撤权即时生效，历史责任可查。
- [x] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-008.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　给跨部门项目设计一次交接。

## ERP-009

**项目预算与月度分摊** · [工单 #9](https://github.com/mengda534-oss/-ERP/issues/9) · 分支 `erp-009` → `main`

在十二个月矩阵中编制项目收入、成本和预计毛利。

已交付年度预算矩阵、整数分均摊、自动存稿、初始及调整版本与月度基准冻结。[ERP-009 操作与复现](learning/ERP-009.md)

- 前置任务为 [ERP-008](#erp-008)。对应[用户故事](REQUIREMENTS.md) 29,32,42,55,56,57,63。
- 设计参考 [业务](design/BUSINESS.md) · [数据库](design/DATABASE.md) · [规则与签认](产品修改方案.md) · [测试](design/TESTING.md)。
- **开发与数据**　project_budgets、budget_versions、budget_lines、monthly_baselines。按项目年月及科目记录，冻结初始与月度基准，调整另存版本、原因、人和时间。确认 Q01～Q03。Q01 待业务与财务签认，按合同版本和币种匹配口径。项目 threshold 按百分数存储。
- **接口**　GET/POST /projects/{id}/budgets、PATCH /budgets/{id}、POST /budgets/{id}/confirm，指定年月与修订号。路径前缀为 /api/v1。
- **页面**　固定表头和科目，软硬件收入及六类成本、键盘、Excel 粘贴、批填、均摊、自动存稿、历史、合同差额和低毛利提示。

### 验收与交接

- [x] 月收入 10 万、成本 7 万，全年毛利 36 万、毛利率 30%。跨年仅九个月可填，分摊尾差合计准确。
- [x] 双连接确认仅一个有效基准，旧草稿无法覆盖已确认月，调整可追溯。
- [x] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-009.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　把 100 元分到三个月并解释余分。

## ERP-010

**月度决算与收入成本录入** · [工单 #10](https://github.com/mengda534-oss/-ERP/issues/10) · 分支 `erp-010` → `main`

锁定本月预算依据，独立核对实际收入成本并说明差异。

已交付人工收入成本来源、预算基准绑定、草稿保存与确认、授权更正版本、有效累计和历史追溯。[ERP-010 操作与复现](learning/ERP-010.md)

- 前置任务为 [ERP-009](#erp-009)。对应[用户故事](REQUIREMENTS.md) 29,32,42,43,57,58,59,66。
- 设计参考 [业务](design/BUSINESS.md) · [数据库](design/DATABASE.md) · [规则与签认](产品修改方案.md) · [测试](design/TESTING.md)。
- **开发与数据**　project_income_records、project_cost_records、monthly_settlements、settlement_lines。先支持人工来源，保留凭据标识和原因。确认 Q01～Q05，绑定预算快照，授权更正生成新版本。
- **接口**　GET/POST /projects/{id}/settlements、PATCH /settlements/{id}、POST /settlements/{id}/confirm、/settlements/{id}/correct。路径前缀为 /api/v1。
- **页面**　按月带出预算，展示实际、差异、原因、来源、保存与确认、更正历史。

### 验收与交接

- [x] 预算收入 10 万、成本 6 万，增补后收入 15 万，实际毛利 9 万，原预算可查。
- [x] 缺预算拒绝确认，重试不重复，已确认禁止覆盖，更正后按有效版本累计。
- [x] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-010.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　说明开票 30 万为何不能代替当月收入。

## ERP-011

**预决算对比与毛利分析** · [工单 #11](https://github.com/mengda534-oss/-ERP/issues/11) · 分支 `erp-011` → `main`

定位月度和累计经营差异并追溯到来源。

- 前置任务为 [ERP-010](#erp-010)。对应[用户故事](REQUIREMENTS.md) 32,34,35,58,60。
- 设计参考 [业务](design/BUSINESS.md) · [数据库](design/DATABASE.md) · [规则与签认](产品修改方案.md) · [测试](design/TESTING.md)。
- **开发与数据**　分别聚合预算基准和有效决算，按项目、年月、科目、软件、硬件和公共成本汇总。毛利率用合计重算。
- **接口**　GET /projects/{id}/variance、/projects/{id}/variance/details。路径前缀为 /api/v1。
- **页面**　月度对比、年及全周期汇总、收入成本与毛利率趋势、成本构成、原始与最新版本、差异明细。

### 验收与交接

- [ ] 增补毛利增加 5 万、毛利率增加 20 个百分点。混合项目整体 31.67%，零收入毛利率显示 —。
- [ ] 验证跨年、未决算与零值区分、多来源防重复、下钻撤权及更正重算。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-011.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　复算一季度收入成本各增 3 万的案例。

## ERP-012

**角色工作台、引导与经营预警** · [工单 #12](https://github.com/mengda534-oss/-ERP/issues/12) · 分支 `erp-012` → `main`

让项目经理按待办完成月初预算和月底决算，总经理跟进风险。

- 前置任务为 [ERP-011](#erp-011)。对应[用户故事](REQUIREMENTS.md) 32,36,42,45,61,62,63。
- 设计参考 [业务](design/BUSINESS.md) · [数据库](design/DATABASE.md) · [规则与签认](产品修改方案.md) · [测试](design/TESTING.md)。
- **开发与数据**　warning_rules、project_warnings、user_tasks。补建已有项目待办，立项、月初、月底、逾期和确认事件联动，项目覆盖公司阈值，保留规则历史。
- **接口**　GET /dashboard、PATCH /warning-rules/{id}、POST /warnings/{id}/explain、/warnings/{id}/acknowledge。路径前缀为 /api/v1。
- **页面**　两种工作台，进度、缺项定位、可重开引导，展示当月与累计、负责人说明及知悉历史。

### 验收与交接

- [ ] 10 万收入、9 万成本触发 20% 线下预警。等值不触发低毛利，亏损、仅投入、超支及收入不足分别核对。
- [ ] 同项目年月版本规则去重，重复知悉结果一致。两角色独立浏览器完成八号场景。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-012.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　设计月初任务重复执行的验证。

## ERP-013

**工时与人力成本** · [工单 #13](https://github.com/mengda534-oss/-ERP/issues/13) · 分支 `erp-013` → `main`

从核准工时自动归集项目人力成本。

- 前置任务为 [ERP-012](#erp-012)。对应[用户故事](REQUIREMENTS.md) 16,17,18,19,24,25,30,33,42,43,66。
- 设计参考 [业务](design/BUSINESS.md) · [数据库](design/DATABASE.md) · [规则与签认](产品修改方案.md) · [测试](design/TESTING.md)。
- **开发与数据**　timesheets、修订、日明细、决定及 cost_rates。按工作日匹配岗位有效费率并快照，核准入账，退回重提保留历史，已锁月份提示更正。
- **接口**　POST /timesheets、/timesheets/{id}/review，GET /timesheets/monthly，POST /cost-rates。路径前缀为 /api/v1。
- **页面**　周表、审批、月汇总、费率及缺失清单、来源下钻。

### 验收与交接

- [ ] 跨月按日归属，拒绝自批、重复决定及并发超 24 小时。缺费率待处理，禁止按零入账。
- [ ] 核对 26600 元案例、手工来源去重、历史快照和费率可见范围。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-013.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　模拟两项目争用一天工时额度。

## ERP-014

**采购与费用管理** · [工单 #14](https://github.com/mengda534-oss/-ERP/issues/14) · 分支 `erp-014` → `main`

审批采购、外包、差旅和报销，自动归集直接成本。

- 前置任务为 [ERP-013](#erp-013)。对应[用户故事](REQUIREMENTS.md) 20,21,22,23,24,25,31,33,42,43,66。
- 设计参考 [业务](design/BUSINESS.md) · [数据库](design/DATABASE.md) · [规则与签认](产品修改方案.md) · [测试](design/TESTING.md)。
- **开发与数据**　purchases、expenses、categories、approval_policies 及审批版本。快照门槛、币种与路径，终审确认后按月份和比例分摊，公共支出单列。
- **接口**　GET/POST /purchases、/expenses，POST /purchases/{id}/review、/expenses/{id}/review。路径前缀为 /api/v1。
- **页面**　申请、审批、超额复核、退回重提、分摊明细、作废更正。

### 验收与交接

- [ ] 覆盖门槛上下与等值、本人禁批、转交、并发决定和审计回滚。
- [ ] 跨项目分摊合计守恒，同源重试仅一次，跨月更正可追踪，公共支出独立。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-014.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　核对一笔采购分给两个项目的尾差。

## ERP-015

**项目变更、最终决算与归档** · [工单 #15](https://github.com/mengda534-oss/-ERP/issues/15) · 分支 `erp-015` → `main`

从增减项追踪预算调整，结清各月后归档。

- 前置任务为 [ERP-014](#erp-014)。对应[用户故事](REQUIREMENTS.md) 32,42,43,54,57,59,64,65。
- 设计参考 [业务](design/BUSINESS.md) · [数据库](design/DATABASE.md) · [规则与签认](产品修改方案.md) · [测试](design/TESTING.md)。
- **开发与数据**　project_changes、final_settlements，记录前后金额、影响月份、依据、人员与时间，确认变更提醒调整后续预算。冻结最终报告。
- **接口**　POST /projects/{id}/changes、/changes/{id}/confirm、/projects/{id}/final-settlements、/projects/{id}/archive。路径前缀为 /api/v1。
- **页面**　变更、延期、月度缺项检查、初始与最新预算及最终决算三列对照、归档查询。

### 验收与交接

- [ ] 原收入 1 亿、成本 9000 万，最终 9000 万和 7500 万，毛利增加 500 万。
- [ ] 存在未决算月或待更正来源阻止归档，重复确认幂等，归档只读且全部版本可查。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-015.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　解释减项后毛利增加的原因。

## ERP-016

**综合经营分析与管理报表** · [工单 #16](https://github.com/mengda534-oss/-ERP/issues/16) · 分支 `erp-016` → `main`

按授权查看经营趋势和待办，支持从汇总下钻到来源。

- 前置任务为 [ERP-015](#erp-015)。对应[用户故事](REQUIREMENTS.md) 19,32,34,35,36,60,62,65。
- 设计参考 [前端](design/FRONTEND.md) · [业务](design/BUSINESS.md) · [测试](design/TESTING.md)。
- **开发与数据**　各事实表先按期间、部门、负责人、币种聚合，再关联报表投影。接入 ECharts 并复用工作台。
- **接口**　GET /reports/{name} 和 /reports/{name}/details，共用范围和筛选参数。 路径前缀为 `/api/v1`。
- **页面**　工作台、合同、进度、工时、采购、费用、预决算、项目变更、最终毛利和预警报表，图表提供等价表格。

### 验收与交接

- [ ] 多笔收入与多笔支出联合查询防重复，核对汇总、明细、分页和空结果。
- [ ] 浏览器切换经理和员工、筛选与刷新，验证授权总数及无权限下钻。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-016.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　演示多对多连接导致重复计价的原因。

## ERP-017

**Excel 导入导出** · [工单 #17](https://github.com/mengda534-oss/-ERP/issues/17) · 分支 `erp-017` → `main`

提供员工、客户、合同、项目、采购、费用、年度预算和月度决算的标准模板与数据交换。

- 前置任务为 [ERP-016](#erp-016)。对应[用户故事](REQUIREMENTS.md) 39,40,41,42,53,56,58。
- 设计参考 [业务](design/BUSINESS.md) · [权限](design/SECURITY.md) · [测试](design/TESTING.md)。
- **开发与数据**　记录模板版本、批次、行标识、结果和错误，复用各业务校验及权限。预检与提交分开，成功行可幂等重试。
- **接口**　GET /templates/{resource}、POST /imports/preview、/imports/{id}/commit、GET /exports/{resource}。 路径前缀为 `/api/v1`。
- **页面**　模板下载、上传预检、行列错误、修正重试和授权导出。

### 验收与交接

- [ ] 锁定期间、跨年科目、有效行、重复行、错误引用、空值、格式错误、公式文本及提交前权限变化均有断言。
- [ ] 用虚拟表格往返验证精度、日期、授权列与审计，失败重试避免重复入账。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-017.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　设计一份三行混合错误的导入样例。

## ERP-018

**附件与通知完善** · [工单 #18](https://github.com/mengda534-oss/-ERP/issues/18) · 分支 `erp-018` → `main`

按来源权限访问本地附件并接收业务及运行提醒。

- 前置任务为 [ERP-017](#erp-017)。对应[用户故事](REQUIREMENTS.md) 36,37,38,45,47,61,62。
- 设计参考 [权限](design/SECURITY.md) · [部署](design/DEPLOYMENT.md) · [测试](design/TESTING.md)。
- **开发与数据**　附件元数据、内容摘要、存储键、复用工作台待办，提醒事件和已读记录分开。生成备份清单接口，运行状态从部署模块读取。
- **接口**　POST /attachments、GET /attachments/{id}/content、GET /notifications 和 POST /notifications/{id}/read。 路径前缀为 `/api/v1`。
- **页面**　合同、变更依据、报销凭证，预算决算待办、经营预警、合同到期、服务及备份状态提醒。

### 验收与交接

- [ ] 覆盖转交后权限变化、非法路径、超限、写入中断、孤立文件处理、重复调度及撤权。
- [ ] 核对授权下载摘要，未接入备份时显示未知，关联单据不可见时同步收回提醒。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-018.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　说明怎样让文件和数据库快照一一对应。

## ERP-019

**全流程业务及系统测试** · [工单 #19](https://github.com/mengda534-oss/-ERP/issues/19) · 分支 `erp-019` → `main`

用虚拟数据验证从组织到毛利的完整经营流程、权限隔离和并发行为。

- 前置任务为 [ERP-018](#erp-018)。对应[用户故事](REQUIREMENTS.md) 1-9,12-25,29-45,50-66。
- 设计参考 [测试](design/TESTING.md) · [业务](design/BUSINESS.md) · [权限](design/SECURITY.md)。
- **开发与数据**　建立可重复清空的独立测试数据集、基准结果和回归报告。记录版本、规模、时长、资源与锁等待。
- **接口**　通过公开 API 和浏览器验收，检查错误状态、修订号和幂等重试。 路径前缀为 `/api/v1`。
- **页面**　按管理员、员工、项目经理、总经理、财务切换场景，覆盖桌面和手机及表格往返。

### 验收与交接

- [ ] 按八组案例自动跑立项、分月预算、月决算、增补、预警知悉、自动归集、减项、最终决算与归档、双连接竞态、失败回滚、越权及附件摘要，核对手算结果和审计。
- [ ] 记录 10 并发常用页面及写入 P95、错误率、应用常态内存和报表延迟，列出与目标机差异及待复测项。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-019.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　从一次失败追踪到具体请求编号及回归用例。

## ERP-020

**部署与最终验收** · [工单 #20](https://github.com/mengda534-oss/-ERP/issues/20) · 分支 `erp-020` → `main`

在 Windows 公司内网交付可启动、可恢复、可观测的伍德项目成本管理系统。

- 前置任务为 [ERP-019](#erp-019)。对应[用户故事](REQUIREMENTS.md) 36,38,46-53,65。
- 设计参考 [部署](design/DEPLOYMENT.md) · [测试](design/TESTING.md) · [权限](design/SECURITY.md)。
- **开发与数据**　固定构建版本，交付 Compose、Caddy、本地卷、版本升级、备份与恢复脚本及回退手册。先核实目标资源和证书。
- **接口**　检查 /health、/ready、前端路由回退、服务状态与最近一次成功备份。 路径前缀为 `/api/v1`。
- **页面**　电脑和手机 HTTPS 访问，查看状态、异常提醒和手动备份结果。

### 验收与交接

- [ ] 复演增补、超支预警、最终决算与恢复后版本追溯。冷启动验证无人登录可用，断外网访问。每日自动备份保留 30 天，手动导出后在隔离空目录恢复数据库及附件并核对摘要。
- [ ] 复测 10 并发 P95 ≤ 2 秒和应用常态内存 ≤ 500 MB，记录负载与分项资源。目标机缺测时保留待验项。
- [ ] 提交本卡自动化测试和中文笔记 `docs/learning/ERP-020.md`。在 PR 记录复现步骤、结果、待决事项及后续接口，检查通过后合入 main。

**动手练习**　演练备份失败告警和恢复后首次业务查询。
