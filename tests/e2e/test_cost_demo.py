from playwright.sync_api import expect, sync_playwright
from test_health import WEB, server


def test_cost_demo():
    vite = [
        "node",
        "node_modules/vite/bin/vite.js",
        "preview",
        "--port",
        "5173",
        "--strictPort",
    ]
    with server(vite, "frontend", WEB), sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 360, "height": 740})
        page.set_default_timeout(5000)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        page.goto(WEB + "/demo")
        click("项目详情")
        click("去编制")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        income = page.get_by_label("1月软件收入", exact=True)
        income.fill("0.001")
        expect(page.get_by_role("button", name="确认本月预算")).to_be_disabled()
        income.fill("100000")
        click("确认本月预算")
        click("预算编制")
        expect(income).to_be_disabled()
        click("月度决算")
        click("确认本月决算")
        expect(page.get_by_role("row", name="毛利 40,000")).to_contain_text("+50,000")
        expect(page.get_by_text("+20.00 个百分点")).to_be_visible()
        page.set_viewport_size({"width": 1280, "height": 800})
        page.get_by_label("经营月份").select_option(label="2026 年 2 月")
        click("继续办理")
        click("确认本月预算")
        click("确认本月决算")
        click("总经理工作台")
        expect(page.get_by_role("article")).to_contain_text("低毛利 10.00%")
        click("确认已知悉")
        click("项目经理工作台")
        click("总经理工作台")
        expect(page.get_by_text("总经理已确认知悉")).to_be_visible()
        expect(page.get_by_role("article")).to_have_count(1)
        browser.close()
