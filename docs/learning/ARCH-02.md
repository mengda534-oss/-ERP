# ARCH 02 · 在浏览器里检查 ERP 服务状态

[任务卡](../TASKS.md#arch-02) · [接口设计](../design/BACKEND.md#路由清单) · [开发代理](../design/DEPLOYMENT.md#两条访问路径)

打开 ERP 时，即使页面能加载，API 进程也可能已经停止。这一页让操作员主动检查连接，看到失败后可以原地重试。健康检查只回答「API 进程能否响应」。数据库能否接受查询、迁移版本是否正确，留给 ARCH 03 的 `/api/v1/ready`。

## 从干净检出启动

使用 Python 3.10、uv 0.11.11、Node.js 24 和 npm 11。以下终端均从含有 `app.py` 的仓库根目录开始。后端使用 [uv.lock](../../backend/uv.lock)，前端使用 [package-lock.json](../../frontend/package-lock.json)。

本工作区的 Windows 开发机使用 E 盘。每个 PowerShell 终端先执行以下设置，路径按已有环境调整。uv 在目标路径缺失时会创建环境，首次创建请遵循工作区约定。其他机器按本机约定选择环境与缓存目录。

~~~powershell
$env:UV_PYTHON = 'E:/Project/Python/Python310/python.exe'
$env:UV_PROJECT_ENVIRONMENT = 'E:/Project/Python/erp-v2-py310'
$env:UV_CACHE_DIR = 'E:/Project/ERP-Tools/uv-cache'
$env:npm_config_cache = 'E:/Project/ERP-Tools/npm-cache'
$env:PLAYWRIGHT_BROWSERS_PATH = 'E:/Project/ERP-Tools/playwright'
~~~

终端一在后端目录启动 Uvicorn。

~~~sh
cd backend
uv sync --locked
uv run --locked python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

打开 [健康接口](http://127.0.0.1:8000/api/v1/health) 查看 200 和 `{"status":"ok"}`。在 [Swagger UI](http://127.0.0.1:8000/docs) 展开 GET 请求，点击 Try it out 和 Execute，核对响应及 [OpenAPI 契约](http://127.0.0.1:8000/openapi.json)。

终端二在前端目录启动 Vite。

~~~sh
cd frontend
npm ci
npm run dev
~~~

打开 [服务状态页](http://127.0.0.1:5173/)，在浏览器网络面板筛选 health。点「重新检查」，确认请求地址是 `http://127.0.0.1:5173/api/v1/health`，页面显示「运行正常 · ok」。在终端一按 Ctrl+C，再点「重新检查」。页面显示「连接失败」并给出重试按钮。重启 Uvicorn，在原页点「重试」，状态应恢复。Vite 在断线时输出代理连接错误，结合终端一的日志排查。

默认值足够启动。需要改配置时将根目录的 [.env.example](../../.env.example) 复制为 `.env`，修改后重启对应进程。后端的 [Settings](../../backend/app/core/config.py) 读取 `APP_ENV`，默认为 development，production 关闭调试文档。Vite 服务端读取 `API_PROXY_TARGET`，默认指向 `http://127.0.0.1:8000`。换后端端口时同步修改该值和 Uvicorn 的 `--port`。前端端口可用 `npm run dev -- --port 5174` 调整。

## 沿着一次请求读代码

~~~text
浏览器 127.0.0.1:5173
  → Vue Router 的 / → HealthView → getHealth() → Axios
  → GET /api/v1/health → Vite 代理，保留完整路径
  → 127.0.0.1:8000 → Uvicorn → FastAPI → Health(status="ok")
  ← 200 JSON ← Vite ← Axios ← Vue 更新状态文字和按钮
~~~

1. 从 [HealthView.vue](../../frontend/src/views/HealthView.vue) 开始。首次挂载和按钮点击调用同一个函数。检查时清掉旧状态，按钮进入加载态。请求完成后 Vue 根据响应重新渲染。状态只用于这一页，保存在组件里。Pinia 已在入口注册，留给跨页共享的数据。
2. 跟进 [client.ts](../../frontend/src/api/client.ts) 和 [health.ts](../../frontend/src/api/health.ts)。Axios 把 `/api/v1` 与 `/health` 拼起来，超时为 5 秒。TypeScript 类型仅在编译时生效，运行时还要检查 status，防止把误返回的 HTML 当作成功。服务返回错误编号时，页面显示编号供查日志。
3. 查看 [vite.config.ts](../../frontend/vite.config.ts) 和 [main.py](../../backend/app/main.py)。浏览器只连接 5173，Vite 在服务端转发到 8000。Uvicorn 加载应用，FastAPI 找到路由，用 Pydantic 限制输出字段并生成契约。这个函数无需打开 SQLite 连接。后端从 backend 启动，Python 在这里导入 app 包。旧版从仓库根目录导入 app.py。

## 复现验收

先停止手动启动的两个进程。旧版在仓库根目录运行 `python -m unittest -v`，使用临时 SQLite 数据库。前端在已运行 npm ci 的 frontend 目录执行以下命令。

~~~sh
npm run lint
npm run typecheck
npm run test:unit
npm run build
~~~

后端在 backend 目录执行以下命令。Linux CI 安装浏览器时另加 `--with-deps`。

~~~sh
uv run --locked ruff check . ../tests/e2e
uv run --locked ruff format --check . ../tests/e2e
uv run --locked python -m pytest
uv run --locked python -m playwright install --only-shell chromium
uv run --locked python -m pytest ../tests/e2e -v
~~~

[浏览器测试](../../tests/e2e/test_health.py) 独占 5173 和 8000，分别用 Vite 开发模式和 preview 加载构建产物，检查真实 JSON、停服提示和恢复。开发模式调试源代码，preview 用于核对 dist。前端改动后先重新构建再测 preview。

## 自己动手

合上笔记，画出 5173 到 8000 的请求和返回路径，标出哪一端选择代理目标。在练习分支给 Health 增加 `service` 字段，先在 /docs 确认字段，再同步 TypeScript 类型和页面。更新断言并重跑测试。完成后想一想，为什么只改 TypeScript 接口，网络面板里的 JSON 仍是原样？

## 面试问答

**问 1：为什么把请求地址写成相对路径？**

浏览器根据页面的协议、主机和端口决定同源。相对路径让它向页面所在的站点请求，开发时由 Vite 选择后端地址。部署时可以由同一站点的 Caddy 接管转发，客户端继续使用同一条路径。

**问 2：Pytest 已验证 200，浏览器测试还能发现什么？**

直接调用 FastAPI 会跳过路由出口、代理和 Vue 渲染。比如删掉代理的 /api 匹配规则，后端测试仍能通过，浏览器却可能收到页面 HTML。Playwright 同时核对地址、响应体和可见文字，还会在恢复服务后再次点击按钮。
