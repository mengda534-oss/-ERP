# 伍德智营 ERP 开发路线

[任务卡](TASKS.md) · [GitHub 工单](https://github.com/mengda534-oss/-ERP/issues) · [已合并 PR](https://github.com/mengda534-oss/-ERP/pulls?q=is%3Apr+is%3Amerged)

001～005 建立工程、数据库、界面、身份与权限。006～011 让员工从客户合同走到核准工时。012～016 并入支出、结算和利润。017～020 完成数据交换、附件提醒、全流程回归和内网交付。

| 任务 | 直接依赖 | 用户故事 | GitHub |
| --- | --- | --- | --- |
| [ERP-001 项目重建与架构设计](TASKS.md#erp-001) | 起点 | 50,53 | [工单 #1](https://github.com/mengda534-oss/-ERP/issues/1) |
| [ERP-002 PostgreSQL 数据库基础](TASKS.md#erp-002) | ERP-001 | 53 | [工单 #2](https://github.com/mengda534-oss/-ERP/issues/2) |
| [ERP-003 前端设计系统](TASKS.md#erp-003) | ERP-001 | 50 | [工单 #3](https://github.com/mengda534-oss/-ERP/issues/3) |
| [ERP-004 认证与会话管理](TASKS.md#erp-004) | ERP-002、ERP-003 | 2,3,42 | [工单 #4](https://github.com/mengda534-oss/-ERP/issues/4) |
| [ERP-005 权限与审计体系](TASKS.md#erp-005) | ERP-004 | 4,5,6,7,8,24,42,43 | [工单 #5](https://github.com/mengda534-oss/-ERP/issues/5) |
| [ERP-006 组织与员工管理](TASKS.md#erp-006) | ERP-005 | 1,2,4,6,8,44,45 | [工单 #6](https://github.com/mengda534-oss/-ERP/issues/6) |
| [ERP-007 客户与联系人](TASKS.md#erp-007) | ERP-006 | 5,6,9,44,45 | [工单 #7](https://github.com/mengda534-oss/-ERP/issues/7) |
| [ERP-008 商机与报价](TASKS.md#erp-008) | ERP-007 | 10,11,29 | [工单 #8](https://github.com/mengda534-oss/-ERP/issues/8) |
| [ERP-009 合同管理](TASKS.md#erp-009) | ERP-008 | 12,26,29,42 | [工单 #9](https://github.com/mengda534-oss/-ERP/issues/9) |
| [ERP-010 项目管理](TASKS.md#erp-010) | ERP-009 | 7,13,14,15,16,44,45 | [工单 #10](https://github.com/mengda534-oss/-ERP/issues/10) |
| [ERP-011 工时管理](TASKS.md#erp-011) | ERP-010 | 16,17,18,19,24,25,42 | [工单 #11](https://github.com/mengda534-oss/-ERP/issues/11) |
| [ERP-012 采购管理](TASKS.md#erp-012) | ERP-011 | 20,21,22,23,24,25,31,33,43 | [工单 #12](https://github.com/mengda534-oss/-ERP/issues/12) |
| [ERP-013 费用管理](TASKS.md#erp-013) | ERP-012 | 20,21,22,23,24,25,31,33,43 | [工单 #13](https://github.com/mengda534-oss/-ERP/issues/13) |
| [ERP-014 财务往来](TASKS.md#erp-014) | ERP-013 | 26,27,28,29,42,43,54 | [工单 #14](https://github.com/mengda534-oss/-ERP/issues/14) |
| [ERP-015 项目成本与毛利](TASKS.md#erp-015) | ERP-014 | 30,31,32,33,54 | [工单 #15](https://github.com/mengda534-oss/-ERP/issues/15) |
| [ERP-016 经营分析与工作台](TASKS.md#erp-016) | ERP-015 | 19,32,34,35,36 | [工单 #16](https://github.com/mengda534-oss/-ERP/issues/16) |
| [ERP-017 Excel 导入导出](TASKS.md#erp-017) | ERP-016 | 39,40,41,42,53 | [工单 #17](https://github.com/mengda534-oss/-ERP/issues/17) |
| [ERP-018 附件与通知](TASKS.md#erp-018) | ERP-017 | 36,37,38,45,47 | [工单 #18](https://github.com/mengda534-oss/-ERP/issues/18) |
| [ERP-019 全系统测试](TASKS.md#erp-019) | ERP-018 | 1-45,50-54 | [工单 #19](https://github.com/mengda534-oss/-ERP/issues/19) |
| [ERP-020 部署与最终验收](TASKS.md#erp-020) | ERP-019 | 36,38,46-53 | [工单 #20](https://github.com/mengda534-oss/-ERP/issues/20) |

002 与 003 可独立开展，同一个检出目录按编号顺序操作。004 汇合两个分支的成果。业务表、API、可见权限、页面和回归测试随各业务卡一起交付。019 汇总工程验证，020 记录目标机实测。
