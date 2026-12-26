from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright
from pydantic import SecretStr
from test_budget import prepare_accounts_and_org
from test_health import WEB, backend, server

from app.core.config import Settings
from app.main import create_app
from tests.test_access import API, PASSWORD, login


def seed_project_budget(engine):
    address = SecretStr(engine.url.render_as_string(hide_password=False))
    settings = Settings(database_url=address, web_origin=WEB)
    with TestClient(create_app(settings)) as pm:
        login(pm, "pm")
        customer = pm.post(
            API + "customers",
            json={"name": "伍德决算验收客户", "owner_id": 1},
        )
        assert customer.is_success, customer.text
        contract = pm.post(
            API + "contracts",
            json={
                "customer_id": 1,
                "number": "HT-SETTLE-1",
                "starts_on": "2026-01-01",
                "ends_on": "2026-12-31",
                "currency": "CNY",
                "gross": "1060000.00",
                "tax_rate": "0.06",
                "tax": "60000.00",
            },
        )
        assert contract.is_success, contract.text
        project = pm.post(
            API + "projects",
            json={
                "submission": str(uuid4()),
                "customer_id": 1,
                "contract_id": 1,
                "contract_revision": 1,
                "name": "月度决算真实浏览器验收",
                "kind": "软件定制",
                "lead_id": 1,
                "template_id": 1,
                "hours": "160",
                "starts_on": "2026-01-01",
                "ends_on": "2026-12-31",
            },
        )
        assert project.is_success, project.text
        budget = pm.post(
            API + "projects/1/budgets",
            json={"submission": str(uuid4()), "kind": "初始", "reason": ""},
        )
        assert budget.is_success, budget.text
        version = budget.json()["id"]
        saved = pm.patch(
            f"{API}budgets/{version}",
            json={
                "revision": 1,
                "idempotency_key": str(uuid4()),
                "lines": [
                    {
                        "year": 2026,
                        "month": 1,
                        "category_code": "software_revenue",
                        "attribution": "软件",
                        "amount": "100000.00",
                    },
                    {
                        "year": 2026,
                        "month": 1,
                        "category_code": "labor",
                        "attribution": "软件",
                        "amount": "60000.00",
                    },
                ],
            },
        )
        assert saved.is_success, saved.text
        confirmed = pm.post(
            f"{API}budgets/{version}/confirm",
            json={
                "revision": 2,
                "idempotency_key": str(uuid4()),
                "year": 2026,
                "month": 1,
            },
        )
        assert confirmed.is_success, confirmed.text

    with TestClient(create_app(settings)) as admin:
        login(admin, "admin")
        roles = admin.get(API + "roles").json()["items"]
        pm_role = next(item for item in roles if item["code"] == "pm")
        capabilities = [
            option["code"] for option in pm_role["options"] if option["enabled"]
        ]
        if "settlement.correct" not in capabilities:
            capabilities.append("settlement.correct")
        response = admin.put(
            API + "roles/pm/capabilities",
            json={
                "revision": pm_role["revision"],
                "reason": "制度调整",
                "capabilities": capabilities,
            },
        )
        assert response.is_success, response.text


