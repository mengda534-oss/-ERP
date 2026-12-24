import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright
from pydantic import SecretStr
from sqlalchemy import update
from sqlalchemy.orm import Session
from test_health import WEB, backend, server

from app.core.config import Settings
from app.main import create_app
from app.modules.auth.bootstrap import initialize
from app.modules.auth.models import Account
from app.modules.auth.service import hasher
from tests.test_access import API, PASSWORD, login


def prepare_accounts_and_org(engine):
    with Session(engine) as db:
        assert initialize(db, "admin", PASSWORD)
        db.execute(
            update(Account)
            .where(Account.username == "admin")
            .values(must_change_password=False)
        )
        db.add(
            Account(
                username="pm",
                password_hash=hasher.hash(PASSWORD),
                must_change_password=False,
            )
        )
        db.commit()
    address = SecretStr(engine.url.render_as_string(hide_password=False))
    settings = Settings(database_url=address, web_origin=WEB)
    with TestClient(create_app(settings)) as admin:
        login(admin, "admin")
        kind_and_values = [
            ("companies", {"name": "伍德"}),
            ("branches", {"name": "华南"}),
            ("departments", {"name": "研发"}),
            ("positions", {"name": "工程师", "role": "employee"}),
            ("positions", {"name": "经理", "role": "pm"}),
        ]
        for kind, values in kind_and_values:
            response = admin.post(API + "organization/" + kind, json=values)
            assert response.is_success, response.text
        response = admin.post(
            API + "employees",
            json={
                "number": "E1",
                "name": "项目经理",
                "department_id": 1,
                "position_id": 2,
                "account_id": 2,
            },
        )
        assert response.is_success, response.text


def wait_saved(page):
    expect(page.locator(".save-state")).to_contain_text("已保存", timeout=8000)


