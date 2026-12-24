import json
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from worktwin.schemas.invoice import LABELS, Invoice

templates = Jinja2Templates(directory=Path(__file__).parent)


def create_app(path="artifacts/portal.sqlite", *, prefix=""):
    if prefix not in {"", "/ledger"}:
        raise ValueError("Unsupported ledger path.")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = create_engine(f"sqlite:///{path}")
    with db.begin() as conn:
        conn.exec_driver_sql("""CREATE TABLE IF NOT EXISTS invoices (
            id TEXT PRIMARY KEY, vendor TEXT, number TEXT, payload TEXT,
            approved_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(vendor, number))""")

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            db.dispose()

    app = FastAPI(
        title="WorkTwin test ledger", docs_url=None, redoc_url=None, lifespan=lifespan
    )
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
    )
    pending = {}

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if request.method == "POST" and request.headers.get("origin") != str(
            request.base_url
        ).rstrip("/"):
            from fastapi.responses import PlainTextResponse

            return PlainTextResponse("Local form required", 403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"
        )
        return response

    def page(request, title, **context):
        return templates.TemplateResponse(
            request=request,
            name="portal.html",
            context=dict(title=title, labels=LABELS, prefix=prefix, **context),
        )

    @app.get(prefix + "/")
    def index(request: Request):
        with db.connect() as conn:
            rows = conn.exec_driver_sql(
                "SELECT id,payload FROM invoices ORDER BY rowid DESC"
            )
            return page(
                request,
                "Invoices",
                rows=[(key, json.loads(data)) for key, data in rows],
            )

    @app.get(prefix + "/new")
    def new(request: Request):
        return page(request, "New invoice", values={})

    @app.post(prefix + "/review")
    async def review(request: Request):
        data = dict(await request.form())
        old = data.pop("draft_id", None)
        if old:
            pending.pop(old, None)
        try:
            invoice = Invoice.model_validate(data)
        except ValidationError as err:
            return page(
                request, "New invoice", values=data, error=err.errors()[0]["msg"]
            )
        vendor, number = invoice.key()
        with db.connect() as conn:
            if conn.exec_driver_sql(
                "SELECT id FROM invoices WHERE vendor=? AND number=?", (vendor, number)
            ).first():
                return page(
                    request,
                    "New invoice",
                    values=data,
                    error="Duplicate invoice. Check saved records.",
                )
        key = str(uuid4())
        pending[key] = invoice
        return page(
            request, "Review invoice", values=invoice.values_for_form(), key=key
        )

    @app.post(prefix + "/decision")
    async def decide(request: Request, draft_id: str = Form(), decision: str = Form()):
        invoice = pending.pop(draft_id, None)
        if invoice is None:
            raise HTTPException(409, "Review expired. Check saved invoices.")
        if decision == "edit":
            return page(request, "New invoice", values=invoice.values_for_form())
        if decision in ("reject", "cancel"):
            return RedirectResponse(prefix + "/", 303)
        if decision != "approve":
            raise HTTPException(400, "Invalid decision")
        try:
            with db.begin() as conn:
                conn.exec_driver_sql(
                    "INSERT INTO invoices(id,vendor,number,payload) VALUES(?,?,?,?)",
                    (draft_id, *invoice.key(), json.dumps(invoice.values_for_form())),
                )
        except IntegrityError:
            raise HTTPException(409, "Duplicate invoice")
        return RedirectResponse(f"{prefix}/invoices/{draft_id}?saved=1", 303)

    @app.get(prefix + "/records/{key}")
    def record(key: str):
        with db.connect() as conn:
            row = conn.execute(
                text("SELECT payload FROM invoices WHERE id=:id"), {"id": key}
            ).scalar()
        if not row:
            raise HTTPException(404, "No matching record")
        return json.loads(row)

    @app.get(prefix + "/invoices/{key}")
    def detail(request: Request, key: str, saved: bool = False):
        return page(
            request,
            "Invoice saved" if saved else "Invoice details",
            values=record(key),
            record_id=key,
        )

    return app
