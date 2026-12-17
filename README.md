# 伍德智营 ERP · 组织与账号

Issue #2 的可运行本地 Web 交付。使用 Python 3.10+ 标准库与 SQLite，不需第三方 Python 包。界面为简体中文，适配桌面和手机。

## 启动

PowerShell 中运行：

    & 'E:\Project\Python\Python310\python.exe' .\app.py

访问 http://127.0.0.1:8000，首次运行会要求建立管理员账号。管理员为员工创建账号后，员工首次登录须更改临时密码。

在办公电脑先完成本机管理员初始化，再于可信内网启用服务：

    & 'E:\Project\Python\Python310\python.exe' .\app.py --host 192.168.1.20 --port 8000 --data-dir 'D:\WoodERP\data' --insecure-http-on-lan

替换地址和数据目录。用户访问 http://192.168.1.20:8000。默认只监听本机。HTTP 登录只适用于可信内网，不得从公网或访客网访问。会话采用 HttpOnly、SameSite=Strict Cookie，修改表单带 CSRF token。

## 已实现

- 管理员维护企业名称、分支机构、部门、岗位、员工和直属上级。
- 创建员工/经理/管理员账号，调整角色，停用账号，重置密码。
- 员工只看个人，经理查看部门和汇报关系范围，管理员查看全公司。
- 停用、角色调整、改密后撤销相关账号已登录会话。
- 登录、退出、组织、员工、账号维护写入本地审计表，记录部门及直属上级更改。
- 防止最后一位启用管理员被停用或降权。

数据库默认保存在 data/erp.sqlite3，可用 --data-dir 指定本地路径。停止服务后可复制 SQLite 文件做离线备份。自动备份、HTTPS 和随系统启动配置后续实施。

## 验证

    & 'E:\Project\Python\Python310\python.exe' -m unittest discover -s .\wood-erp -p test_acceptance.py -v
