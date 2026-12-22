import socket
import time
from contextlib import contextmanager
from threading import Thread

import pdfplumber
import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright

from apps.mock_portal.main import create_app
from scripts.generate import generate
from worktwin.schemas.invoice import LABELS, Invoice


@contextmanager
def serve(app):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started
            yield f"http://127.0.0.1:{sock.getsockname()[1]}"
        finally:
            server.should_exit = True
            thread.join(5)


def test_documents(tmp_path):
    rows = generate(tmp_path, 5)
    assert len({r["template"] for r in rows}) == 5
    for row in rows:
        with pdfplumber.open(tmp_path / row["file"]) as pdf:
            content = pdf.pages[0].extract_text()
        assert all(v in content for v in row["expected"].values())


def test_browser(tmp_path):
    values = generate(tmp_path, 1)[0]["expected"]
    with serve(create_app(tmp_path / "test.sqlite")) as url, sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.goto(url)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        def fill():
            page.get_by_role("link", name="New invoice").click()
            for k, v in values.items():
                field = page.get_by_label(LABELS[k], exact=True)
                if k == "currency":
                    page.get_by_role("combobox", name="Currency").select_option(v)
                else:
                    field.fill(v)
            click("Review invoice")

        for action in ["Cancel", "Reject"]:
            fill()
            click(action)
            expect(page.get_by_text("0 saved")).to_be_visible()
        fill()
        key = page.locator("[name=draft_id]").input_value()

        def approve(key):
            return page.request.post(
                url + "/decision",
                headers={"Origin": url},
                form={"decision": "approve", "draft_id": key},
            )

        assert page.request.get(url + "/records/" + key).status == 404
        click("Edit")
        assert approve(key).status == 409
        click("Review invoice")
        key = page.locator("[name=draft_id]").input_value()
        # This click represents the operator in an isolated test only.
        click("Approve and submit")
        expect(page.get_by_text("Invoice saved", exact=True)).to_be_visible()
        assert page.request.get(url + "/records/" + key).json() == values
        assert approve(key).status == 409
        page.goto(url)
        fill()
        expect(page.get_by_role("alert")).to_contain_text("Duplicate")
        page.goto(url)
        expect(page.get_by_text("1 saved")).to_be_visible()
        browser.close()


@pytest.mark.parametrize(
    "change",
    [
        {"currency": "GBP"},
        {"tax": "-1"},
        {"total": "0"},
        {"due_date": "2020-01-01"},
        {"vendor": " "},
    ],
)
def test_validation(tmp_path, change):
    values = generate(tmp_path, 1)[0]["expected"]
    with pytest.raises(ValueError):
        Invoice.model_validate(values | change)
