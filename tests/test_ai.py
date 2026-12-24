import json
from uuid import uuid4

import httpx
import pytest
from playwright.sync_api import expect, sync_playwright
from test_baseline import serve
from test_studio import EVENTS

from apps.api import demos, studio
from apps.api.main import app
from scripts.generate import generate
from worktwin.models.chat import LOCAL_URL, provider
from worktwin.models.review import supported_category
from worktwin.planner.invoice import interpret, steps


@pytest.fixture
def local(monkeypatch):
    monkeypatch.setenv("WORKTWIN_MODEL_URL", LOCAL_URL)
    monkeypatch.setenv("WORKTWIN_MODEL", "test-local")
    monkeypatch.setenv("WORKTWIN_MODEL_KEY", "never-send")
    calls = []
    answer = {}

    def respond(url, **kwargs):
        assert url == LOCAL_URL and not kwargs["headers"]
        assert not kwargs["trust_env"] and not kwargs["follow_redirects"]
        body = kwargs["json"]
        assert body["response_format"]["type"] == "json_schema"
        calls.append(json.loads(body["messages"][1]["content"]))
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "choices": [{"message": {"content": json.dumps(answer)}}],
                "usage": {"total_tokens": 85},
            },
        )

    monkeypatch.setattr(httpx, "post", respond)
    return calls, answer


def test_sequence(local):
    calls, answer = local
    answer.update(sequence="last_edit")
    plan = interpret(uuid4().hex, EVENTS[:-2] + [EVENTS[1]] + EVENTS[-2:], True)
    assert plan.strategy == "local_llm" and plan.order[:2] == [
        "invoice_number",
        "vendor",
    ]
    assert steps(plan)[-3]["action"] == "require_approval"
    assert len(calls) == 1 and "private" not in str(calls)
    answer.update(action="submit")
    with pytest.raises(ValueError):
        interpret(uuid4().hex, EVENTS, True)


def test_review(local, tmp_path, monkeypatch):
    calls, answer = local
    sample = generate(tmp_path, 2)[1]
    fields = sample["expected"]
    content = (tmp_path / sample["file"]).read_bytes()
    db = studio.database(tmp_path / "audit.sqlite")
    monkeypatch.setattr(studio, "engine", db)

    def preview(enabled=True, pdf=content):
        return client.post(
            "/api/studio/extract",
            files={"file": ("test.pdf", pdf)},
            data={"ai": "local"} if enabled else {},
        )

    with (
        serve(app) as url,
        httpx.Client(base_url=url, headers={"Origin": url}) as client,
    ):
        assert preview(False).json() == {"fields": fields, "issues": []}
        assert preview(pdf=b"bad").status_code == 422
        assert not calls
        answer.update(category="services", payable="total")
        result = preview().json()
        assert result["fields"] == fields and result["review"]["usage"]["tokens"] == 85
        assert calls == [
            {k: fields[k] for k in ("description", "subtotal", "tax", "total")}
        ]
        for change in (
            {"payable": "tax"},
            {"category": "approve"},
            {"extra": "submit"},
        ):
            answer.clear()
            answer.update({"category": "services", "payable": "total"} | change)
            assert preview().status_code == 422
        monkeypatch.setenv("WORKTWIN_MODEL_URL", "http://example.invalid")
        assert provider() is None and preview().status_code == 409
        assert len(calls) == 4
    with db.connect() as conn:
        events = conn.exec_driver_sql(
            "SELECT outcome,tokens FROM model_events ORDER BY rowid"
        ).all()
        assert events == [("accepted", 85)] + [("blocked", None)] * 3
    db.dispose()


def test_ai_studio(local, tmp_path, monkeypatch):
    calls, answer = local
    db = studio.database(tmp_path / "studio.sqlite")
    monkeypatch.setattr(studio, "engine", db)
    monkeypatch.setattr(demos, "folder", tmp_path)
    demo = uuid4().hex
    (tmp_path / f"{demo}.json").write_text(json.dumps({"events": EVENTS}))
    sample = generate(tmp_path, 2)[1]
    answer.update(category="services", payable="total")
    with serve(app) as url, sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.goto(url + "/#studio")
        page.get_by_label("Send description").check()
        page.get_by_label("Upload synthetic PDF").set_input_files(
            tmp_path / sample["file"]
        )
        expect(page.get_by_text("AI suggestion", exact=False)).to_be_visible()
        page.get_by_label("Total amount", exact=True).fill("0")
        expect(page.get_by_text("AI suggestion", exact=False)).to_have_count(0)
        answer.clear()
        answer.update(sequence="first_edit")
        page.get_by_label("Send action names").check()
        page.get_by_role("button", name="Generate draft").click()
        expect(page.get_by_text("test-local", exact=False)).to_be_visible()
        expect(page.get_by_role("button", name="Approve workflow")).to_be_disabled()
        assert len(calls) == 2
        browser.close()
    db.dispose()


@pytest.mark.parametrize(
    ("description", "category", "expected"),
    [
        ("Hotel accommodation", "goods", "unknown"),
        ("Train tickets", "services", "unknown"),
        ("Software and travel", "software", "unknown"),
        ("Unknown expense", "goods", "unknown"),
        ("Paperwork", "goods", "unknown"),
        ("Annual software license", "software", "software"),
        ("Airfare", "travel", "travel"),
    ],
)
def test_category_evidence(description, category, expected):
    assert supported_category(description, category) == expected
