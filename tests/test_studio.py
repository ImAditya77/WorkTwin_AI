import json
from uuid import uuid4

import httpx
import pytest
from playwright.sync_api import expect, sync_playwright
from test_baseline import serve

from apps.api import demos, studio
from apps.api.main import app
from scripts.generate import generate
from worktwin.extraction.invoice import extract, validate
from worktwin.planner.invoice import interpret, steps
from worktwin.schemas.invoice import LABELS

EVENTS = [
    {"action": "navigate", "target": "New invoice", "image": "private-image"},
    {"action": "change", "target": "vendor", "value": "private-value"},
    {"action": "change", "target": "vendor"},
    {"action": "click", "target": "review"},
    {"action": "change", "target": "invoice_number"},
    {"action": "click", "target": "review"},
    {"action": "navigate", "target": "Review invoice"},
    {"action": "click", "target": "approve"},
]


def test_five_layouts(tmp_path):
    for r in generate(tmp_path, 15):
        parsed = extract((tmp_path / r["file"]).read_bytes())
        assert parsed == {"fields": r["expected"], "issues": []}
    assert validate(r["expected"] | {"total": "0"})["issues"]
    with pytest.raises(ValueError):
        extract(b"not a PDF")


def test_plan():
    key = uuid4().hex
    plan = interpret(key, EVENTS)
    assert plan.observed == ["vendor", "invoice_number"]
    assert set(plan.order) == set(LABELS)
    assert [s["action"] for s in steps(plan)][-4:] == [
        "review",
        "require_approval",
        "submit",
        "verify",
    ]
    with pytest.raises(ValueError):
        interpret(key, EVENTS[:4])


def test_hosted(monkeypatch):
    monkeypatch.setenv("WORKTWIN_MODEL", "test")
    monkeypatch.setenv("WORKTWIN_MODEL_URL", "https://example.invalid/model")
    monkeypatch.setenv("WORKTWIN_MODEL_KEY", "test")
    reply = {"order": list(reversed(LABELS))}

    def model(url, **kwargs):
        assert "private" not in json.dumps(kwargs["json"])
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "choices": [{"message": {"content": json.dumps(reply)}}],
                "usage": {"total_tokens": 90},
            },
        )

    monkeypatch.setattr(httpx, "post", model)
    plan = interpret(uuid4().hex, EVENTS, True)
    assert plan.order == reply["order"] and plan.usage["tokens"] == 90
    reply["order"][0] = "submit"
    with pytest.raises(ValueError):
        interpret(uuid4().hex, EVENTS, True)


def test_studio(tmp_path, monkeypatch):
    db = studio.database(tmp_path / "versions.sqlite")
    monkeypatch.setattr(studio, "engine", db)
    monkeypatch.setattr(demos, "folder", tmp_path)
    demo = uuid4().hex
    (tmp_path / f"{demo}.json").write_text(json.dumps({"events": EVENTS}))
    sample = generate(tmp_path / "pdfs", 1)[0]
    with serve(app) as url, sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.goto(url + "/#studio")

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        page.get_by_label("Upload synthetic PDF").set_input_files(
            tmp_path / "pdfs" / sample["file"]
        )
        expect(page.get_by_text("Invoice validated")).to_be_visible()
        total = page.get_by_label("Total amount", exact=True)
        total.fill("0")
        click("Validate changes")
        expect(page.get_by_role("alert")).to_contain_text("Total")
        total.fill(sample["expected"]["total"])
        click("Validate changes")
        expect(page.get_by_text("Invoice validated")).to_be_visible()
        click("Generate draft")
        click("Move Vendor name down")
        click("Save revised draft")
        expect(page.get_by_text("DRAFT · V2 · LOCAL")).to_be_visible()
        expect(page.get_by_role("button", name="Approve workflow")).to_be_disabled()
        page.get_by_role("checkbox").check()
        click("Approve workflow")
        expect(page.get_by_text("Approved workflow", exact=True)).to_be_visible()
        path = url + "/api/studio"
        versions = page.request.get(path).json()["versions"]
        assert [v["state"] for v in versions] == ["approved", "draft", "draft"]
        assert sample["expected"]["vendor"] not in json.dumps(versions)
        assert versions[0]["plan"] == versions[1]["plan"]
        assert versions[0]["plan"]["order"][0] == "invoice_number"
        key = versions[0]["id"]

        def update(action, data):
            return page.request.post(
                f"{path}/{key}/{action}", headers={"Origin": url}, data=data
            ).status

        assert update("2/approve", {"approve": True}) == 409
        assert (
            update("3/edit", {"order": list(LABELS), "name": "Draft", "steps": []})
            == 422
        )
        assert update("3/edit", {"order": list(LABELS), "name": "Draft"}) == 200
        assert update("4/approve", {"approve": False}) == 409
        assert page.request.get(path).json()["versions"][1] == versions[0]
        browser.close()
    db.dispose()
