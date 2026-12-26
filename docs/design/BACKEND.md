# FastAPI 接口与服务

[架构](../ARCHITECTURE.md) · [接口逐卡清单](../TASKS.md) · [数据层](DATABASE.md)

## 当前入口

从 backend 启动 `app.main:app`。`core/config.py` 按应用目录定位根 .env，进程环境变量优先。`create_app` 注册路由与 HTTP 异常处理。GET /api/v1/health 返回 200 与 `{"status":"ok"}`。开发提供 /docs 和 /openapi.json。404 和 405 返回 code、message、request_id，响应和日志共用编号。405 保留 Allow 头。

## ERP-004 认证接口

路径前缀 /api/v1/auth，成功返回 200。所有 POST 校验 Origin，改密和退出还要求 wood_session 与 X-CSRF-Token。响应使用 Cache-Control: no-store。

| 方法和路径 | JSON 请求 | 成功响应 |
| --- | --- | --- |
| POST /login | username、password | Identity 与新 Cookie |
| GET /me | 自动附带 Cookie | Identity |
| POST /change-password | current_password、new_password | Identity 与新 Cookie |
| POST /logout | 空 | ok 为 true 并清除 Cookie |

Identity 包含 id、username、initial_admin、must_change_password、expires_at（UTC）、csrf_token。错误返回 code、message、request_id。401 表示登录被拒或会话无效，403 表示来源、CSRF 或首次改密限制，422 通过 fields 定位字段，503 表示数据库不可用。

## 后续契约

ERP-002 的 GET /api/v1/ready 在限定超时内检查数据库连接及版本。正常返回 200 与 `{"status":"ready"}`，失败返回 503 及通用错误和编号，连接字符串只从环境读取。ERP-004 起加入认证和会话。

业务模块位于 `app/modules/<domain>/`。router 接收请求、完成身份依赖和状态码映射，schemas 定义允许输入输出的字段，service 在同一事务做业务校验、更新和审计，models 定义持久化。复杂查询独立为 repository。同步数据库访问放在同步路由或工作线程，确保异常路径关闭 Session。

- 资源使用 /api/v1 下的复数名词，GET 查询、POST 创建或显式动作、PATCH 局部编辑。查询与更新返回 200，创建返回 201。列表返回 items、total、page、page_size，先过滤权限再分页，排序以主键收尾。
- 401 需要登录，403 缺少动作能力，404 资源不可见，409 修订或状态冲突，422 输入无效。字段错误返回 fields 路径。记录日志时排除业务正文和凭证。
- 传输工作日使用 YYYY-MM-DD，时刻使用带时区 ISO 字符串。金额和工时以十进制字符串进入 Decimal。写请求携带来源及 CSRF 校验材料，更新指定 revision。

## 目标请求示例 · ERP-013

员工提交 POST /api/v1/timesheets，服务端从会话取员工身份。

~~~json
{"project_id":42,"week_start":"2027-04-26","entries":[{"work_date":"2027-04-30","hours":"7.10","description":"交付核对"},{"work_date":"2027-05-01","hours":"1.25","description":"整理反馈"}]}
~~~

服务校验项目资格、每项日期与每日总额，保存版本及审计，返回 201。主管对 POST /api/v1/timesheets/17/review 提交 `{"decision":"approved","revision":1}`。再次处理同一版本应得到 409。字段错误示例为：

~~~json
{"code":"validation_error","message":"请检查工时明细","request_id":"example-17","fields":{"entries.0.hours":"小时数必须大于零"}}
~~~

## 项目服务契约

