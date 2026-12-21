import pytest
from playwright.sync_api import expect, sync_playwright
from sqlalchemy import func, update
from sqlalchemy.orm import Session
from test_health import WEB, backend, server

from app.modules.access.service import audit
from app.modules.auth.bootstrap import initialize
from app.modules.auth.models import Account, LoginSession
from app.modules.auth.service import hasher


@pytest.mark.parametrize("width", [360, 1280])
def test_flow(width, isolated_api):
    password = "only-test-temporary"
    with Session(isolated_api) as db:
        assert initialize(db, "admin", password)
        db.add(
            Account(
                username="employee",
                password_hash=hasher.hash(password),
                must_change_password=False,
            )
        )
        for i in range(8):
            audit(
                db,
                actor=1,
                request_id=f"fixture-{i}",
                action="role.permissions",
                target_type="role",
                target_id="gm",
                revision=i + 2,
                reason="制度调整",
                before={"capabilities": []},
                after={"capabilities": ["warning.read"]},
            )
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
        page = browser.new_page(viewport={"width": width, "height": 760})
        page.set_default_timeout(7000)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        def fill(name, value):
            page.get_by_label(name, exact=True).fill(value)

        def login(name, secret):
            fill("账号", name)
            fill("密码", secret)
            click("登录")

        def fits():
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        target = WEB + "/account?tab=profile#info"
        page.goto(target)
        expect(page.get_by_role("heading", name="账号登录")).to_be_visible()
        fits()
        login("admin", "incorrect")
        expect(page.get_by_role("alert")).to_contain_text("账号或密码错误")
        login("admin", password)
        expect(page.get_by_text("首次登录", exact=False)).to_be_visible()
        cookie = page.context.cookies()[0]
        assert (
            cookie["httpOnly"]
            and cookie["sameSite"] == "Strict"
            and cookie["path"] == "/"
        )
        assert "wood_session" not in page.evaluate("document.cookie")
        fits()
        fill("当前密码", password)
        fill("新密码", password + "1")
        fill("确认新密码", password + "2")
        click("保存新密码")
        expect(page.get_by_role("alert")).to_contain_text("不一致")
        fill("确认新密码", password + "1")
        click("保存新密码")
        expect(page).to_have_url(target)
        page.reload()
        expect(page.get_by_text("首位系统管理员")).to_be_visible()
        fits()
        page.get_by_role("link", name="修改密码").click()
        fill("当前密码", password + "1")
        fill("新密码", password + "2")
        fill("确认新密码", password + "2")
        click("保存新密码")
        expect(page.get_by_role("status")).to_contain_text("密码已更新")
        with isolated_api.begin() as conn:
            conn.execute(update(LoginSession).values(expires_at=func.now()))
        page.reload()
        expect(page.get_by_role("alert")).to_contain_text("会话已过期")
        login("admin", password + "2")
        expect(page.get_by_text("首位系统管理员")).to_be_visible()

        def navigate(name):
            if width < 960:
                click("打开导航")
            page.get_by_role("link", name=name, exact=True).click()

        def save():
            page.get_by_label("操作原因").select_option(label="岗位调整")
            click("保存授权")
            expect(page.get_by_text("授权已保存", exact=True)).to_be_visible()
            fits()

        navigate("账号授权")
        page.locator("article").filter(has_text="admin").get_by_role("button").click()
        page.get_by_label("系统管理员", exact=True).uncheck()
        page.get_by_label("操作原因").select_option(label="授权回收")
        click("保存授权")
        expect(page.get_by_text("至少保留", exact=False)).to_be_visible()
        page.locator("article").filter(has_text="employee").get_by_role(
            "button"
        ).click()
        page.get_by_label("普通员工", exact=True).check()
        page.get_by_label("财务人员", exact=True).check()
        save()
        navigate("角色权限")
        page.locator("article").filter(has_text="财务人员").get_by_role(
            "button"
        ).click()
        page.get_by_label("人力费率维护", exact=False).uncheck()
        save()
        navigate("审计记录")
        expect(page.locator("article")).to_have_count(10)
        click("下一页")
        expect(page.locator("article")).to_have_count(1)
        expect(page.locator("article")).to_contain_text("首位管理员初始化")
        fits()
        page.get_by_label("操作类型").select_option("account.roles")
        click("筛选")
        expect(page.locator("article")).to_have_count(1)
        click("详情")
        dialog = page.get_by_role("dialog", name="审计详情")
        expect(dialog).to_contain_text("变更前 · 无")
        expect(dialog).to_contain_text("变更后 · 普通员工、财务人员")
        expect(dialog).to_contain_text("请求编号")
        fits()
        click("关闭")
        click("退出")
        expect(page.get_by_role("heading", name="账号登录")).to_be_visible()
        assert not page.context.cookies()
        page.goto(WEB + "/login?next=//example.org")
        login("employee", password)
        expect(page).to_have_url(WEB + "/account")
        expect(page.get_by_role("heading", name="employee")).to_be_visible()
        expect(page.locator("body")).not_to_contain_text("admin")
        expect(page.get_by_text("当前角色 · 普通员工、财务人员")).to_be_visible()
        if width < 960:
            click("打开导航")
        expect(page.get_by_role("link", name="账号授权")).to_have_count(0)
        page.goto(WEB + "/audit-events")
        expect(page.get_by_role("heading", name="无访问权限")).to_be_visible()
        expect(page.locator("article")).to_have_count(0)
        click("退出")
        expect(page.get_by_role("heading", name="账号登录")).to_be_visible()
        browser.close()
