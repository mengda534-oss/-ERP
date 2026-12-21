# 伍德项目成本管理系统

面向软件定制、开发服务和系统集成团队的内网应用。项目经理从客户和基础合同立项，按月编制收入与成本预算、确认决算、解释毛利差异。总经理查看预警并确认处理。详见[产品修改方案](docs/产品修改方案.md)。

已交付 Vue 3 设计系统、FastAPI 健康与就绪检查、PostgreSQL 空库基线。启动前端后打开[经营演示](http://127.0.0.1:5173/demo)，依次确认 1 月预算和增补决算，再切到 2 月确认预算和超支决算，到总经理工作台确认预警。演示使用虚拟数据，刷新即重置。正式身份、业务存储和自动归集按任务卡实施。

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

## 验收和协作

按[测试命令](docs/design/TESTING.md) 运行后端、前端及浏览器检查。使用独立任务分支，PR 目标为 `main`。当前可用功能见已合并代码，后续接口和数据模型见[开发任务卡](docs/TASKS.md)。仓库只提交可公开的代码、文档、配置示例和虚拟数据。
