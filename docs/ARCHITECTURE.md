# 系统架构

[产品需求](REQUIREMENTS.md) · [架构决策](adr/001-platform.md) · [任务分工](TASKS.md)

ERP-001 的可运行边界是浏览器、Vite、FastAPI 及自动化检查。下图为部署目标，数据库从 ERP-002 开始，业务按模块逐步加入，现场部署在 ERP-020 验收。

~~~mermaid
flowchart LR
    Client[电脑与手机] -->|内网 HTTPS| Caddy
    Caddy -->|页面| Vue[本地 Vue 构建产物]
    Caddy -->|/api/v1| API[Uvicorn 与 FastAPI]
    API --> Identity[会话与数据范围]
    Identity --> Service[业务模块与审计]
    Service -->|同步 Session| PG[(PostgreSQL)]
    Service --> Files[本地附件]
    PG --> Backup[一致备份]
    Files --> Backup
~~~

## 模块和调用方向

| 责任 | 边界和入口 |
| --- | --- |
| [前端](design/FRONTEND.md) | Vue Router 解析地址，Pinia 保存共享身份，页面通过 Axios 调用相对路径。Element Plus 提供控件。 |
| [后端](design/BACKEND.md) | app/main.py 组装 FastAPI，core 负责设置和横切能力，modules 下按业务放路由、模型和服务。 |
| [身份](design/SECURITY.md) | 认证确认操作者，能力判断动作，范围过滤对象，状态与版本决定能否提交。 |
| [业务](design/BUSINESS.md) | 组织提供员工范围，商务拥有合同，项目拥有交付，工时与支出提供已审批事实，财务拥有余额，报表只读投影。 |
| [持久化](design/DATABASE.md) | SQLAlchemy 2 同步会话、psycopg 3、PostgreSQL 和单条 Alembic 版本链。每个写用例只有一个提交点。 |
| [运行](design/DEPLOYMENT.md) | Compose 管理服务、版本升级和持久卷，Caddy 提供同源入口。 |
| [验证](design/TESTING.md) | Pytest 验证接口及事务，Vitest 验证组件，Playwright 验证浏览器可见结果。 |

## 从签约到报表

销售在可见客户下把商机标记为赢单，合同服务锁定付款计划并核对币种与合计。项目服务通过合同服务读取建项资格和必要摘要。跨部门协作者按周填报，审批服务校验当前关系、修订号和非本人条件，核准与审计在同一事务提交。报表按授权项目分别汇总已核准日工时、终审支出和收入，再按项目合并。对一条报表明细可追溯来源单据和采用的规则版本。

域间调用经服务公开方法传递，写操作共享调用方的工作单元。数据库约束负责唯一性和关联完整性，服务处理跨行规则。金额、费率、工时以十进制字符串传输，时刻存 UTC 并按 Asia/Shanghai 展示，工作日保持本地日期。
