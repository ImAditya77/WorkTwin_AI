import json
import time
from uuid import uuid4

import httpx
import pytest
from playwright.sync_api import expect, sync_playwright
from test_baseline import serve
from test_studio import EVENTS

from apps.api import runs, studio
from apps.api.main import app
from apps.mock_portal.main import create_app
from scripts.generate import generate
from worktwin.executor.ledger import Pause
from worktwin.orchestrator.run import FINISHED, Job, Runs
from worktwin.planner.invoice import interpret


def test_checkpoint_limits_and_restart(tmp_path):
    path = tmp_path / "limits.sqlite"
    runs_db = Runs(path)
    version = {"plan": interpret(uuid4().hex, EVENTS), "id": uuid4().hex, "version": 2}
    job = Job(runs_db, version, {}, {})
    job.log("running", "Test")
    assert not job.authorize_write()
    for _ in range(40):
        job.action("Enter vendor")
    with pytest.raises(Pause):
        job.action("Too many steps")
    assert runs_db.read()["actions"] == 40
    job.log("submitting", "Simulated interruption")
    restarted = Runs(path)
    assert restarted.read()["state"] == "paused"
    assert restarted.active is None


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    db = studio.database(tmp_path / "workflow.sqlite")
    monkeypatch.setattr(studio, "engine", db)
    key = uuid4().hex
    plan = interpret(uuid4().hex, EVENTS)
    studio.append(key, 1, "draft", plan)
    studio.append(key, 2, "approved", plan)
    row = generate(tmp_path, 1)[0]
    pdf = (tmp_path / row["file"]).read_bytes()
    with serve(create_app(tmp_path / "ledger.sqlite")) as ledger:
        local = Runs(tmp_path / "audit.sqlite", ledger)
        monkeypatch.setattr(runs, "runs", local)
        with (
            serve(app) as url,
            httpx.Client(
                base_url=url, headers={"Origin": url}, trust_env=False
            ) as client,
        ):
            yield client, ledger, key, pdf, row["expected"]
    db.dispose()


def test_operator_screen(sandbox):
    client, ledger, _, pdf, fields = sandbox
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(10000)
        page.goto(str(client.base_url).rstrip("/") + "/#runs")
        page.get_by_label("Upload run invoice").set_input_files(
            {"name": "sample.pdf", "mimeType": "application/pdf", "buffer": pdf}
        )

        def click(label):
            page.get_by_role("button", name=label, exact=True).click()

        click("Start run")
        expect(page.get_by_text("Review submission", exact=True)).to_be_visible(
            timeout=20000
        )
        click("Edit")
        page.get_by_label("Description", exact=True).fill("Corrected")
        click("Validate changes")
        click("Start run")
        expect(page.get_by_text("Review submission", exact=True)).to_be_visible(
            timeout=20000
        )
        page.reload()
        expect(page.get_by_role("button", name="Approve and submit")).to_be_disabled()
        assert "0 saved" in client.get(ledger).text
        page.get_by_role("checkbox").check()
        click("Approve and submit")
        expect(page.get_by_text("Saved record verified")).to_be_visible(timeout=20000)
        assert client.get("/api/runs").json()["actual"] == fields | {
            "description": "Corrected"
        }
        browser.close()


def wait(client, state):
    for _ in range(250):
        data = client.get("/api/runs").json()
        if data["state"] == state:
            return data
        if data["state"] in FINISHED:
            break
        time.sleep(0.08)
    pytest.fail(str(data["events"][-3:]))


def test_gates(sandbox):
    client, ledger, key, pdf, fields = sandbox

    def start(version=2):
        return client.post(
            "/api/runs",
            files={"file": ("invoice.pdf", pdf)},
            data={"workflow": key, "version": version, "fields": json.dumps(fields)},
        )

    def count(value):
        assert f"{value} saved" in client.get(ledger).text

    assert start(1).status_code == 409
    for decision in ["reject", "cancel", "edit", "approve"]:
        assert start().status_code == 200
        data = wait(client, "awaiting_approval")
        assert data["portal"] == fields
        count(0)
        assert start().status_code == 409
        endpoint = "/api/runs/" + data["id"] + "/decision"
        assert (
            client.post(
                endpoint, json={"choice": "approve", "review": "stale"}
            ).status_code
            == 409
        )
        payload = {"choice": decision, "review": data["review"]}
        assert client.post(endpoint, json=payload).status_code == 200
        assert client.post(endpoint, json=payload).status_code == 409
        if decision == "approve":
            outcome = wait(client, "completed")
            assert outcome["actions"] <= 40
            assert outcome["actual"] == fields
            assert client.get("/api/runs/" + data["id"] + "/source").content == pdf
        else:
            wait(client, "rejected" if decision == "reject" else "cancelled")
            count(0)
    count(1)
    assert start().status_code == 200
    wait(client, "paused")
    count(1)
