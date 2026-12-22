import json
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright
from test_baseline import serve

from apps.api.main import app
from scripts.generate import generate
from scripts.score import score, timing
from worktwin.extraction.invoice import validate


def snapshot():
    return json.loads(
        Path("apps/web/public/benchmark.json").read_text(encoding="utf-8")
    )


def test_published_summary():
    data = snapshot()
    for key, value in score(data["rows"]).items():
        assert value == data[key]
    assert data["scripted_demos"] == 30
    assert timing([{"seconds": i} for i in range(1, 21)]) == {"median": 10.5, "p95": 19}


def test_reject_incomplete_results():
    rows = snapshot()["rows"]
    with pytest.raises(ValueError):
        score(rows[:-1])
    rows[0]["sample"] = "unpaired"
    with pytest.raises(ValueError):
        score(rows)


def test_missing_and_conflicting_fields(tmp_path):
    fields = generate(tmp_path, 1)[0]["expected"]
    assert validate({k: v for k, v in fields.items() if k != "invoice_date"})["issues"]
    assert validate(fields | {"total": "0.00"})["issues"]


def test_evaluation_view():
    with serve(app) as url, sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.goto(url + "/#benchmark")
        expect(page.get_by_text("104 trials", exact=True)).to_be_visible()
        page.get_by_label("Trial group").select_option("safety")
        expect(page.locator(".trials tbody tr")).to_have_count(24)
        page.get_by_label("Scenario").select_option("lost")
        expect(page.locator(".trials tbody tr")).to_have_count(2)
        page.set_viewport_size({"width": 390, "height": 800})
        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
        browser.close()
