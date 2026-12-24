import json
import time
from uuid import uuid4

import httpx
import pytest
from fastapi.responses import JSONResponse, Response
from playwright.sync_api import expect, sync_playwright
from test_baseline import serve
from test_studio import EVENTS

from apps.api import runs, studio
from apps.api.main import app
from apps.mock_portal.main import create_app
from scripts.generate import generate
from scripts.variations import document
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
def scenario():
    return {}


@pytest.fixture
def sandbox(tmp_path, monkeypatch, scenario):
    db = studio.database(tmp_path / "workflow.sqlite")
    monkeypatch.setattr(studio, "engine", db)
    key = uuid4().hex
    plan = interpret(uuid4().hex, EVENTS)
    studio.append(key, 1, "draft", plan)
    studio.append(key, 2, "approved", plan)
    row = generate(tmp_path, 1)[0]
    pdf = (tmp_path / row["file"]).read_bytes()
    portal = create_app(tmp_path / "ledger.sqlite")

    @portal.middleware("http")
    async def perturb(request, call_next):
        result = await call_next(request)
        path = request.url.path
        if path == "/decision":
            scenario["writes"] = scenario.get("writes", 0) + 1
            if scenario.get("lost"):
                return Response(status_code=503)
        if path.startswith("/records/") and scenario.get("offline"):
            return Response(status_code=503)
        if path.startswith("/records/") and scenario.get("mismatch"):
            return JSONResponse(row["expected"] | {"total": "0.00"})
        replacements = scenario.get("replacements", {})
        if replacements and path in {"/new", "/review"}:
            body = b"".join([part async for part in result.body_iterator])
            for old, new in replacements.items():
                body = body.replace(old.encode(), new.encode())
            return Response(body, media_type="text/html")
        return result

    with serve(portal) as ledger:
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


def test_mismatch_panel(sandbox, scenario):
    client, *_ = sandbox
    scenario.update(mismatch=True)
    assert begin(sandbox).is_success
    assert approve(client, wait(client, "awaiting_approval")).is_success
    paused = wait(client, "paused")
    assert paused["failure"] == "mismatch"
    assert paused["evidence"][0]["differences"] == ["total"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.goto(str(client.base_url).rstrip("/") + "/#runs")
        expect(page.get_by_text("Record differs", exact=False)).to_be_visible()
        expect(page.locator("td.changed")).to_have_text("0.00")
        scenario["mismatch"] = False
        page.get_by_role("button", name="Recheck saved record").click()
        expect(page.get_by_text("Saved record verified")).to_be_visible()
        expect(page.get_by_text("All fields match", exact=False)).to_be_visible()
        assert scenario["writes"] == 1
        browser.close()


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


def begin(sandbox):
    client, _, key, pdf, fields = sandbox
    return client.post(
        "/api/runs",
        files={"file": ("invoice.pdf", pdf)},
        data={"workflow": key, "version": 2, "fields": json.dumps(fields)},
    )


def recover(client, data, mode):
    return client.post(
        "/api/runs/" + data["id"] + "/recover",
        json={"pause_id": data["pause_id"], "mode": mode},
    )


def approve(client, data):
    return client.post(
        "/api/runs/" + data["id"] + "/decision",
        json={"choice": "approve", "review": data["review"]},
    )


def test_recover_renamed_fields_and_lost_receipt(sandbox, scenario):
    client, ledger, *_ = sandbox
    scenario.update(
        replacements={
            "Vendor name": "Supplier name",
            "Review invoice": "Check invoice",
        },
        lost=True,
    )
    assert begin(sandbox).is_success
    data = wait(client, "awaiting_approval")
    assert any("Supplier name" in e["message"] for e in data["events"])
    assert approve(client, data).is_success
    done = wait(client, "completed")
    assert not done["confirmation"]
    assert done["evidence"][0]["status"] == "matched"
    assert scenario["writes"] == 1 and "1 saved" in client.get(ledger).text


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"Review invoice": "Proceed"}, "review_control"),
        ({'name="vendor"': 'name="vendor_other"'}, "missing_control"),
        ({"</label>": "</label><input name='vendor'>"}, "ambiguous_control"),
    ],
)
def test_control_recovery(sandbox, scenario, change, reason):
    client, *_ = sandbox
    scenario["replacements"] = change
    assert begin(sandbox).is_success
    paused = wait(client, "paused")
    assert paused["failure"] == reason
    assert not scenario.get("writes")
    scenario.clear()
    assert recover(client, paused, "resume").is_success
    assert recover(client, paused, "resume").status_code == 409
    data = wait(client, "awaiting_approval")
    assert data["actions"] > paused["actions"]
    assert approve(client, data).is_success
    assert wait(client, "completed")["id"] == paused["id"]


def test_new_approval_after_control_change(sandbox, scenario):
    client, *_ = sandbox
    scenario["replacements"] = {"Approve and submit": "Save now"}
    assert begin(sandbox).is_success
    first = wait(client, "awaiting_approval")
    assert approve(client, first).is_success
    paused = wait(client, "paused")
    assert paused["failure"] == "submit_control"
    scenario.clear()
    assert recover(client, paused, "resume").is_success
    second = wait(client, "awaiting_approval")
    assert second["review"] != first["review"]
    assert approve(client, first).status_code == 409
    assert approve(client, second).is_success
    wait(client, "completed")
    assert scenario["writes"] == 1


def test_uncertain_submission(sandbox, scenario):
    client, *_ = sandbox
    scenario.update(offline=True, lost=True)
    assert begin(sandbox).is_success
    assert approve(client, wait(client, "awaiting_approval")).is_success
    pending = wait(client, "paused")
    assert pending["recovery"] == "verify"
    assert pending["evidence"][0]["http_status"] == 503
    assert begin(sandbox).status_code == 409
    assert recover(client, pending, "resume").status_code == 409
    scenario["offline"] = False
    assert recover(client, pending, "verify").is_success
    final = wait(client, "completed")
    assert len(final["evidence"]) == 2 and scenario["writes"] == 1
    assert final["elapsed"] > pending["elapsed"]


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


def test_combined_changes(sandbox, scenario):
    client, ledger, key, _, fields = sandbox
    scenario["replacements"] = {
        "Vendor name": "SUPPLIER:",
        "Invoice date": "Date   issued :",
        "Due date": "DUE BY:",
        "Currency": "INVOICE CURRENCY:",
        "Total amount": "GRAND TOTAL:",
        "Review invoice": "Check invoice",
    }
    pdf = document(fields, "columns", 19)
    assert begin((client, ledger, key, pdf, fields)).is_success
    data = wait(client, "awaiting_approval")
    assert data["portal"] == fields and not scenario.get("writes")
    assert approve(client, data).is_success
    assert wait(client, "completed")["evidence"][0]["status"] == "matched"
    assert scenario["writes"] == 1


@pytest.mark.parametrize(
    "change",
    [
        {"</span><b>": '</span></div><div class="row"><b>'},
        {"<span>Tax amount": "<span hidden>Tax amount"},
        {"<span>Vendor name": "<span>Supplier (estimated)"},
        {"<span>Total amount": "<span>Net amount"},
    ],
)
def test_malformed_review_stops_before_approval(sandbox, scenario, change):
    client, *_ = sandbox
    scenario["replacements"] = change
    assert begin(sandbox).is_success
    assert wait(client, "paused")["failure"] == "review_changed"
    assert not scenario.get("writes")
