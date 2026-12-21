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

        def unit(kind, name, option=None):
            click("新增" + kind)
            fill("名称", name)
            if option:
                choose(*option)
            click("保存")
            expect(page.get_by_role("dialog")).to_have_count(0)
            expect(page.get_by_role("button", name=name)).to_be_visible()

        def staff(number, name, account=False):
            click("新增员工")
            fill("工号", number)
            fill("姓名", name)
            if account:
                choose("岗位", "主管 · 项目经理")
                choose("账号关联", "创建账号")
                fill("登录账号", "leader")
                fill("临时密码", password)
            click("确认新增员工")
            expect(page.locator("article").filter(has_text=name)).to_be_visible()

        login("admin", password)
        unit("公司", "伍德")
        unit("分支", "华东")
        unit("部门", "研发")
        unit("部门", "实施", ("所属机构", "华东"))
        unit("岗位", "工程师")
        unit("岗位", "主管", ("岗位角色", "项目经理"))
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