@pytest.mark.parametrize("width", [360, 1280])
def test_settlement_real_browser_flow(width, isolated_api):
    prepare_accounts_and_org(isolated_api)
    seed_project_budget(isolated_api)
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
        page = browser.new_page(viewport={"width": width, "height": 820})
        page.set_default_timeout(10000)
        page_errors: list[str] = []
        page.on("pageerror", lambda error: page_errors.append(str(error)))

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        def fits():
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        def summary_text():
            return page.locator(".summary-grid").inner_text()

        page.goto(WEB + "/login")
        page.get_by_label("账号", exact=True).fill("pm")
        page.get_by_label("密码", exact=True).fill(PASSWORD)
        click("登录")
        expect(page.get_by_role("heading", name="账号登录")).to_have_count(0)

        # 从项目概览进入本项目的月度决算。
        page.goto(WEB + "/projects?id=1")
        expect(
            page.get_by_role(
                "heading", name="XM-0001 · 月度决算真实浏览器验收", exact=True
            )
        ).to_be_visible()
        click("月度决算")
        expect(
            page.get_by_role(
                "heading",
                name="XM-0001 · 月度决算真实浏览器验收 · 月度决算",
                exact=True,
            )
        ).to_be_visible()
        fits()
        expect(
            page.get_by_text("Q02 正式收入依据仍待签认", exact=False)
        ).to_be_visible()
        expect(
            page.get_by_text("Q05 人力成本规则仍待签认", exact=False)
        ).to_be_visible()
        expect(
            page.get_by_role("button", name="新建本月决算", exact=True)
        ).to_be_visible()
        expect(page.locator(".summary-card").nth(0)).to_contain_text("100,000.00")
        expect(page.locator(".summary-card").nth(2)).to_contain_text("60,000.00")

        with page.expect_response(
            lambda response: (
                response.request.method == "POST"
                and response.url.endswith("/api/v1/projects/1/settlements")
            )
        ) as created:
            click("新建本月决算")
        assert created.value.status == 200, created.value.text()
        expect(page.get_by_role("button", name="保存草稿", exact=True)).to_be_visible()
        expect(page.get_by_text("草稿", exact=False).first).to_be_visible()

        # 录入实际收入 15 万和实际成本 6 万，人工来源保留凭据与原因。
        page.get_by_label("软件收入 软件 实际决算", exact=True).fill("150000")
        page.get_by_label("软件收入 软件 编辑来源", exact=True).click()
        dialog = page.get_by_role("dialog", name="软件收入 软件 · 人工来源")
        expect(dialog).to_be_visible()
        dialog.get_by_label("软件收入 软件 第 1 条来源金额", exact=True).fill("150000")
        dialog.get_by_label("软件收入 软件 第 1 条凭据标识", exact=True).fill(
            "客户增补确认单-001"
        )
        dialog.get_by_label("软件收入 软件 第 1 条来源原因", exact=True).fill(
            "客户增补开发"
        )
        dialog.get_by_role("button", name="完成", exact=True).click()
        expect(dialog).to_be_hidden()

        page.get_by_label("人力成本 软件 实际决算", exact=True).fill("60000")
        page.get_by_label("人力成本 软件 编辑来源", exact=True).click()
        dialog = page.get_by_role("dialog", name="人力成本 软件 · 人工来源")
        dialog.get_by_label("人力成本 软件 第 1 条来源金额", exact=True).fill("60000")
        dialog.get_by_label("人力成本 软件 第 1 条凭据标识", exact=True).fill(
            "项目成本确认单-001"
        )
        dialog.get_by_label("人力成本 软件 第 1 条来源原因", exact=True).fill(
            "一月项目人力投入"
        )
        dialog.get_by_role("button", name="完成", exact=True).click()
        expect(dialog).to_be_hidden()
        page.get_by_label("软件收入 软件 差异原因", exact=True).fill(
            "客户增补开发 5 万"
        )
        expect(page.locator(".summary-card").nth(1)).to_contain_text("150,000.00")
        expect(page.locator(".summary-card").nth(3)).to_contain_text("90,000.00")
        expect(page.locator(".summary-card").nth(4)).to_contain_text("60.00%")
        expect(page.get_by_text("对应 1 条人工来源", exact=False)).to_have_count(2)
        fits()

        with page.expect_response(
            lambda response: (
                response.request.method == "PATCH"
                and "/api/v1/settlements/" in response.url
            )
        ) as saved:
            click("保存草稿")
        assert saved.value.status == 200, saved.value.text()
        expect(page.get_by_text("草稿已保存", exact=False)).to_be_visible()
        expect(page.get_by_label("软件收入 软件 差异原因", exact=True)).to_have_value(
            "客户增补开发 5 万"
        )

        # 确认决算后冻结，累计只统计有效版本。
        with page.expect_response(
            lambda response: (
                response.request.method == "POST" and response.url.endswith("/confirm")
            )
        ) as confirmed:
            click("确认决算")
        assert confirmed.value.status == 200, confirmed.value.text()
        expect(page.get_by_text("已确认并锁定", exact=False).first).to_be_visible()
        expect(
            page.get_by_text("客户增补确认单-001", exact=False).first
        ).to_be_visible()
        expect(page.get_by_label("软件收入 软件 实际决算", exact=True)).to_have_count(0)
        effective = page.locator(".summary-card").nth(5)
        expect(effective).to_contain_text("有效决算累计 · 1 个月")
        expect(effective).to_contain_text("90,000.00")
        expect(effective).to_contain_text("150,000.00")
        expect(effective).to_contain_text("60.00%")

        # 授权更正：生成 V2 有效版本，V1 保留为历史只读。
        click("发起更正")
        expect(
            page.get_by_role("heading", name="授权更正 · 基于 V1", exact=True)
        ).to_be_visible()
        page.get_by_label("更正原因", exact=True).fill("核对增补确认单金额")
        page.get_by_label("软件收入 软件 实际决算", exact=True).fill("160000")
        page.get_by_label("软件收入 软件 编辑来源", exact=True).click()
        dialog = page.get_by_role("dialog", name="软件收入 软件 · 人工来源")
        dialog.get_by_label("软件收入 软件 第 1 条凭据标识", exact=True).fill(
            "客户增补确认单-002"
        )
        dialog.get_by_label("软件收入 软件 第 1 条来源原因", exact=True).fill(
            "核对后确认客户增补"
        )
        dialog.get_by_role("button", name="完成", exact=True).click()
        expect(dialog).to_be_hidden()
        page.get_by_label("软件收入 软件 差异原因", exact=True).fill(
            "客户增补开发 6 万"
        )
        with page.expect_response(
            lambda response: (
                response.request.method == "POST" and response.url.endswith("/correct")
            )
        ) as corrected:
            click("提交更正")
        assert corrected.value.status == 200, corrected.value.text()
        expect(page.get_by_text("已生成有效更正版本 V2", exact=False)).to_be_visible()
        expect(
            page.get_by_role("heading", name="已确认并锁定", exact=True)
        ).to_be_visible()
        effective = page.locator(".summary-card").nth(5)
        expect(effective).to_contain_text("有效决算累计 · 1 个月")
        expect(effective).to_contain_text("100,000.00")
        expect(effective).to_contain_text("160,000.00")
        expect(effective).to_contain_text("62.50%")
        expect(page.locator(".summary-card").nth(1)).to_contain_text("160,000.00")
        expect(page.locator(".summary-card").nth(3)).to_contain_text("100,000.00")

        expect(page.locator(".version-card")).to_have_count(2)
        old_card = page.locator(".version-card").filter(has_text="V1 · 初始 · 历史")
        expect(old_card).to_contain_text("150,000.00")
        expect(old_card).to_contain_text("月度决算草稿")
        new_card = page.locator(".version-card").filter(has_text="V2 · 更正 · 已确认")
        expect(new_card).to_contain_text("160,000.00")
        expect(new_card).to_contain_text("核对增补确认单金额")
        expect(new_card).to_contain_text("原版本 #1")
        old_card.get_by_role("button", name="查看该版本", exact=True).click()
        expect(page.get_by_text("历史版本只读", exact=False).first).to_be_visible()
        expect(page.locator(".summary-card").nth(1)).to_contain_text("150,000.00")
        expect(
            page.locator(".summary-card").nth(5).get_by_text("100,000.00", exact=True)
        ).to_be_visible()
        expect(page.get_by_label("软件收入 软件 实际决算", exact=True)).to_have_count(0)
        software_row = (
            page.locator(".settlement-table tbody tr")
            .filter(has_text="软件收入")
            .filter(has_text="软件归属")
        )
        expect(software_row).to_contain_text("客户增补确认单-001")
        expect(software_row).to_contain_text("150,000.00")
        fits()

        # 刷新默认回到有效版本，历史版本仍可查，原预算保持不变。
        page.reload()
        expect(
            page.get_by_role("heading", name="已确认并锁定", exact=True)
        ).to_be_visible()
        expect(page.locator(".summary-card").nth(1)).to_contain_text("160,000.00")
        expect(page.locator(".version-card")).to_have_count(2)
        click("预算管理")
        expect(
            page.get_by_role(
                "heading",
                name="XM-0001 · 月度决算真实浏览器验收 · 预算管理",
                exact=True,
            )
        ).to_be_visible()
        budget_summary = page.locator(".summary-grid")
        expect(budget_summary).to_contain_text("100,000.00")
        expect(budget_summary).to_contain_text("60,000.00")
        expect(page.locator(".baseline-card").first).to_contain_text("2026 年 1 月")
        expect(page.locator(".baseline-card").first).to_contain_text("收入 100000.00")
        expect(page.locator(".baseline-card").first).to_contain_text("成本 60000.00")
        fits()
        assert page_errors == []
        browser.close()
