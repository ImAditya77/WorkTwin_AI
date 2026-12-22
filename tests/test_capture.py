import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from test_baseline import serve

from apps.api import demos
from apps.api.main import app
from apps.mock_portal.main import create_app
from scripts.generate import generate
from worktwin.capture.recorder import Recorder, allowed


def test_scope():
    assert allowed("http://127.0.0.1:8001/new", "GET")
    for url in [
        "https://example.org/new",
        "http://127.0.0.1:8001/records/secret",
        "http://127.0.0.1:8001/new?secret=yes",
        "http://127.0.0.1:8001.evil/new",
    ]:
        assert not allowed(url, "GET")


def test_sanitized_trace(tmp_path):
    values = generate(tmp_path, 1)[0]["expected"]
    with serve(create_app(tmp_path / "ledger.sqlite")) as url, sync_playwright() as pw:
        rec = Recorder(url)
        browser = pw.chromium.launch()
        page = rec.attach(browser.new_context())
        page.set_default_timeout(4000)
        page.get_by_role("link", name="New invoice").click()
        expect(page.locator("h1")).to_have_text("New invoice")
        rec.capture(page)
        entry = rec.events[-1]
        assert len(entry["controls"]) == 10
        assert entry["image"]
        page.evaluate("""() => {
            const el=document.createElement('input')
            el.type='password'; el.name='vendor'; document.body.append(el)
        }""")
        page.locator("input[type=password]").fill("NeverStoreThis")
        page.locator("input[type=password]").blur()
        for k, v in values.items():
            field = page.locator(f'.grid [name="{k}"]')
            if k == "currency":
                field.select_option(v)
            else:
                field.fill(v)
        page.get_by_role("button", name="Review invoice").click()
        expect(page.locator("h1")).to_have_text("Review invoice")
        rec.capture(page)
        assert rec.events[-1]["target"] == "Review invoice"
        assert rec.events[-1]["image"]
        key = page.locator("input[type=hidden]").input_value()
        trace = json.dumps(rec.snapshot())
        for secret in [
            key,
            values["vendor"],
            values["invoice_number"],
            "NeverStoreThis",
        ]:
            assert secret not in trace
        changes = [e["target"] for e in rec.events if e["action"] == "change"]
        assert changes.count("vendor") == 1
        assert "invoice_number" in changes
        assert any(e["target"] == "review" for e in rec.events)
        page.get_by_role("button", name="Edit").click()
        expect(page.locator("h1")).to_have_text("New invoice")
        rec.capture(page)
        # Identical pixels with and without populated inputs.
        assert rec.events[-1]["image"] == entry["image"]
        rec.stop.set()
        before = rec.snapshot()
        page.get_by_role("link", name="Cancel").click()
        assert rec.snapshot() == before
        browser.close()


def test_dashboard(tmp_path, monkeypatch):
    assert Path("apps/web/dist/index.html").exists(), "Build the web UI before testing"
    with (
        serve(create_app(tmp_path / "ledger.sqlite")) as url,
        serve(app) as dashboard,
        sync_playwright() as pw,
    ):
        rec = Recorder(url)
        monkeypatch.setattr(rec, "launch", lambda driver: driver.chromium.launch())
        monkeypatch.setattr(demos, "recorder", rec)
        monkeypatch.setattr(demos, "folder", tmp_path / "saved")
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(8000)
        page.goto(dashboard + "/#record")
        start = page.get_by_role("button", name="Start recording")
        expect(start).to_be_disabled()

        def post(consent, origin=dashboard):
            return page.request.post(
                dashboard + "/api/demos/start",
                headers={"Origin": origin},
                data={"consent": consent},
            )

        assert post(False).status == 400
        assert post(True, url).status == 403
        for action in ["Discard", "Save demonstration"]:
            page.get_by_role("checkbox").check()
            start.click()
            expect(page.get_by_text("Recording the test portal")).to_be_visible(
                timeout=12000
            )
            assert post(True).status == 409
            expect(page.get_by_text("Opened Invoices", exact=False)).to_be_visible()
            page.get_by_role("button", name="Stop recording").click()
            expect(page.get_by_text("Play timeline")).to_be_visible(timeout=10000)
            page.get_by_role("button", name=action).click()
            expect(start).to_be_disabled()
            if action == "Discard":
                assert not demos.folder.exists()
        page.get_by_text("Invoice entry ·", exact=False).click()
        page.get_by_role("button", name="Play timeline").click()
        expect(page.get_by_text("Back to recordings")).to_be_visible()
        assert len(list(demos.folder.glob("*.json"))) == 1
        browser.close()