@pytest.mark.parametrize("width", [360, 1280])
def test_budget_real_browser_flow(width, isolated_api):
    prepare_accounts_and_org(isolated_api)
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
        page.set_default_timeout(8000)
        page_errors: list[str] = []
        page.on("pageerror", lambda error: page_errors.append(str(error)))

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        def fits():
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        page.goto(WEB + "/login")
        page.get_by_label("账号", exact=True).fill("pm")
        page.get_by_label("密码", exact=True).fill(PASSWORD)
        click("登录")
        expect(page.get_by_role("heading", name="账号登录")).to_have_count(0)

        # 客户建档、合同签约和从合同立项走正式页面。
        page.goto(WEB + "/customers")
        expect(page.get_by_role("button", name="新增客户", exact=True)).to_be_enabled()
        click("新增客户")
        dialog = page.get_by_role("dialog", name="新增客户")
        dialog.get_by_label("客户全称", exact=True).fill("伍德预算验收客户")
        dialog.get_by_label("负责人").select_option(index=1)
        dialog.get_by_role("button", name="确认新增客户", exact=True).click()
        expect(
            page.locator("article").filter(has_text="伍德预算验收客户")
        ).to_be_visible()
        page.locator("article").filter(has_text="伍德预算验收客户").get_by_role(
            "button", name="查看客户", exact=True
        ).click()
        expect(page.get_by_role("button", name="签订合同", exact=True)).to_be_visible()
        click("签订合同")
        dialog = page.get_by_role("dialog", name="签订合同")
        dialog.get_by_label("开始日期", exact=True).fill("2026-01-01")
        dialog.get_by_label("结束日期", exact=True).fill("2026-12-31")
        dialog.get_by_label("含税金额", exact=True).fill("1200000.00")
        dialog.get_by_label("税率").select_option("6")
        dialog.get_by_role("button", name="确认签订合同", exact=True).click()
        expect(page.get_by_text("签订成功", exact=False)).to_be_visible()
        click("从合同立项")
        expect(page.get_by_role("button", name="确认立项", exact=True)).to_be_enabled()
        page.get_by_label("项目名称", exact=True).fill("年度预算真实浏览器验收")
        page.get_by_label("计划工时（小时）", exact=True).fill("160")
        click("确认立项")
        expect(page.get_by_role("button", name="预算编制", exact=True)).to_be_visible()
        fits()
        click("预算编制")
        expect(page.get_by_role("heading", name="预算管理", exact=True)).to_be_visible()
        expect(
            page.get_by_role("button", name="开始编制预算", exact=True)
        ).to_be_visible()
        click("开始编制预算")
        revenue_january = page.get_by_label("2026年1月 软件收入 软件", exact=True)
        expect(revenue_january).to_be_visible()
        expect(page.locator(".summary-grid")).to_contain_text("0.00")
        fits()

        # 从 Excel 粘贴 12 个月收入。
        revenue_january.focus()
        with page.expect_response(
            lambda response: (
                response.request.method == "PATCH"
                and "/api/v1/budgets/" in response.url
            )
        ) as saved:
            page.evaluate(
                """() => {
                const data = new DataTransfer();
                data.setData('text/plain', Array(12).fill('100000').join('\\t'));
                document.activeElement.dispatchEvent(new ClipboardEvent('paste', {
                    clipboardData: data, bubbles: true, cancelable: true
                }));
                }"""
            )
        assert saved.value.status == 200, saved.value.text()
        wait_saved(page)
        expect(page.get_by_label("2026年12月 软件收入 软件", exact=True)).to_have_value(
            "100000.00"
        )
        expect(page.locator(".summary-grid")).to_contain_text("1,200,000.00")

        # 按月均摊 84 万到全年，由服务端按分分配。
        page.get_by_label("2026年1月 人力成本 软件", exact=True).focus()
        click("按月均摊")
        dialog = page.get_by_role("dialog", name="按月均摊")
        dialog.get_by_label("预算科目").select_option(label="人力成本（成本）")
        dialog.get_by_label("批填金额", exact=True).fill("840000")
        expect(dialog.get_by_label("均摊月份", exact=True)).to_have_value(
            "1,2,3,4,5,6,7,8,9,10,11,12"
        )
        with page.expect_response(
            lambda response: (
                response.request.method == "PATCH"
                and "/api/v1/budgets/" in response.url
            )
        ) as saved:
            dialog.get_by_role("button", name="应用均摊", exact=True).click()
        assert saved.value.status == 200, saved.value.text()
        expect(dialog).to_be_hidden()
        wait_saved(page)
        expect(page.get_by_label("2026年1月 人力成本 软件", exact=True)).to_have_value(
            "70000.00"
        )
        expect(page.locator(".summary-grid")).to_contain_text("840,000.00")
        expect(page.locator(".summary-grid")).to_contain_text("360,000.00")
        expect(page.locator(".summary-grid")).to_contain_text("30.00%")
        grid = page.locator(".grid-wrap")
        assert grid.evaluate("(el) => el.scrollWidth > el.clientWidth")
        fits()

        # 直接编辑并自动保存，再恢复为 0，确认草稿能重试/恢复。
        travel = page.get_by_label("2026年1月 差旅费用 软件", exact=True)
        with page.expect_response(
            lambda response: (
                response.request.method == "PATCH"
                and "/api/v1/budgets/" in response.url
            )
        ) as saved:
            travel.fill("100")
        assert saved.value.status == 200, saved.value.text()
        wait_saved(page)
        expect(page.locator(".summary-grid")).to_contain_text("840,100.00")
        with page.expect_response(
            lambda response: (
                response.request.method == "PATCH"
                and "/api/v1/budgets/" in response.url
            )
        ) as saved:
            travel.fill("0")
        assert saved.value.status == 200, saved.value.text()
        wait_saved(page)
        expect(page.locator(".summary-grid")).to_contain_text("840,000.00")

        # 确认一月，冻结该月基准。
        with page.expect_response(
            lambda response: (
                response.request.method == "POST" and response.url.endswith("/confirm")
            )
        ) as confirmed:
            click("确认本月预算")
        assert confirmed.value.status == 200, confirmed.value.text()
        expect(page.locator(".baseline-card")).to_have_count(1)
        expect(page.locator(".baseline-card").first).to_contain_text(
            "2026 年 1 月 · 来自 V1"
        )
        expect(revenue_january).to_have_count(0)
        expect(
            page.locator(".budget-table tbody tr").first.locator("td").first
        ).to_contain_text("100,000.00")
        expect(page.locator(".save-state")).to_contain_text("已保存")

        # 修改已确认计划之外的二月，自动保存生成调整版本。
        page.get_by_label("调整原因或说明", exact=True).fill("二月追加投入")
        with page.expect_response(
            lambda response: (
                response.request.method == "PATCH"
                and "/api/v1/budgets/" in response.url
            )
        ) as saved:
            page.get_by_label("2026年2月 人力成本 软件", exact=True).fill("75000")
        assert saved.value.status == 200, saved.value.text()
        expect(page.locator(".version-card").first).to_contain_text("V2")
        expect(page.locator(".version-card").first).to_contain_text("二月追加投入")
        expect(page.get_by_label("2026年2月 人力成本 软件", exact=True)).to_be_enabled()
        expect(revenue_january).to_have_count(0)
        fit_after_adjust = page.evaluate(
            "document.documentElement.scrollWidth <= innerWidth"
        )
        assert fit_after_adjust
        wait_saved(page)

        # 确认二月，形成第二个月度基准。
        page.get_by_label("确认月份").select_option(label="2026 年 2 月")
        with page.expect_response(
            lambda response: (
                response.request.method == "POST" and response.url.endswith("/confirm")
            )
        ) as confirmed:
            click("确认本月预算")
        assert confirmed.value.status == 200, confirmed.value.text()
        expect(page.locator(".baseline-card")).to_have_count(2)
        expect(
            page.locator(".baseline-card").filter(has_text="2026 年 2 月")
        ).to_contain_text("来自 V2")
        expect(page.get_by_label("2026年2月 人力成本 软件", exact=True)).to_have_count(
            0
        )

        # 回查历史版本并与当前版本比较。
        page.locator(".version-card").filter(has_text="V1 · 初始").get_by_role(
            "button", name="查看该版本", exact=True
        ).click()
        expect(page.get_by_text("历史版本只读", exact=False).first).to_be_visible()
        compare = page.locator(".compare-card")
        expect(compare).to_contain_text("V1")
        expect(compare).to_contain_text("V2")
        expect(compare).to_contain_text("-5,000.00")
        expect(
            page.locator(".version-card").filter(has_text="V2 · 调整")
        ).to_contain_text("2026-02")
        expect(
            page.locator(".version-card").filter(has_text="V2 · 调整")
        ).to_contain_text("70,000.00")
        expect(
            page.locator(".version-card").filter(has_text="V2 · 调整")
        ).to_contain_text("75,000.00")

        # 刷新后默认回到最新版本，已保存数据与两个月度基准仍在。
        page.reload()
        expect(page.locator(".baseline-card")).to_have_count(2)
        expect(page.get_by_label("2026年2月 人力成本 软件", exact=True)).to_have_count(
            0
        )
        february_row = (
            page.locator(".budget-table tbody tr")
            .filter(has_text="人力成本")
            .filter(has_text="软件归属")
        )
        expect(february_row.locator("td").nth(1)).to_contain_text("75,000.00")
        expect(page.get_by_label("2026年3月 人力成本 软件", exact=True)).to_be_enabled()
        expect(page.locator(".summary-grid")).to_contain_text("845,000.00")
        expect(page.locator(".summary-grid")).to_contain_text("355,000.00")
        assert page_errors == []
        browser.close()
