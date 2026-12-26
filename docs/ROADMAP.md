# 伍德项目成本管理系统开发路线

[任务卡](TASKS.md) · [产品方案](产品修改方案.md) · [GitHub 工单](https://github.com/mengda534-oss/-ERP/issues) · [合并记录](https://github.com/mengda534-oss/-ERP/pulls?q=is%3Apr+is%3Amerged)

M1 基础平台（001～006）完成登录、人员与授权。M2 项目建档（007～008）已完成客户、合同到立项；ERP-009 已完成年度预算、整数分均摊与月度基准冻结，ERP-010 已完成月度决算、人工来源和授权更正版本，下一步是 ERP-011。**M3 首次正式演示（009～012）** 走通预算、决算、差异、角色引导和预警。M4 自动归集（013～015）接入成本、变更、最终决算及归档。M5 经营分析（016～018）交付报表、Excel、附件和通知。M6 最终交付（019～020）完成全流程验证和内网部署。

| 任务 | 直接依赖 | 用户故事 | GitHub |
| --- | --- | --- | --- |
| [ERP-001 项目重建与架构设计](TASKS.md#erp-001) | 起点 | 50,53 | [工单 #1](https://github.com/mengda534-oss/-ERP/issues/1) |
| [ERP-002 PostgreSQL 数据库基础](TASKS.md#erp-002) | ERP-001 | 53 | [工单 #2](https://github.com/mengda534-oss/-ERP/issues/2) |
| [ERP-003 前端设计系统](TASKS.md#erp-003) | ERP-001 | 50 | [工单 #3](https://github.com/mengda534-oss/-ERP/issues/3) |
| [ERP-004 认证与会话管理](TASKS.md#erp-004) | ERP-002、ERP-003 | 2,3,42 | [工单 #4](https://github.com/mengda534-oss/-ERP/issues/4) |
| [ERP-005 权限与审计体系](TASKS.md#erp-005) | ERP-004 | 4,5,6,7,8,24,42,43,62,63,66 | [工单 #5](https://github.com/mengda534-oss/-ERP/issues/5) |
| [ERP-006 组织与员工管理](TASKS.md#erp-006) | ERP-005 | 1,2,4,6,8,44,45 | [工单 #6](https://github.com/mengda534-oss/-ERP/issues/6) |
| [ERP-007 客户及基础合同管理](TASKS.md#erp-007) | ERP-006 | 5,6,9,12,29,42,44,45 | [工单 #7](https://github.com/mengda534-oss/-ERP/issues/7) |
| [ERP-008 项目立项与项目管理](TASKS.md#erp-008) | ERP-007 | 7,13,14,15,16,44,45,55,61 | [工单 #8](https://github.com/mengda534-oss/-ERP/issues/8) |
| [ERP-009 项目预算与月度分摊](TASKS.md#erp-009) | ERP-008 | 29,32,42,55,56,57,63 | [工单 #9](https://github.com/mengda534-oss/-ERP/issues/9) |
| [ERP-010 月度决算与收入成本录入](TASKS.md#erp-010) | ERP-009 | 29,32,42,43,57,58,59,66 | [工单 #10](https://github.com/mengda534-oss/-ERP/issues/10) |
| [ERP-011 预决算对比与毛利分析](TASKS.md#erp-011) | ERP-010 | 32,34,35,58,60 | [工单 #11](https://github.com/mengda534-oss/-ERP/issues/11) |
| [ERP-012 角色工作台、引导与经营预警](TASKS.md#erp-012) | ERP-011 | 32,36,42,45,61,62,63 | [工单 #12](https://github.com/mengda534-oss/-ERP/issues/12) |
| [ERP-013 工时与人力成本](TASKS.md#erp-013) | ERP-012 | 16,17,18,19,24,25,30,33,42,43,66 | [工单 #13](https://github.com/mengda534-oss/-ERP/issues/13) |
| [ERP-014 采购与费用管理](TASKS.md#erp-014) | ERP-013 | 20,21,22,23,24,25,31,33,42,43,66 | [工单 #14](https://github.com/mengda534-oss/-ERP/issues/14) |
| [ERP-015 项目变更、最终决算与归档](TASKS.md#erp-015) | ERP-014 | 32,42,43,54,57,59,64,65 | [工单 #15](https://github.com/mengda534-oss/-ERP/issues/15) |
| [ERP-016 综合经营分析与管理报表](TASKS.md#erp-016) | ERP-015 | 19,32,34,35,36,60,62,65 | [工单 #16](https://github.com/mengda534-oss/-ERP/issues/16) |
| [ERP-017 Excel 导入导出](TASKS.md#erp-017) | ERP-016 | 39,40,41,42,53,56,58 | [工单 #17](https://github.com/mengda534-oss/-ERP/issues/17) |
| [ERP-018 附件与通知完善](TASKS.md#erp-018) | ERP-017 | 36,37,38,45,47,61,62 | [工单 #18](https://github.com/mengda534-oss/-ERP/issues/18) |
| [ERP-019 全流程业务及系统测试](TASKS.md#erp-019) | ERP-018 | 1-9,12-25,29-45,50-66 | [工单 #19](https://github.com/mengda534-oss/-ERP/issues/19) |
| [ERP-020 部署与最终验收](TASKS.md#erp-020) | ERP-019 | 36,38,46-53,65 | [工单 #20](https://github.com/mengda534-oss/-ERP/issues/20) |

002 与 003 可独立开展，004 汇合。业务组件跟随各卡交付。原商机、报价、详细合同、发票、应收应付和收付款见[扩展池](REQUIREMENTS.md#交付范围)。
