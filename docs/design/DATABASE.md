# PostgreSQL 数据设计

[架构](../ARCHITECTURE.md) · [ERP-002](../TASKS.md#erp-002) · [业务不变量](BUSINESS.md)

## ERP-002 的起点

以空 PostgreSQL 库建立一个 Alembic 基线版本，版本脚本放在 `backend/migrations/versions/`，连接地址由 Settings 注入。开发和测试使用不同数据库、账号及数据卷。测试启动先核实实际库名和测试标识，拒绝开发库或缺少配置的目标。升级前核对当前版本和目标 head，单次执行升级，再启动 API。基线验收覆盖空库、重复升级、一次性空测试库回退再升级和落后版本就绪状态。

引擎由应用管理，每次请求创建独立同步 Session，异常回滚并释放连接。读请求按可见范围构造查询，写请求从权限复核到审计共享事务。用两个独立连接验证未提交行不可见、提交后可见、异常回滚；测试夹具在测试库内创建专用样例表。后续版本由业务模块按下表引入。

## 目标关系

~~~mermaid
erDiagram
    COMPANY ||--o{ BRANCH : contains
    BRANCH ||--o{ DEPARTMENT : contains
    DEPARTMENT ||--o{ EMPLOYEE : assigns
    EMPLOYEE o|--o| ACCOUNT : binds
    ACCOUNT ||--o{ SESSION : owns
    EMPLOYEE ||--o{ CUSTOMER : manages
    CUSTOMER ||--o{ CONTACT : has
    CUSTOMER ||--o{ OPPORTUNITY : tracks
    OPPORTUNITY ||--o{ QUOTE : versions
    OPPORTUNITY ||--o{ CONTRACT : signs
    CONTRACT ||--o{ PAYMENT_MILESTONE : schedules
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
    CONTRACT ||--o{ INVOICE : bills
    BALANCE ||--o{ ALLOCATION : offsets
    SETTLEMENT ||--o{ ALLOCATION : splits
~~~

## 逻辑结构与约束

主键默认 bigint identity。引用列为外键，常用外键和范围筛选列显式建索引。对业务历史使用停用、作废和关联更正。审计记录保留操作者和对象快照。金额使用 numeric(18,2)，工时 numeric(6,2)，税率用比例 numeric(9,6)，费率 numeric(18,4)。约束检查正数、日期顺序、精度与币种，舍入时点由业务规则确定。事件用 timestamptz，工作日和生效日期用 date。

| 阶段 | 数据结构 | 关键约束或索引 |
| --- | --- | --- |
| 004～005 | accounts、sessions、roles、capabilities、account_roles、role_capabilities、audit_events | 登录名规范化唯一，令牌摘要唯一，账号与到期时间索引，授权关系复合唯一；审计按对象、时刻、ID 查询 |
| 006 | companies、branches、departments、positions、employees、assignment_history | 单例企业，工号唯一，直属经理自引用，账号可唯一关联员工。首位管理员可先建账号再绑定 |
| 007～009 | customers、contacts、opportunities、quotes、quote_lines、contracts、payment_milestones | 客户与商机复合外键，报价编号与版本唯一，合同号唯一，负责人和付款日期索引 |
| 010 | projects、project_members、stage_templates、project_stages、milestones、handovers | 合同与客户一致，成员按项目和员工唯一，里程碑用项目与阶段复合外键，模板按立项时复制 |
| 011 | timesheets、timesheet_revisions、time_entries、timesheet_decisions | 员工、项目、周一唯一；修订号在单据内唯一，工作日在版本内唯一，决定引用版本 |
| 012～013 | purchases、expenses、明细、categories、approval_policies、审批版本和决定 | 项目归属必填项目，公共归属项目为空；按单据、版本、步骤限制重复决定 |
| 014 | invoices、balances、settlements、allocations | 往来绑定可追溯的唯一业务来源，分摊两端外键，资金请求按操作范围及幂等键唯一 |
| 015～016 | cost_rates、成本与收入来源、报表投影 | 同岗位同币种有效区间互斥，来源与规则版本可追踪，按期间和授权维度汇总 |
| 017～020 | import_batches、import_rows、attachments、notifications、backup_runs | 批次与行号唯一，附件存储键唯一，收件人与事件去重，备份批次关联清单 |

## 并发和失败

- 合同节点写入前锁合同，重新汇总其他节点。降额与节点写入使用同一把行锁。
- 工时跨项目共享日额度。先锁员工，再按固定顺序检查受影响日期的待核准与已核准记录，排除正在替换的版本。对状态和 revision 条件更新，影响零行返回 409。
- 结算先按稳定顺序锁资金与往来记录，校验同币种、方向、可用额、未结额和幂等请求内容。分摊和审计任一步失败整笔回滚。
- 汇总只读取当前有效核准版本。覆盖范围、状态、日期和主键的索引需结合真实查询计划复核。
