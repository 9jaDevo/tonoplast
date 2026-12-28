"""Optional Chromium regressions against the built Cockpit SPA.

Run after `cd frontend && npm run build`, with Playwright and Chromium installed.
"""
from __future__ import annotations

import os
import socket
import threading
import time

import pytest
import uvicorn

from tonoplast.api.server import create_app

playwright = pytest.importorskip("playwright.sync_api")


@pytest.fixture
def page(tmp_path):
    app = create_app(data_dir=str(tmp_path / "workspace"), db_path=":memory:", demo_mode=False, shared=False)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 15
            while not server.started and time.monotonic() < deadline:
                time.sleep(0.05)
            assert server.started
            with playwright.sync_playwright() as pw:
                path = os.environ.get("TONOPLAST_TEST_CHROMIUM")
                try:
                    browser = pw.chromium.launch(executable_path=path)
                except playwright.Error as exc:
                    if not path and "Executable doesn't exist" in str(exc):
                        pytest.skip("Install Chromium with playwright install chromium")
                    raise
                try:
                    page = browser.new_page(viewport={"width": 1440, "height": 1000})
                    page.goto(f"http://127.0.0.1:{port}")
                    page.get_by_role("button", name="Import CSV or XLSX into PURCHASE_ORDER_LINES").click()
                    yield page
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=15)


def test_reupload_same_source_file(page, tmp_path):
    csv = tmp_path / "orders.csv"
    csv.write_text("Doc Ref,Part Code,Qty Ordered,Due Date\n0009901,000SKU1,300,20.11.2026\n")
    picker = page.locator('input[type="file"][accept*=".csv"]').first
    picker.set_input_files(csv)
    playwright.expect(page.get_by_text("orders.csv • 1 row(s) detected")).to_be_visible()
    playwright.expect(picker).to_have_value("")
    with csv.open("a") as f:
        f.write("0009902,000SKU2,100,21.11.2026\n")
    picker.set_input_files(csv)
    playwright.expect(page.get_by_text("orders.csv • 2 row(s) detected")).to_be_visible()


def test_reupload_same_file_from_dropzone_after_failure(page, tmp_path):
    csv = tmp_path / "orders.csv"
    csv.write_text("")
    picker = page.locator('input[type="file"][accept*=".csv"]').last
    with page.expect_response(lambda res: "/ingest/PURCHASE_ORDER_LINES/preview" in res.url) as response:
        picker.set_input_files(csv)
    assert response.value.status == 400
    playwright.expect(picker).to_have_value("")
    csv.write_text("Doc Ref,Part Code,Qty Ordered,Due Date\n0009901,000SKU1,300,20.11.2026\n")
    picker.set_input_files(csv)
    playwright.expect(page.get_by_text("orders.csv • 1 row(s) detected")).to_be_visible()


def test_reupload_same_mapping_profile(page, tmp_path):
    profile = tmp_path / "mapping.json"
    profile.write_text("{}")
    picker = page.locator('input[type="file"][accept=".json"]')
    picker.set_input_files(profile)
    playwright.expect(page.get_by_role("button", name="Clear (mapping.json)")).to_be_visible()
    playwright.expect(picker).to_have_value("")
    picker.set_input_files(profile)
    playwright.expect(picker).to_have_value("")


def test_repeat_explorer_selection_after_manual_change(page):
    page.locator("main").get_by_role("button").filter(has_text="ITEM_MASTER").click()
    playwright.expect(page.get_by_role("link", name="CSV Template")).to_have_attribute("href", "/api/v1/templates/ITEM_MASTER?format=csv")
    page.get_by_role("button", name="Import CSV or XLSX into PURCHASE_ORDER_LINES").click()
    playwright.expect(page.get_by_role("link", name="CSV Template")).to_have_attribute("href", "/api/v1/templates/PURCHASE_ORDER_LINES?format=csv")
