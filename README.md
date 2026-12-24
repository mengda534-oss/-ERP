# 伍德项目成本管理系统

面向软件定制、开发服务和系统集成团队的内网应用。项目经理从客户和基础合同立项，按月编制收入与成本预算、确认决算、解释毛利差异。总经理查看预警并确认处理。详见[产品修改方案](docs/产品修改方案.md)。

已交付 Vue 3 设计系统、FastAPI 健康与就绪检查、PostgreSQL 基线、账号认证、授权、审计、组织员工与客户合同管理。启动前端后打开[经营演示](http://127.0.0.1:5173/demo)，依次确认 1 月预算和增补决算，再切到 2 月确认预算和超支决算，到总经理工作台确认预警。演示使用虚拟数据，刷新即重置。正式账号通过[登录页](http://127.0.0.1:5173/login)进入，业务存储和自动归集按任务卡实施。

[工作入口](ERP-START.md) · [需求](docs/REQUIREMENTS.md) · [架构](docs/ARCHITECTURE.md) · [20 阶段路线](docs/ROADMAP.md) · [中文学习笔记](docs/learning/ERP-001.md)

## 本地启动

基线环境为 Python 3.10、uv 0.11.11、Node.js 24、npm 11。两个终端都从仓库根目录开始。使用已有 Python 环境和 E 盘缓存的 Windows 开发机，先在两个终端执行[环境设置](docs/START-HERE.md#开发环境)。uv 默认在项目目录创建虚拟环境，指定外部环境时使用 UV_PROJECT_ENVIRONMENT。

首次使用时复制 [.env.example](.env.example) 为根目录 .env，将两组密码占位符分别替换为不同的随机字母数字串，同步替换 URL 中的对应值。使用 Docker Compose v2 启动 PostgreSQL 17.12。已有独立 PostgreSQL 实例时可按示例配置连接并跳过 Compose 命令。参见 [ERP-002 学习笔记](docs/learning/ERP-002.md) 中的重启、测试和销毁测试卷步骤。

~~~sh
docker compose -p erp up -d --wait db db-test
cd backend
uv sync --locked
uv run --locked alembic current
uv run --locked alembic heads
uv run --locked alembic upgrade head
uv run --locked alembic current --check-heads
uv run --locked python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

前端终端执行以下命令。

~~~sh
cd frontend
npm ci
npm run dev
~~~

打开[状态页](http://127.0.0.1:5173/)，点击「重新检查」，应显示「运行正常 · ok」。停止后端再检查，页面显示「连接失败」。重启后端，在原页面点「重试」。开发环境可打开 [Swagger UI](http://127.0.0.1:8000/docs) 和 [OpenAPI JSON](http://127.0.0.1:8000/openapi.json)。

打开[就绪检查](http://127.0.0.1:8000/api/v1/ready) 确认数据库可用且版本匹配。修改 `API_PROXY_TARGET` 时同步修改 Uvicorn 的 `--port` 并重启两个服务。`APP_ENV=production` 关闭调试文档。

## 首位管理员与登录

升级后在 backend 的交互终端执行一次 `uv run --locked python -m app.modules.auth.bootstrap`。输入账号和两遍临时密码（12～128 个字符）。已有账号时命令会拒绝初始化。打开[我的账号](http://127.0.0.1:5173/account)，登录后输入临时密码和两遍新密码。改密后其余设备需重新登录，当前设备可刷新恢复身份或点击右上角退出。

开发地址默认使用 127.0.0.1。更换访问地址时将根 .env 的 WEB_ORIGIN 设为浏览器实际来源，包含协议及非默认端口，去掉末尾斜线。生产环境使用 HTTPS 和 APP_ENV=production。详见[认证学习笔记](docs/learning/ERP-004.md)。

## 授权与审计

按上文升级至 0006。已有首位管理员可直接登录。打开「账号授权」为已有账号勾选多个角色，选择操作原因并保存。「角色权限」调整整个岗位的能力，技术管理员按需追加业务角色。「审计记录」按操作类型、操作者编号和对象编号筛选，点详情核对前后值及请求编号。在「组织员工」先建公司、分支（可选）、部门和岗位，再新增员工，选择创建账号或绑定已有账号。通过编辑任职调整部门、岗位和上级。已关联的账号可确认停用或重置临时密码。

[完整权限矩阵](docs/design/SECURITY.md#默认权限矩阵) · [授权实操](docs/learning/ERP-005.md) · [组织员工实操](docs/learning/ERP-006.md) · [客户签约实操](docs/learning/ERP-007.md) · [项目立项实操](docs/learning/ERP-008.md)

在「组织员工」新增部门或岗位时，可点选常用名称或切换到「自定义」。岗位角色单独选择，保存后就能在员工任职中选用。

用总经理或已绑定员工的项目经理账号打开「客户合同」，新增客户后选择「查看客户」，可直接签约、维护联系人、修订合同、交接负责人。税率直接选择 6% 等常用值，选择「自定义」后按百分数填写，例如 2.5 表示 2.5%。

新增员工和签订合同时，保存后自动显示工号（001 起）和合同号（HT-0001 起）。录入已有资料时，可切换至「使用已有工号」或「使用已有合同号」。列表按编号升序排列。

## 验收和协作

按[测试命令](docs/design/TESTING.md) 运行后端、前端及浏览器检查。使用独立任务分支，PR 目标为 `main`。当前可用功能见已合并代码，后续接口和数据模型见[开发任务卡](docs/TASKS.md)。仓库只提交可公开的代码、文档、配置示例和虚拟数据。

## 项目立项与管理

项目经理从「客户合同 → 查看客户 → 从合同立项」进入，也可在 /projects 搜索可见合同。核对客户和版本，选择类型、周期、经理、成员、模板，填写计划工时。系统生成 XM-0001 起的项目号并进入待编预算。在概览中维护阶段、里程碑、成员及交接，展开历史查看各版。系统管理员可新增阶段模板。毛利警戒线暂用 20%，具备对应权限者可覆盖。正式预算比较前需共同签认 Q01。[立项操作与测试](docs/learning/ERP-008.md)
