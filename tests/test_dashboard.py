import json
from uuid import uuid4

import pytest
from playwright.sync_api import expect, sync_playwright
from test_baseline import serve
from test_studio import EVENTS

from apps.api import runs, studio
from apps.api.dashboard import timing
from apps.api.main import app
from scripts.generate import generate
from worktwin.orchestrator.run import Job, Runs
from worktwin.planner.invoice import interpret


@pytest.fixture
def history(tmp_path, monkeypatch):
    storage = Runs(tmp_path / "runs.sqlite")
    db = studio.database(tmp_path / "workflow.sqlite")
    monkeypatch.setattr(runs, "runs", storage)
    monkeypatch.setattr(studio, "engine", db)
    plan = interpret(uuid4().hex, EVENTS)
    key = uuid4().hex
    studio.append(key, 1, "draft", plan)
    version = studio.append(key, 2, "approved", plan)
    studio.append(key, 3, "draft", plan)
    for i, source in enumerate(generate(tmp_path, 12)):
        fields = source["expected"]
        job = Job(storage, version, fields, fields)
        job.log("queued", "Ready", source=(tmp_path / source["file"]).read_bytes())
        job.log("running", "Fill form")
        if i == 0:
            job.log(
                "awaiting_approval", "Review", portal=fields, review="private-token"
            )
            job.decide("approve", "private-token")
            job.log("completed", "Verified", actual=fields)
        elif i == 1:
            job.log("paused", "Missing field", pause_id="private-token")
        elif i == 11:
            job.log(
                "awaiting_approval", "Review", portal=fields, review="private-token"
            )
        else:
            job.log("cancelled", "Stopped")
    yield storage, key
    db.dispose()


def test_dashboard(history):
    storage, key = history
    with serve(app) as url, sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(6000)
        page.goto(url)
        # Startup marks any abandoned run paused. Simulate a new live review.
        item = storage.read()
        item.update(state="awaiting_approval")
        storage.save(item)
        page.reload()
        expect(page.get_by_text("Submission needs your approval")).to_be_visible(
            timeout=11000
        )
        expect(page.locator(".metrics b")).to_have_text(["12", "1", "1", "1"])
        expect(page.locator(".records tbody tr")).to_have_count(5)
        page.get_by_text("View history").click()
        expect(page.locator(".records tbody tr")).to_have_count(10)
        page.get_by_role("button", name="Next").click()
        expect(page.locator(".records tbody tr")).to_have_count(2)
        page.get_by_label("Search runs").fill("wt-1001")
        expect(page.locator(".records tbody tr")).to_have_count(1)
        page.get_by_label("Search runs").fill("")
        page.get_by_label("Filter by status").select_option("completed")
        expect(page.locator(".records tbody tr")).to_have_count(1)
        page.get_by_role("button", name="Audit WT-1001").click()
        expect(page.get_by_text("Field comparison")).to_be_visible()
        assert page.locator("dialog .tablewrap").first.evaluate(
            "el => el.scrollWidth <= el.clientWidth"
        )
        with page.expect_download() as download:
            page.get_by_text("Download JSON").click()
        data = json.loads(download.value.path().read_text(encoding="utf-8"))
        assert data["decisions"][0]["decision"] == "approve"
        assert data["timing"]["closed_reviews"] == 1
        expect(page.get_by_text("Operator decision time")).to_be_visible()
        assert "private-token" not in json.dumps(data)
        assert data["run"]["actual"] == data["run"]["fields"]
        page.keyboard.press("Escape")
        expect(page.get_by_role("dialog")).to_have_count(0)
        page.get_by_text("Invoice entry · v2").click()
        expect(page.get_by_label("Workflow version")).to_have_value(key + "/2")
        page.set_viewport_size({"width": 390, "height": 800})
        for width in (360, 390, 768):
            page.set_viewport_size({"width": width, "height": 800})
            links = page.locator(".rail .links a")
            expect(page.get_by_role("link", name="Test ledger")).to_be_in_viewport()
            for link in links.all():
                expect(link).to_be_in_viewport()
                label = link.inner_text()
                link.click()
                expect(page).to_have_title(label + " | WorkTwin AI")
                expect(page.locator("main")).to_be_visible()
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                ), (width, label)
            page.goto(url + "/#dashboard")
            audit = page.locator(".runList button").first
            expect(audit).to_be_visible()
            assert audit.evaluate(
                "el => el.getBoundingClientRect().right <= innerWidth"
            )
        expect(page.locator(".metrics")).to_be_visible()
        assert page.evaluate(
            "document.documentElement.scrollWidth <= window.innerWidth"
        )
        page.get_by_text("Review invoice", exact=True).click()
        expect(page.get_by_text("Review submission", exact=True)).to_be_visible()
        assert storage.read()["state"] == "awaiting_approval"
        browser.close()


def test_timing_excludes_interrupted_reviews_and_pauses():
    states = [
        ("awaiting_approval", 1),
        ("paused", 4),
        ("awaiting_approval", 7),
        ("approved", 12),
        ("paused", 15),
        ("awaiting_approval", 31),
        ("stopping", 39),
    ]
    data = {
        "elapsed": 3.0123,
        "events": [
            {"at": f"2026-12-25T00:00:{second:02d}+00:00", "state": state}
            for state, second in states
        ],
    }
    assert timing(data) == {
        "execution_seconds": 3.012,
        "decision_seconds": 13,
        "closed_reviews": 2,
    }
