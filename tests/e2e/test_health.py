import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import urlopen

import pytest
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
API = "http://127.0.0.1:8000"
WEB = "http://127.0.0.1:5173"
HEALTH = "/api/v1/health"


@contextmanager
def server(command, directory, url):
    env = {**os.environ, "APP_ENV": "development", "API_PROXY_TARGET": API}
    process = subprocess.Popen(command, cwd=ROOT / directory, env=env)
    try:
        deadline = monotonic() + 30
        while process.poll() is None:
            try:
                with urlopen(url, timeout=1) as response:
                    if response.status == 200:
                        break
            except (URLError, TimeoutError):
                pass
            if monotonic() >= deadline:
                pytest.fail(f"服务启动超时 {url}")
            sleep(0.2)
        else:
            pytest.fail(f"服务意外退出 {url} ({process.returncode})")
        yield
    finally:
        process.terminate()
        process.wait(timeout=10)


def backend():
    return server(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", "8000"],
        "backend",
        API + HEALTH,
    )


@pytest.mark.parametrize("mode", ["dev", "preview"])
def test_health_and_recovery(mode, isolated_api):
    vite = ["node", "node_modules/vite/bin/vite.js"]
    if mode == "preview":
        vite.extend(["preview", "--port", "5173", "--strictPort"])
    with server(vite, "frontend", WEB), sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 360, "height": 740})
        status = page.get_by_role("status")
        with backend():
            docs = page.request.get(API + "/docs")
            assert docs.status == 200
            assert "/openapi.json" in docs.text()
            ready = page.request.get(WEB + "/api/v1/ready")
            assert ready.status == 200
            assert ready.json() == {"status": "ready"}
            with page.expect_response(WEB + HEALTH) as result:
                page.goto(WEB)
            assert result.value.status == 200
            assert result.value.json() == {"status": "ok"}
            expect(status).to_have_text("运行正常 · ok")

        page.get_by_role("button", name="重新检查").click()
        expect(status).to_have_text("连接失败")
        expect(page.get_by_role("alert")).to_contain_text("无法连接后端服务")
        with backend():
            with page.expect_response(WEB + HEALTH) as retry:
                page.get_by_role("button", name="重试").click()
            assert retry.value.status == 200
            expect(status).to_have_text("运行正常 · ok")
            expect(page.get_by_role("alert")).to_have_count(0)
        browser.close()
