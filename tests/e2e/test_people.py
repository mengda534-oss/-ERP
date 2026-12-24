import pytest
from playwright.sync_api import expect, sync_playwright
from sqlalchemy import text
from sqlalchemy.orm import Session
from test_health import WEB, backend, server

from app.modules.auth.bootstrap import initialize


@pytest.mark.parametrize("width", [360, 1280])
def test_directory(isolated_api, width):
    password = "for-test-only-123"
    with Session(isolated_api) as db:
        assert initialize(db, "admin", password)
        db.execute(text("UPDATE accounts SET must_change_password=false"))
        db.commit()
    vite = [
        "node",
        "node_modules/vite/bin/vite.js",
        "preview",
        "--port",
        "5173",
        "--strictPort",
    ]
    with backend(), server(vite, "frontend", WEB), sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": 780})
        page.set_default_timeout(6000)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        def fill(label, value):
            page.get_by_label(label, exact=True).fill(value)

        def choose(label, value):
            page.get_by_label(label).select_option(label=value)

        def login(username, secret):
            page.goto(WEB + "/employees")
            fill("账号", username)
            fill("密码", secret)
            click("登录")

        def unit(kind, name, option=None, custom=False):
            click("新增" + kind)
            if kind in ("公司", "分支"):
                fill("名称", name)
            elif custom:
                click("自定义")
                fill(kind + "名称", name)
                click("常用" + kind)
                click("自定义")
                expect(page.get_by_label(kind + "名称", exact=True)).to_have_value(name)
            else:
                click(name)
            if option:
                choose(*option)
            click("保存")
            expect(page.get_by_role("dialog")).to_have_count(0)
            expect(page.get_by_role("button", name=name)).to_be_visible()

        def staff(number, name, account=False):
            click("新增员工")
            expect(page.get_by_label("工号", exact=True)).to_have_count(0)
            if number == "002":
                choose("工号生成方式", "使用已有工号")
                fill("工号", number)
            fill("姓名", name)
            if account:
                choose("岗位", "主管 · 项目经理")
                choose("账号关联", "创建账号")
                fill("登录账号", "leader")
                fill("临时密码", password)
            click("确认新增员工")
            expect(page.locator("article").filter(has_text=name)).to_contain_text(
                number
            )

        login("admin", password)
        unit("公司", "伍德")
        unit("分支", "华东")
        unit("部门", "研发部")
        click("新增部门")
        dialog = page.get_by_role("dialog")
        expect(dialog.get_by_role("button", name="研发部")).to_be_disabled()
        choose("所属机构", "华东")
        expect(dialog.get_by_role("button", name="研发部")).to_be_enabled()
        click("关闭")
        unit("部门", "实施", ("所属机构", "华东"), custom=True)
        unit("岗位", "软件工程师")
        unit("岗位", "主管", ("岗位角色", "项目经理"), custom=True)
        click("软件工程师 · 普通员工")
        click("自定义")
        fill("岗位名称", "主管")
        expect(dialog.get_by_role("button", name="保存")).to_be_disabled()
        click("常用岗位")
        click("后端工程师")
        click("保存")
        expect(page.get_by_role("button", name="后端工程师 · 普通员工")).to_be_visible()
        staff("001", "张经理", True)
        staff("002", "小李")
        staff("003", "小吴")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        li = page.locator("article").filter(has_text="小李")
        li.get_by_text("编辑任职").click()
        choose("部门", "华东 / 实施")
        click("确认编辑任职")
        expect(li).to_contain_text("华东 / 实施")
        li.get_by_text("任职历史").click()
        dialog = page.get_by_role("dialog")
        expect(dialog).to_contain_text("研发")
        expect(dialog).to_contain_text("华东 / 实施")
        click("关闭")
        click("重置密码")
        fill("临时密码", password + "2")
        click("确认重置密码")
        expect(page.get_by_text("重置密码成功")).to_be_visible()
        admin = page
        page = browser.new_page(viewport={"width": width, "height": 780})
        page.set_default_timeout(6000)
        login("leader", password + "2")
        fill("当前密码", password + "2")
        fill("新密码", password + "3")
        fill("确认新密码", password + "3")
        click("保存新密码")
        expect(page.locator("article")).to_have_count(2)
        expect(page.locator("body")).to_contain_text("小吴")
        expect(page.locator("body")).not_to_contain_text("小李")
        expect(page.get_by_text("新增员工")).to_have_count(0)
        page.goto(WEB + "/customers")
        click("新增客户")
        fill("客户全称", "华东客户")
        choose("负责人", "张经理 · 001")
        click("确认新增客户")
        click("查看客户")
        click("新增联系人")
        fill("联系人姓名", "王工")
        fill("电话或邮箱", "test@example.org")
        click("确认新增联系人")
        expect(page.locator("article").filter(has_text="王工")).to_contain_text(
            "test@example.org"
        )
        click("签订合同")
        choose("合同号生成方式", "使用已有合同号")
        fill("合同号", "WD-007")
        choose("合同号生成方式", "保存时自动编号")
        expect(page.get_by_label("合同号", exact=True)).to_have_count(0)
        fill("开始日期", "2026-12-01")
        fill("结束日期", "2027-02-01")
        fill("含税金额", "1060")
        choose("税率", "6%")
        expect(page.get_by_role("dialog")).to_contain_text("税额 60.00 · 未税 1000.00")
        click("确认签订合同")
        click("修订合同")
        expect(page.get_by_role("combobox", name="税率")).to_have_value("6")
        choose("税率", "自定义")
        fill("自定义税率（%）", "2.5")
        fill("含税金额", "2120")
        click("确认修订合同")
        expect(page.locator("article").filter(has_text="HT-0001")).to_contain_text(
            "2120.00"
        )
        click("修订合同")
        expect(page.get_by_label("自定义税率（%）")).to_have_value("2.5")
        click("关闭")
        click("修订历史")
        history = page.get_by_role("dialog")
        expect(history).to_contain_text("1060.00")
        expect(history).to_contain_text("2120.00")
        click("关闭")
        click("交接负责人")
        page.get_by_role("combobox", name="负责人").select_option(label="小吴 · 003")
        click("确认交接负责人")
        page.get_by_text("交接记录（1）").click()
        expect(page.get_by_text("张经理 #1 → 小吴 #3", exact=False)).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        click("从合同立项")
        expect(page.get_by_label("开始日期")).to_have_value("2026-12-01")
        expect(page.get_by_label("结束日期")).to_have_value("2027-02-01")
        fill("项目名称", "华东跨年交付")
        fill("计划工时（小时）", "140.5")
        click("确认立项")
        expect(
            page.get_by_role("heading", name="XM-0001 · 华东跨年交付")
        ).to_be_visible()
        expect(page.locator("body")).to_contain_text("待编预算")
        expect(page.locator("body")).to_contain_text("2120.00")
        page.get_by_role("button", name="新增里程碑").first.click()
        fill("里程碑名称", "需求评审")
        fill("变更原因", "计划调整")
        click("保存里程碑")
        expect(page.get_by_text("里程碑 · 需求评审", exact=False).first).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        click("返回项目列表")
        fill("搜索项目", "跨年")
        click("查询")
        click("项目概览")
        expect(page.get_by_text("编辑里程碑")).to_be_visible()
        leader = page
        page = admin
        click("停用账号")
        click("确认停用账号")
        expect(page.get_by_text("停用账号成功")).to_be_visible()
        leader.reload()
        expect(leader.get_by_role("heading", name="账号登录")).to_be_visible()
        page.goto(WEB + "/audit-events")
        choose("操作类型", "员工变更")
        click("筛选")
        expect(page.locator("article")).to_have_count(1)
        click("详情")
        expect(dialog).to_contain_text("部门 #1")
        expect(dialog).to_contain_text("部门 #2")
        browser.close()
