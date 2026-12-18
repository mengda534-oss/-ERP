# 后端设计 · FastAPI 与业务接口

[架构总览](../ARCHITECTURE.md) · [任务索引](../START-HERE.md) · [业务规则](BUSINESS.md) · [数据与事务](DATABASE.md)

这里给出 v2 目标接口和样例，供前后端分任务协作。ARCH 02 先约定健康检查、错误结构与开发代理。各业务任务提交对应的 Pydantic 模型、OpenAPI 路径、前端类型和契约测试。实施中若路径或字段调整，在同一个 PR 更新调用方和文档。

## 目录和调用边界

~~~text
backend/
  pyproject.toml              运行依赖、测试依赖、Ruff、Pytest 设置
  alembic.ini                 迁移设置，连接信息从环境读取
  migrations/versions/        结构演进与约束变更
  app/
    main.py                   应用工厂、路由注册、异常处理和生命周期
    core/
      config.py               Pydantic 配置、可信来源和环境差异
      database.py             SQLAlchemy 引擎、连接池、Session 生命周期
      security.py             密码校验、会话、CSRF
      permissions.py          当前身份、操作资格、可见范围构造
      exceptions.py           领域错误到 HTTP 状态码的映射
    modules/timesheets/
      router.py               HTTP 参数、认证依赖、状态码、响应模型
      schemas.py              提交、重提、审批、详情及汇总结构
      service.py              一次业务操作的权限、事务和状态转换
      models.py               ORM 实体、键、索引和约束
      repository.py           多表范围过滤、锁定查询和月度汇总
    shared/                   审计、金额换算、分页与审批决定记录
  tests/                      模型校验、API、事务、权限和并发测试
~~~

Uvicorn 加载 FastAPI 应用。同步 SQLAlchemy 查询由同步路由或工作线程执行，每个请求使用独立 Session。路由只协调 HTTP 输入输出。一次写用例由服务层控制一个事务，关联查询、锁、写入、审计使用同一 Session。认证依赖若已开启读事务，明确由同一工作单元接管或结束读取后再开写事务，避免嵌套开启顶层事务。请求完成或异常时释放连接。

模型负责持久化，响应模型明确列出允许返回的字段。项目成员查看项目时只返回获授权的商务摘要。复杂聚合和范围过滤进入查询模块，简短查询可留在服务内。模块间通过业务服务或明确的只读查询协作，统一由外层提交。通用金额和日期转换从旧版 `sales.py` 提取到 shared。

## 路由清单

表中路径以 `/api/v1` 为前缀。开发文档为 `/docs`，机器可读契约为 `/openapi.json`。生产环境按访问策略限制调试文档。

| 任务 | 主要请求 | 契约重点 |
| --- | --- | --- |
| ARCH 02 | `GET /health` | 200 与 `{"status":"ok"}`，供代理和应用存活检查。ARCH 03 增加 `GET /ready` 验证数据依赖 |
| ARCH 05 | `POST /auth/login`、`GET /auth/me`、`POST /auth/password`、`POST /auth/logout` | 当前身份、能力、强制改密与 CSRF，首次管理员通过受控本机入口创建 |
| ARCH 06 | `/branches`、`/departments`、`/positions`、`/employees`、`/accounts`、`GET /audit` | 目录范围、账号管理、调岗、汇报链与审计分页 |
| ARCH 07 | `/customers`、`/contacts`、`/opportunities`、`/quotes`、`/contracts`、`/contracts/{id}/payment-milestones` | 客户链归属、报价和合同金额、税率、付款节点约束 |
| ARCH 08 | `POST /contracts/{id}/projects`、`/project-templates`、`/projects/{id}/members`、`/projects/{id}/stages`、`POST /projects/{id}/handover` | 合同建项、模板快照、成员范围、里程碑与交接 |
| ARCH 09 | `/timesheets`、`/timesheets/{id}`、`POST /timesheets/{id}/review`、`POST /timesheets/{id}/resubmit`、`GET /timesheets/monthly` | 静态 monthly 路由优先于动态 ID，周内明细、修订号与核准口径 |
| ERP 06～09 | `/procurements`、`/expenses`、`/invoices`、`/settlements`、`/reports` | 复核门槛、幂等收付、来源单据、受权汇总与明细 |
| ERP 10～12 | `/imports`、`/exports`、`/attachments`、`/backups`、`/notifications` | 文件校验、逐行错误、访问范围、备份状态及待办 |