按[任务卡](../TASKS.md#erp-009)划分 budgets、settlements、variance、warnings、costs 和 changes。示例 POST /api/v1/budgets/42/confirm 提交 {"month":"2026-01","revision":3} 并携带 Idempotency-Key。校验项目、周期、授权和完整性，返回基准 ID、确认版本与汇总。决算确认必须引用同项目同月基准。锁定后更正提供原版本及原因，重新计算受影响的累计指标。

按来源先聚合再合并，金额以 Decimal 计算。返回预算、实际、差异、原因、可见来源及规则版本。收入为零时 margin_rate 返回 null。立项和到期生成待办，预算与决算确认评估预警，核准工时和支出确认更新开放期来源，变更确认提醒调整后续计划。按业务键去重，事务失败一并回滚。

## 自动编号

POST /employees 与 POST /contracts 省略 number 时自动发号，传入原号时沿用现有校验。创建返回 id、revision 和 number。工号按已有纯数字工号最大值加一，至少三位。合同号按 HT- 后的最大数字加一，至少四位。各自从 001 和 HT-0001 起步。手动与自动创建共用对应事务锁 5006、5007，提交失败释放编号。员工、上级、负责人和合同按前缀、数字尾号和完整编号排序。客户按 id 升序。

## ERP-007 客户合同接口

路径前缀为 /api/v1。GET /customer-owners 按 customers.manage 范围列出候选人。GET/POST /customers 查询或建档，GET/PATCH /customers/{id} 查看或改名。POST /customers/{id}/handover 带 owner_id 和 revision，GET /customers/{id}/handovers 查看交接。GET /contacts 按 customer_id 列出，POST /contacts 新增，PATCH /contacts/{id} 修改姓名和联系方式。

GET /contracts 支持客户编号 customer_id、合同号 q 和分页。POST /contracts 直接签约，合同号去首尾空白、英文字母转大写。GET/PATCH /contracts/{id} 查看或修订，修订保留客户和合同号。GET /contracts/{id}/history 返回历版快照、操作人和时间。金额按十进制字符串传输，币种支持 CNY、USD、EUR、HKD，税率为 0～1 的比例。更新携带 revision，版本冲突或重号返回 409。详见[完整请求](../learning/ERP-007.md)。

## ERP-006 组织与员工接口

前缀 /api/v1。管理端所有写请求带 Origin、X-CSRF-Token，返回 id、revision。更新附对应对象的 revision 和 reason。重复工号、重复绑定、版本冲突及最后管理员停用返回 409，非法汇报链返回 422。

- GET /organization 提供 companies、branches、departments、positions 和可选上级、未绑定启用账号。POST /organization/{kind} 提交 name，部门可带 branch_id，岗位必带 role。PATCH /organization/{kind}/{id} 修改名称。
- POST /employees 提交 number、name、department_id、position_id，可带 manager_id。PATCH /employees/{id} 部分更新，省略保留，manager_id 传 null 解除汇报。建档或后续编辑可指定 account_id 或 account（username、password）完成一次性关联。
- GET /employees 支持 q（工号、姓名子串）、page、page_size。GET /employees/{id} 同范围，越界返回 404。GET /employees/{id}/history 按版本倒序返回任职快照，仅管理端可读。
- POST /accounts/{id}/disable 与 /accounts/{id}/reset-password 使用账号版本，后者另带 password（12～128 字符），原因可选密码重置。GET /accounts 的 position_role 表示任职角色，roles 表示单独授权。

## ERP-005 接口

前缀 /api/v1。登录、改密与 GET /auth/me 增加 roles 编码到名称映射、capabilities 数组及 scopes 按能力列出的范围数组。响应带 X-Request-ID，错误正文与审计共用该编号。

- GET /accounts 按 username 子串查询，GET /roles 返回岗位及 options（编码、名称、范围、启用状态）。
- PUT /accounts/{id}/roles 提交 roles 编码数组，PUT /roles/{code}/capabilities 提交 capabilities 编码数组。均为全量替换，附 revision、reason、Origin、X-CSRF-Token。原因取岗位调整、授权回收、临时支援或制度调整。成功返回 ok，过期或移除最后管理员返回 409。
- GET /audit-events 支持 action、actor_id、target_id 精确匹配。账号和审计均支持 page、page_size，默认 1、20，每页最多 100。详情使用列表中的 before、after、revision、request_id。

## ERP-008 项目接口

前缀 /api/v1。GET /projects 支持 q、kind、status、page、page_size 和 sort（number、start、newest）。先按 project.read 范围过滤，再统计和排序分页。GET /project-candidates 返回可选择的经理和成员。GET /stage-templates 读取模板，POST 同一路径按 name 和 stages 数组新增。

POST /projects 以 creator_id 与 submission 去重，合同版本过期返回 409。GET /projects/{id} 返回项目、团队、阶段、里程碑、各版历史、权限和可见合同。PATCH 同一路径携带 revision 和 reason，按需提交基本字段、threshold、完整 member_ids、单个 stage 或 milestone。里程碑省略 id 即新增。POST /projects/{id}/handover 额外提交 lead_id 与 keep_previous。失去范围返回 404，权限不足返回 403，计划无效返回 422，旧版写入返回 409。见[完整示例](../learning/ERP-008.md)。

## ERP-009 预算接口

前缀 `/api/v1`，读取需要 `margin.read` 范围，写操作另需 `budget.edit`，确认需要 `budget.confirm`。401/403/404 与项目模块一致：未登录、能力不足或对象不在当前范围。

- `GET /projects/{id}/budgets`，可选 `version_id`。响应包含项目摘要（合同金额仅在具备 `customers.manage` 且合同可见时返回）、科目字典、版本摘要列表、选中的版本明细、月度基准、当前活跃版本号以及 Q01/Q02/Q03 说明。`version_id` 指向历史版本时只读。
- `POST /projects/{id}/budgets` 提交 `{submission, kind:'初始'|'调整', reason?, base_version_id?, lines?, allocations?}`。初始只能创建一次 V1；调整须以最新版本为基础且存在开放月份；同一创建者提交键重试返回原版本，同一提交键不同内容返回 409。
- `PATCH /budgets/{id}` 提交 `{revision, idempotency_key, reason?, lines?, allocations?}`。`lines` 每项为 `{year, month, category_code, attribution, amount}`，金额按分字符串；`allocations` 每项为 `{year, category_code, attribution, total, months?}`，`months` 省略时使用该年度全部有效月份。服务端按整数分均分、余分从最早月份分配；周期外或已确认月份返回 422/409 并带月份/行定位。若版本已有自己的月度基准，服务端在项目行锁内自动创建调整版本并把旧版置为历史，返回新版本 id、版本号、`forked: true`；否则幂等更新当前版本并递增 revision。
- `POST /budgets/{id}/confirm` 提交 `{revision, idempotency_key, year?, month?}`。年月必须成对；省略两者表示确认项目全部开放月份。服务端锁项目行与版本行，复查范围、revision、活跃版本和月度基准唯一约束，逐月冻结收入/成本/毛利、更新版本与项目状态、写审计及幂等台账，同事务提交。重复幂等键重放原结果；旧草稿、历史版本或已被其他版本确认的月份返回 409；审计失败整体回滚并返回 503。

预算版本保存 `version_no`、类型、状态、修订号、原因、基础版本、`affected_months`、调整前成本/收入、调整后成本/收入、`contract_revision`、`currency`、`threshold`。保存失败时前端保留输入并可带同一幂等键重试；409 进入冲突状态，刷新后核对最新版本。

## ERP-010 月度决算接口

路径前缀 `/api/v1`。读取需要 `margin.read`；创建和保存草稿需要 `settlement.edit`；确认需要 `settlement.confirm`；更正需要 `settlement.correct`。均按当前项目负责人、成员关系和账号能力复核，合同金额仍按商务权限过滤。

- `GET /projects/{id}/settlements`，可选 `year`、`month`、`settlement_id`。响应包含项目摘要及 `can_edit/can_confirm/can_correct`、科目字典、项目周期各月的预算基准与决算状态、本项目全部决算版本摘要、选中版本的 `lines/income_records/cost_records`、只按有效确认版本汇总的 `effective`，以及 Q01～Q05、Q09 待签认提示。选中历史版本只读。
- `POST /projects/{id}/settlements` 提交 `{submission, year, month, reason?}`。创建初始草稿 V1，若同项目同月有已确认预算基准则自动带出并在明细保存预算快照；无基准允许先存草稿，但 `baseline_id` 为空。同月已有草稿或有效确认版本返回 409。
- `PATCH /settlements/{id}` 提交 `{revision, idempotency_key, reason?, income_records?, cost_records?, variance_reasons?}`。`income_records/cost_records` 每项为 `{category_code, attribution, amount, source_type:'人工', source_reference, reason}`，金额是非负两位小数字符串，来源凭据与原因不得为空白，科目必须与收入/成本方向匹配。服务端重新绑定同项目同月基准、按来源自动汇总每个科目归属实际数并重写该草稿的全部来源、明细与差异原因；`variance_reasons` 每项为 `{category_code, attribution, reason}`，同科目归属不可重复。只允许草稿，递增 revision。
- `POST /settlements/{id}/confirm` 提交 `{revision, idempotency_key}`。仅草稿可确认，必须存在同项目同月预算基准，否则 409；实际数从已保存来源重算，所有实际与预算不同的行都必须有差异原因，否则 422。确认后写入已确认状态、确认人与时间并保存幂等结果，预算基准不变。
- `POST /settlements/{id}/correct` 提交 `{revision, idempotency_key, reason, income_records, cost_records, variance_reasons}`。`reason` 必填；仅当前有效确认版本可更正，来源/金额/差异原因须相对原版本有变化；通过后在项目锁内将旧版置历史，生成版本号加一的已确认新版本，记录 `base_settlement_id` 和旧版 `superseded_by_id`，保留全部历史、来源和明细。

同键同请求内容重放返回原结果并标记 `idempotent:true`，同键不同内容或旧修订返回 409。项目行锁串行化同项目写入，部分唯一索引保证一个有效确认版，失败事务整体回滚并返回请求编号。
