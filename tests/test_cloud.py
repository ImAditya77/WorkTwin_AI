"""Run the authenticated edge on temporary ports and synthetic storage only."""

import re
import secrets

import httpx
import pytest
from test_baseline import serve

from apps.api import studio
from apps.api.main import app
from apps.mock_portal.main import create_app
from scripts.cloud import Gateway, prepare_storage
from scripts.generate import generate

HOST = "workspace.example.test"
HEADERS = {"Host": HOST, "X-Forwarded-Proto": "https"}
ORIGIN = {"Origin": "https://" + HOST}


def test_configuration_fails_closed(monkeypatch):
    with pytest.raises(ValueError):
        Gateway(None, None, HOST, "")
    with pytest.raises(ValueError):
        Gateway(None, None, "", secrets.token_urlsafe(32))
    monkeypatch.delenv("RAILWAY_VOLUME_MOUNT_PATH", raising=False)
    with pytest.raises(SystemExit):
        prepare_storage()


def test_gateway(tmp_path, monkeypatch):
    db = studio.database(tmp_path / "workflows.sqlite")
    monkeypatch.setattr(studio, "engine", db)
    password = secrets.token_urlsafe(32)
    ledger = create_app(tmp_path / "ledger.sqlite", prefix="/ledger")
    gateway = Gateway(app, ledger, HOST, password)
    sample = generate(tmp_path, 1)[0]
    fields = sample["expected"]
    with (
        serve(gateway) as url,
        httpx.Client(base_url=url, trust_env=False, headers=HEADERS) as client,
    ):
        assert client.get("/healthz").text == "ok"
        for path in (
            "/",
            "/api/studio",
            "/api/runs/live",
            "/api/dashboard",
            "/samples/WT-1001.pdf",
            "/ledger/",
            "/ledger/new",
            "/docs",
        ):
            response = client.get(path)
            assert (
                response.status_code == 401
                and "Basic" in response.headers["www-authenticate"]
            )
        assert client.get("/", auth=("operator", "bad")).status_code == 401
        client.auth = ("operator", password)
        assert client.get("/", headers={"Host": "other.test"}).status_code == 403
        assert client.get("/", headers={"X-Forwarded-Proto": "http"}).status_code == 403
        assert client.get("/").status_code == 200
        assert client.get("/api/studio").json()["versions"] == []
        assert client.post("/api/studio/validate", json=fields).status_code == 403
        assert (
            client.post("/api/studio/validate", json=fields, headers=ORIGIN).json()[
                "fields"
            ]
            == fields
        )
        assert (
            client.post(
                "/ledger/review", data=fields, headers={"Origin": "https://other.test"}
            ).status_code
            == 403
        )
        assert 'href="/ledger/new"' in client.get("/ledger/").text
        form = client.get("/ledger/new")
        assert 'action="/ledger/review"' in form.text
        assert "no-store" in form.headers["cache-control"]
        review = client.post("/ledger/review", data=fields, headers=ORIGIN)
        assert 'action="/ledger/decision"' in review.text
        key = re.search('name="draft_id" value="([^"]+)"', review.text)[1]
        decision = {"draft_id": key, "decision": "approve"}
        assert client.post("/ledger/decision", data=decision).status_code == 403
        assert "0 saved" in client.get("/ledger/").text
        saved = client.post("/ledger/decision", data=decision, headers=ORIGIN)
        assert (
            saved.status_code == 303
            and saved.headers["location"] == f"/ledger/invoices/{key}?saved=1"
        )
        assert client.get("/ledger/records/" + key).json() == fields
        assert (
            client.post("/ledger/decision", data=decision, headers=ORIGIN).status_code
            == 409
        )
        assert "1 saved" in client.get("/ledger/").text
    db.dispose()