普通集合用 GET 查询、POST 新增，单条用 GET 读取、PATCH 更新可编辑字段。服务端生成员工身份、状态、合计和审计，专用动作处理审批、转交及更正。新建返回 201，查询与更新返回 200。列表页码从 1 开始，先过滤权限和业务条件再计数、排序、分页。例：

~~~json
{"items":[{"id":1024,"status":"submitted","total_hours":"8.35"}],"total":1,"page":1,"page_size":20}
~~~

## 会话与错误

1. 受控本机初始化时锁定企业单例，复查是否已有账号。并发请求仅首次创建管理员成功。旧散列使用与旧版一致的算法和参数验证，登录失败只返回统一错误。密码计算完成后重新核对账号、散列和启用状态。
2. 登录成功轮换随机会话标识，服务端保存摘要、账号、过期时间和 CSRF 材料。生产 Cookie 使用 Secure、HttpOnly、SameSite=Strict 和 Path=/。首次临时密码登录限制为查看必要会话信息、改密及退出。
3. 登录和初始化验证可信来源。登录后从 `/auth/me` 获得用户、权限和 CSRF 数据。已认证写请求同时验证来源和 `X-CSRF-Token`。改密、降权或停用时撤销对应会话，退出时撤销当前会话并清 Cookie。
4. 401 要求登录，403 对应已知但未获授权的动作，超出可见范围和不存在的记录统一返回 404。409 表示状态或版本冲突。422 给出字段路径。服务端在响应和应用日志中使用同一 `request_id`，省略凭证和敏感业务正文。

~~~json
{
  "code": "validation_error",
  "message": "请检查工时明细",
  "request_id": "example-042",
  "fields": {"entries.0.hours": "小时数必须大于零且最多两位小数"}
}
~~~

## 工时契约示例

员工在项目 12 提交 2027 年 4 月 26 日起的一周。发送 `POST /api/v1/timesheets`，小时使用十进制字符串。未工作的日子省略。

~~~json
{
  "project_id": 12,
  "week_start": "2027-04-26",
  "entries": [
    {"work_date":"2027-04-30","hours":"8.00","description":"现场培训"},
    {"work_date":"2027-05-01","hours":"1.25","description":"调试"}
  ]
}
~~~

初次提交返回 201，响应关键字段如下。

~~~json
{"id":1024,"project_id":12,"week_start":"2027-04-26","status":"submitted","total_hours":"9.25","revision":1}
~~~

项目负责人向 `POST /api/v1/timesheets/1024/review` 提交退回意见。

~~~json
{"decision":"returned","revision":1,"comment":"扣除午休"}
~~~

员工用 `POST /api/v1/timesheets/1024/resubmit` 发送当前修订号和完整的调整后明细，项目、员工、工作周取自原表。

~~~json
{
  "revision": 1,
  "entries": [
    {"work_date":"2027-04-30","hours":"7.10","description":"现场培训"},
    {"work_date":"2027-05-01","hours":"1.25","description":"调试"}
  ]
}
~~~

重提成功的修订号为 2。若另一名审批人还在旧页面提交修订号 1，响应 409，页面刷新详情供人工核对。直属经理确认后向同一 review 路径发送下列决定。

~~~json
{"decision":"approved","revision":2,"comment":"核对完成"}
~~~

最终详情关键字段如下。按 `GET /api/v1/timesheets/monthly?month=2027-04` 查询时，示例员工该项目的贡献为 7.10 小时，5 月贡献 1.25 小时。

~~~json
{"id":1024,"status":"approved","revision":2,"total_hours":"8.35"}
~~~

## 调用时序

~~~mermaid
sequenceDiagram
    actor Employee as 员工
    participant UI as Vue 表单
    participant API as FastAPI 路由
    participant Service as 工时服务
    participant DB as PostgreSQL
    Employee->>UI: 提交周工时
    UI->>API: POST /api/v1/timesheets
    API->>API: 校验会话、CSRF、请求结构
    API->>Service: 传入可信身份和明细
    Service->>DB: 开启事务并锁定员工和项目
    Service->>DB: 复核项目资格、重复周报及每天合计
    alt 校验通过
        Service->>DB: 写入工时表、明细、审计并提交
        DB-->>Service: 返回记录与修订号
        Service-->>API: 已提交
        API-->>UI: 201 和工时摘要
    else 当前版本冲突
        Service->>DB: 回滚事务
        Service-->>API: 业务冲突
        API-->>UI: 409 和请求编号
    end
~~~
