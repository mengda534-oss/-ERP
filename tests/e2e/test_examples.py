import pytest
from playwright.sync_api import expect, sync_playwright
from test_health import WEB, backend, server


@pytest.mark.parametrize("width", [360, 375, 768, 1280])
def test_design_system(width, isolated_api):
    vite = [
        "node",
        "node_modules/vite/bin/vite.js",
        "preview",
        "--port",
        "5173",
        "--strictPort",
    ]
    with backend(), server(vite, "frontend", WEB), sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": 740})
        page.set_default_timeout(5000)

        def button(name):
            return page.get_by_role("button", name=name, exact=True)

        def fits():
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            for action in page.get_by_role("button").all():
                box = action.bounding_box()
                assert box and box["height"] >= (44 if width < 768 else 40)
                assert box and box["x"] >= 0 and box["x"] + box["width"] <= width

        page.goto(WEB + "/examples")
        if width < 960:
            opener = button("打开导航")
            opener.press("Enter")
            expect(page.get_by_role("dialog", name="主导航")).to_be_visible()
            page.keyboard.press("Escape")
            expect(opener).to_be_focused()
            opener.click()
        else:
            expect(page.get_by_role("complementary")).to_be_visible()
        expect(page.get_by_role("link", name="组件示例")).to_have_attribute(
            "aria-current", "page"
        )
        page.get_by_role("link", name="服务状态").click()
        expect(page.get_by_role("heading", name="服务状态")).to_be_focused()
        if width < 960:
            button("打开导航").click()
        page.get_by_role("link", name="组件示例").press("Enter")
        expect(page).to_have_title("组件示例 · 伍德项目成本管理系统")
        keyword = page.get_by_role("searchbox", name="关键词")
        status = page.get_by_role("combobox", name="状态")
        keyword.fill("样例")
        status.select_option(label="已启用")
        button("查询").click()
        expect(page.get_by_text("共 9 条")).to_be_visible()
        button("下一页").click()
        expect(button("下一页")).to_be_disabled()
        url = page.url
        assert "page=2" in url
        page.reload()
        expect(page).to_have_url(url)
        expect(keyword).to_have_value("样例")
        expect(status).to_have_value("已启用")
        expect(page.locator("tbody tr")).to_have_count(4)
        fits()
        detail = page.get_by_role("button", name="详情 用于检验").first
        detail.click()
        expect(page.get_by_role("dialog")).to_contain_text("编号 15")
        page.keyboard.press("Escape")
        expect(detail).to_be_focused()
        keyword.fill("找不到")
        keyword.press("Enter")
        expect(page.get_by_role("status")).to_have_text("暂无数据")
        page.go_back()
        expect(page).to_have_url(url)
        expect(keyword).to_have_value("样例")
        button("重置").click()
        expect(page.get_by_text("共 18 条")).to_be_visible()
        button("模拟读取失败").click()
        expect(page.get_by_role("status")).to_have_text("正在加载…")
        expect(page.get_by_role("alert")).to_contain_text("demo-read")
        button("重试").click()
        expect(page.get_by_role("table")).to_be_visible()
        button("新增示例").click()
        field = page.get_by_role("textbox", name="名称（必填）")
        expect(field).to_be_focused()
        button("保存").click()
        expect(field).to_have_attribute("aria-invalid", "true")
        field.fill("基础样例 1")
        button("保存").click()
        expect(field).to_have_accessible_description("名称已存在，请更换名称。")
        expect(field).to_have_value("基础样例 1")
        expect(field).to_be_focused()
        fits()
        field.fill("新增虚拟样例")
        field.press("Enter")
        expect(button("新增示例")).to_be_focused()
        expect(page.get_by_role("cell", name="新增虚拟样例", exact=True)).to_have_count(
            1
        )
        fits()
        browser.close()
