# PostgreSQL 数据设计

[架构](../ARCHITECTURE.md) · [ERP-002](../TASKS.md#erp-002) · [业务不变量](BUSINESS.md)

## ERP-002 的起点

以空 PostgreSQL 库建立一个 Alembic 基线版本，版本脚本放在 `backend/migrations/versions/`，连接地址由 Settings 注入。开发和测试使用不同数据库、账号及数据卷。测试启动先核实实际库名和测试标识，拒绝开发库或缺少配置的目标。升级前核对当前版本和目标 head，单次执行升级，再启动 API。基线验收覆盖空库、重复升级、一次性空测试库回退再升级和落后版本就绪状态。

引擎由应用管理，每次请求创建独立同步 Session，异常回滚并释放连接。读请求按可见范围构造查询，写请求从权限复核到审计共享事务。用两个独立连接验证未提交行不可见、提交后可见、异常回滚；测试夹具在测试库内创建专用样例表。后续版本由业务模块按下表引入。

## 0002 身份表

accounts.username 以小写保存，唯一且受格式约束。部分唯一索引 one_initial_admin 仅覆盖 initial_admin 为真的行。sessions 按账号、到期时间建索引，token_digest 唯一。login_events 按账号、创建时刻建联合索引，未知账号失败允许外键为空。三表采用 bigint identity 和带时区时间。账号停用或散列变化触发 invalidate_sessions，事务内撤销所有未撤销会话。回退 0001 会删除触发器、函数和三张表，回退验证使用一次性库。

## 0003 岗位与追溯

roles 和 capabilities 使用唯一编码主键。account_roles、role_capabilities 采用双外键复合主键及反向索引。能力关联携带 scope 和 enabled。accounts 与 roles 用 revision 检测过期提交。audit_events 通过 actor_id 引用账号，按对象、操作者、时间和请求编号建索引，前后值使用 JSONB。guard_admin 防止停用或撤销最后一名有效管理员。

Alembic 事务执行一次种子与 initial_admin 回填。重复 upgrade head 保留手工配置。空库由 bootstrap 同事务创建账号和角色。降至 0002 删除五张授权审计表和账号修订列，只在一次性库演练。

## 0004 组织与任职

公司主键固定为 1。部门可直接属于总部，同一机构内名称唯一。工号规范为大写，员工与账号可选一对一。岗位引用业务角色。employees 保存当前部门、岗位、上级和修订号，assignment_history 以员工和修订号为主键，初次任职及三项关系变化时追加编号、名称、操作人和时间。上级、部门索引支持递归汇报与同部门查询。升级保留存量账号，回退删除六张组织相关表，仅在一次性库演练。

## 0005 客户与合同

customers.owner_id 引用员工，contacts 和 contracts 按 customer_id 继承范围。customer_transfers 保存交接两端员工编号和操作人。contract_revisions 按合同和版本保存完整快照，包含首次签约。合同号全局唯一，合同与客户编号组合供立项外键引用。整单含税拆税按分四舍五入，数据库用半分区间验证。Q01 的预算比较口径待签认。

## 目标关系

~~~mermaid
erDiagram
    COMPANY ||--o{ BRANCH : contains
    BRANCH o|--o{ DEPARTMENT : contains
    DEPARTMENT ||--o{ EMPLOYEE : assigns
    EMPLOYEE o|--o| ACCOUNT : binds
    ACCOUNT ||--o{ SESSION : owns
    EMPLOYEE ||--o{ CUSTOMER : manages
    CUSTOMER ||--o{ CONTACT : has
    CUSTOMER ||--o{ CONTRACT : signs
    PROJECT ||--o{ PROJECT_BUDGET : plans
    PROJECT_BUDGET ||--|{ BUDGET_VERSION : versions
    BUDGET_VERSION ||--o{ BUDGET_LINE : contains
    BUDGET_VERSION ||--o{ MONTHLY_BASELINE : freezes
    MONTHLY_BASELINE ||--o{ MONTHLY_SETTLEMENT : compares
    MONTHLY_SETTLEMENT ||--o{ SETTLEMENT_LINE : includes
    PROJECT ||--o{ PROJECT_CHANGE : changes
    PROJECT ||--o| FINAL_SETTLEMENT : closes
    PROJECT ||--o{ PROJECT_WARNING : triggers
    PROJECT_WARNING ||--o{ USER_TASK : assigns

    CONTRACT ||--o{ PROJECT : funds
    PROJECT ||--o{ PROJECT_MEMBER : grants
    EMPLOYEE ||--o{ PROJECT_MEMBER : joins
    PROJECT ||--o{ TIMESHEET : collects
    EMPLOYEE ||--o{ TIMESHEET : reports
    TIMESHEET ||--|{ REVISION : preserves
    REVISION ||--|{ ENTRY : details
    REVISION ||--o{ DECISION : records
    PROJECT o|--o{ PURCHASE : charges
    PROJECT o|--o{ EXPENSE : charges
~~~

## 逻辑结构与约束

主键默认 bigint identity。引用列为外键，常用外键和范围筛选列显式建索引。对业务历史使用停用、作废和关联更正。审计记录保留操作者和对象快照。金额使用 numeric(18,2)，工时 numeric(6,2)，税率用比例 numeric(9,6)，费率 numeric(18,4)。约束按科目允许零金额，检查正工时、日期顺序、精度与币种，舍入时点由业务规则确定。事件用 timestamptz，工作日和生效日期用 date。

| 阶段 | 数据结构 | 关键约束或索引 |
| --- | --- | --- |
| 004～005 | accounts、sessions、roles、capabilities、account_roles、role_capabilities、audit_events | 登录名规范化唯一，令牌摘要唯一，账号与到期时间索引，授权关系复合唯一；审计按对象、时刻、ID 查询 |
| 006 | companies、branches、departments、positions、employees、assignment_history | 单例企业，工号唯一，直属经理自引用，账号可唯一关联员工。首位管理员可先建账号再绑定 |
| 007 | customers、contacts、contracts、customer_transfers、contract_revisions | 合同号唯一，客户外键，有效期和金额检查 |
| 008 | projects、project_members、stage_templates、project_stages、milestones、handovers、project_history | 项目号唯一，合同与客户复合外键，成员按项目和员工唯一，里程碑关联阶段 |
| 009 | project_budgets、budget_versions、budget_lines、monthly_baselines、cost_categories | 项目内版本号唯一，版本、月首日期、科目、归属组合唯一。每项目年月唯一确认基准，复合外键校验版本归属 |
| 010 | project_income_records、project_cost_records、monthly_settlements、settlement_lines | 来源类型、来源行、分摊行和修订唯一，决算绑定同项目同月基准，项目年月版本唯一，部分唯一索引限制一个有效确认版，明细保存来源快照 |
| 012 | warning_rules、project_warnings、user_tasks | 规则保存生效期。项目、年月、来源类型、确认版本与预警类型唯一，任务按收件人及事件去重 |
| 013 | timesheets、timesheet_revisions、time_entries、timesheet_decisions、cost_rates | 员工项目周一唯一，版本内工作日唯一，决定引用版本，同岗位币种费率有效期互斥 |
| 014 | purchases、expenses、categories、approval_policies、分摊行和审批决定 | 公共支出项目为空，分摊关联项目，单据版本步骤限制重复审批 |
| 015～016 | project_changes、final_settlements、报表投影 | 变更保留影响月份与前后值，每项目唯一最终快照，按期间和授权维度汇总 |
| 017～020 | import_batches、import_rows、attachments、notifications、backup_runs | 批次与行号唯一，附件存储键唯一，收件人与事件去重，备份批次关联清单 |

## 并发和失败

- 按项目、年月顺序锁定确认范围，比较修订号和幂等键。相同请求返回原结果，竞争版本返回 409。更正时旧版失效、新版生效、审计和预警同事务提交。
- 工时跨项目共享日额度。先锁员工，再按固定顺序检查受影响日期的待核准与已核准记录，排除正在替换的版本。对状态和 revision 条件更新，影响零行返回 409。
- 归集先锁来源行，复核分摊总额和历史映射。人工记录转自动时关联原始来源并替代，经核对后才进入有效汇总。

- 汇总只读取当前有效核准版本。覆盖范围、状态、日期和主键的索引需结合真实查询计划复核。

## 0006 项目计划

项目引用立项时的合同版本，保留业务编号和创建者提交键两组唯一约束。项目与阶段、阶段与里程碑为一对多。项目行锁串行化成员、计划及交接写入。project_history 保留每个修订号的快照和操作信息，handovers 通过项目与修订号引用历史。升级从 0005 新增七张表并预置三套模板。降级移除这七张表及项目数据，回退验证使用一次性库。

## 0007 项目预算与月度基准

`cost_categories` 预置收入 3 类（软件、硬件、其他）和成本 6 类（人力、硬件采购、软件采购、外包、差旅、其他），`category` 仅取收入和成本。`project_budgets` 每项目唯一一行。`budget_versions` 保存项目内唯一的 `version_no`、初始或调整类型、草稿/执行中/已确认/历史状态、修订号、原因、基础版本与 `fork_from_id`、适用合同版本、币种和警戒线快照。调整版本还保存 `affected_months text[]`、前后收入与前后成本。

`budget_lines` 以版本、年、月、科目、归属（软件、硬件、公共）唯一，金额 `numeric(18,2)` 且允许零、不为负。`monthly_baselines` 以项目、年、月唯一，通过 `(version_id, project_id)` 复合外键校验基准引用的版本属于同项目，并检查 `gross = revenue - cost`。`budget_confirmations` 以幂等键唯一，保存确认指纹、范围（月份或全部开放月份）和结果快照，使重复确认返回原结果而不会重复写入基准。创建请求另用 `creator_id + submission` 唯一并在 `submission_fingerprint` 保存幂等指纹。

调整版本在项目行锁内生成，旧版本改为历史保留；确认时先锁项目再锁版本行，复查角色范围、修订号和最新版本，生成月度基准、版本状态、项目状态与审计同事务提交。降级 0007 只移除六张预算表，保留 0006 项目数据；升级已有项目后项目仍在且无预算版本。

## 0008 月度决算与人工来源

`monthly_settlements` 保存项目、年月、版本号、初始/更正、草稿/已确认/历史、修订、原因、预算基准外键、预算版本号与收入成本毛利快照、阈值、币种、实际收入成本毛利、收入/成本/毛利差异、实际与预算毛利率及率差（百分点）、来源条数、编制与确认人及时间、原版本和替代版本。对 `monthly_baselines` 增加 `(id,project_id,year,month)` 唯一约束，决算以 `(baseline_id,project_id,year,month)` 复合外键绑定，确保不跨项目或跨月；月度基准不被决算写入。同项目年月版本号唯一，两个部分唯一索引分别限制最多一个草稿和一个有效确认版本。毛利、差异与收入成本勾稽都有检查约束；确认/更正完成人不得只填一半。

`settlement_lines` 以 `(settlement_id,category_code,attribution)` 唯一，保存预算快照金额、实际金额、差异、差异原因、来源类型及 `source_snapshot` JSONB，来源快照包含每笔人工来源的类型、行号、凭据、金额和原因。`project_income_records`、`project_cost_records` 各自属于一个决算版本，保存金额、科目、归属、来源类型、人工来源行号、非空凭据标识和原因，`(settlement_id,source_type,source_line_no)` 唯一。

创建用 `(created_by,submission)` 与指纹幂等；草稿保存用唯一 `last_save_key` 与指纹；确认用唯一 `confirm_key`、指纹和 `confirm_result`；更正用唯一 `correction_key`、指纹和 `correction_result`，使网络重试或重复提交返回原结果。更正链 `base_settlement_id` / `superseded_by_id` 保留历史，历史版本及其来源、明细不删除。降级 0008 只移除四张决算表并删去预算基准附加唯一约束，保留 0007 及之前全部项目与预算数据。

## ERP-009 支撑后续决算、差异和预警的字段

- ERP-010 的 `monthly_settlements` 以 `project_id + year + month` 引用 `monthly_baselines`，保存 `version_id`、`revision`、预算收入/成本/毛利快照，实际收入与成本另表记录；缺预算时拒绝确认，更正生成新有效版本。
- ERP-011 的差异按 `project_id`、`year`、`month`、`category_code`、`attribution` 聚合 `budget_lines` 与有效决算，收入零时毛利率为空；累计差异只纳入双方都已确认的月份。
- ERP-012 的预警按 `project_id`、`year`、`month`、`threshold` 快照判断低毛利，并保留负毛利、零收入有投入的状态；`affected_months`、变化前后金额、操作者与时间用于解释项目变更和预算调整。`monthly_baselines.confirmed_at`、`actor_id` 作为确认留痕。
