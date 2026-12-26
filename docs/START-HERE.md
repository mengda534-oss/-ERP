# 开发与交接

[运行工程](../README.md) · [需求](REQUIREMENTS.md) · [架构](ARCHITECTURE.md) · [路线](ROADMAP.md) · [任务卡](TASKS.md)

## 开发环境

本工作区 Windows 开发机已有独立环境。每个 PowerShell 终端按实际路径设置。其他机器可使用自己的解释器和缓存。执行前确认现有环境，按工作区约定处理缺失依赖。

~~~powershell
$env:UV_PYTHON = 'E:/Project/Python/Python310/python.exe'
$env:UV_PROJECT_ENVIRONMENT = 'E:/Project/Python/erp-v2-py310'
$env:UV_CACHE_DIR = 'E:/Project/ERP-Tools/uv-cache'
$env:npm_config_cache = 'E:/Project/ERP-Tools/npm-cache'
$env:PLAYWRIGHT_BROWSERS_PATH = 'E:/Project/ERP-Tools/playwright'
~~~

## 表单约定

后续功能优先让用户直接选择。已有档案按权限检索，固定选项用下拉框或按钮，允许扩展的字段提供「常用」和「自定义」。能从上下文带出或计算的值自动填入。验收时在手机和桌面走一遍常用选项、特殊值与历史数据回显。详见[前端交互](design/FRONTEND.md#状态与交互)。

业务流水号由服务端保存时分配，列表先按编号前缀和数字尾号升序排序，再分页。历史编号保留，外部编号可选原号录入。项目从 XM-0001 起，后续采购等单据按业务独立发号，验证并发与回滚。

## 每张卡的流程

1. 在根目录执行 `git status -sb`、`git worktree list`、`git fetch origin`、`gh pr list --state all --limit 10` 和 `gh issue view 2`（按卡换号）。核实依赖 PR 已合入及最新 main，保留工作区已有修改。
2. 读卡片的用户故事、设计和验收条件。检查本地和远端任务分支。已有分支就接续，首次可用 `git switch -c erp-002 --no-track origin/main`。每个检出目录同时只处理一个写入任务。
3. 先定义可观察的结果，再实现和回归。变更接口时同步 Pydantic、OpenAPI、前端类型、错误提示和契约测试。涉及数据库时提交版本脚本，使用专用测试库。
4. 在 `docs/learning/ERP-NNN.md` 用中文写业务目标、入口、完整请求、技术取舍、复现命令、练习和两个面试问答。把能独立复现的操作、测试数量、失败与待决项写入 PR。
5. PR 目标为 main，使用 `Closes #2` 等对应编号。核对最终提交的 Actions，验收通过后合并。校验工单、合并提交和本地主分支，给出下一张卡提示词。若环境缺失，具体记录尚未验证的条件。

## 目录归属

后端在 `backend/` 启动，前端在 `frontend/` 启动。`tests/e2e/` 由后端锁定的 Python 环境驱动。根目录保管环境示例与 CI，业务代码随各卡进入对应模块。真实配置、备份和本机编辑器设置留在仓库跟踪范围之外。

[ERP-008 立项与交接](learning/ERP-008.md) · [ERP-009 预算与月度分摊](learning/ERP-009.md) · [ERP-010 月度决算](learning/ERP-010.md) · [默认权限矩阵](design/SECURITY.md#默认权限矩阵)

## 项目成本主线

已完成 ERP-001～010，下一张为 ERP-011。先核对[修订范围与业务待决项](产品修改方案.md)。ERP-007 从客户直接签基础合同，008 立项，009 年度预算与月度基准冻结，010 月度决算与人工来源，011～012 完成差异分析和预警首演，013～015 接入成本归集与最终决算。/demo 是独立虚拟原型，正式页面通过会话及服务端权限取数。
