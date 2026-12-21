import pytest
from playwright.sync_api import expect, sync_playwright
from sqlalchemy import func, update
from sqlalchemy.orm import Session
from test_health import WEB, backend, server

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
        click("退出")
        expect(page.get_by_role("heading", name="账号登录")).to_be_visible()
        assert not page.context.cookies()
        page.goto(WEB + "/login?next=//example.org")
        login("employee", password)
        expect(page).to_have_url(WEB + "/account")
        expect(page.get_by_role("heading", name="employee")).to_be_visible()
        expect(page.locator("body")).not_to_contain_text("admin")
        click("退出")
        expect(page.get_by_role("heading", name="账号登录")).to_be_visible()
        browser.close()
