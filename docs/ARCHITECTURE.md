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
| [业务](design/BUSINESS.md) | 组织提供员工范围，客户合同支撑立项，项目关联预算、收入、成本、决算及变更，报表只读有效版本。 |
| [持久化](design/DATABASE.md) | SQLAlchemy 2 同步会话、psycopg 3、PostgreSQL 和单条 Alembic 版本链。每个写用例只有一个提交点。 |
| [运行](design/DEPLOYMENT.md) | Compose 管理服务、版本升级和持久卷，Caddy 提供同源入口。 |
| [验证](design/TESTING.md) | Pytest 验证接口及事务，Vitest 验证组件，Playwright 验证浏览器可见结果。 |

## 已接入的身份链路

浏览器通过同源代理访问 /api/v1/auth。Pinia 经 /me 恢复身份，FastAPI 的 current_account 依赖从 PostgreSQL 复核会话和首次改密状态，授权复用同一请求 Session。模块路径为 backend/app/modules/auth。初始化使用本机命令，身份表来自 Alembic 0002。[流程及调试](learning/ERP-004.md)

## 项目经营数据流

客户与基础合同 → 项目立项 → 初始及调整预算 → 月度确认基准 → 独立月决算 → 差异分析与预警 → 最终决算和归档。项目变更触发后续预算调整任务。每个环节的状态、权限及设计入口见[专题索引](产品修改方案.md)。

ERP-009～012 先用人工确认的收入和成本来源完成闭环。013～014 将核准工时与有效费率、已确认采购及费用接到同一来源明细。决算引用来源快照，变更已锁期间须授权更正。确认事务同时写审计、预警及角色任务，月初月底调度补齐到期任务。016 复用 011 的汇总服务，018 扩展站内通知。

域间调用经服务公开方法传递，写操作共享调用方的工作单元。数据库约束负责唯一性和关联完整性，服务处理跨行规则。金额、费率、工时以十进制字符串传输，时刻存 UTC 并按 Asia/Shanghai 展示，工作日保持本地日期。

## ERP-005 授权边界

Vue 路由元数据和按钮读取 Pinia 身份。API 的 modules/access/router.py 复用 current_account，service.py 读取当前授权并记录审计，scope.py 将关系转换为 SQL 条件。0003 迁移安装岗位字典。ERP-006 提供部门与汇报关系，ERP-008 提供负责人和成员关系。统计、报表和导出从同一受限查询派生。[完整流程](learning/ERP-005.md)
