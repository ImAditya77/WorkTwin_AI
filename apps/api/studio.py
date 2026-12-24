import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from apps.api import demos
from worktwin.extraction.invoice import LIMIT, extract, validate
from worktwin.models.chat import provider
from worktwin.models.review import review
from worktwin.planner.invoice import Order, Workflow, interpret, steps
from worktwin.schemas.invoice import LABELS

router = APIRouter(prefix="/api/studio", dependencies=[Depends(demos.check_origin)])
Path("artifacts").mkdir(exist_ok=True)


def database(path):
    engine = create_engine(f"sqlite:///{path}")
    with engine.begin() as db:
        db.exec_driver_sql("""CREATE TABLE IF NOT EXISTS versions (
            id TEXT, version INTEGER, state TEXT, created TEXT, payload TEXT,
            PRIMARY KEY(id,version))""")
        db.exec_driver_sql("""CREATE TABLE IF NOT EXISTS model_events (
            id TEXT PRIMARY KEY, created TEXT, purpose TEXT, provider TEXT,
            model TEXT, outcome TEXT, latency_ms INTEGER, tokens INTEGER)""")
    return engine


engine = database("artifacts/workflows.sqlite")


def audited(purpose, operation):
    started = time.monotonic()
    usage = None
    try:
        result = operation()
        usage = result.usage if isinstance(result, Workflow) else result["usage"]
        return result
    finally:
        # No prompts, model text, invoice identifiers or exception details.
        with engine.begin() as db:
            db.exec_driver_sql(
                "INSERT INTO model_events VALUES (?,?,?,?,?,?,?,?)",
                (
                    uuid4().hex,
                    datetime.now(UTC).isoformat(),
                    purpose,
                    provider(),
                    os.getenv("WORKTWIN_MODEL"),
                    "accepted" if usage else "blocked",
                    int((time.monotonic() - started) * 1000),
                    usage.get("tokens") if usage else None,
                ),
            )


def render(row):
    snapshot = json.loads(row.payload)
    plan = Workflow.model_validate(snapshot["plan"])
    return {
        "id": row.id,
        "version": row.version,
        "state": row.state,
        "created": row.created,
        "plan": plan,
        "steps": snapshot["steps"],
    }


def append(key, version, state, plan):
    try:
        with engine.begin() as db:
            row = db.execute(
                text("""INSERT INTO versions VALUES (:id,:v,:state,:time,:data)
                RETURNING *"""),
                {
                    "id": key,
                    "v": version,
                    "state": state,
                    "time": datetime.now(UTC).isoformat(),
                    "data": json.dumps(
                        {"plan": plan.model_dump(), "steps": steps(plan)}
                    ),
                },
            ).one()
            return render(row)
    except IntegrityError as exc:
        raise HTTPException(
            409, "This version has changed. Refresh the workflow library."
        ) from exc


@router.get("")
def library():
    with engine.connect() as db:
        rows = db.execute(text("SELECT * FROM versions ORDER BY created DESC"))
        return {
            "labels": LABELS,
            "hosted": provider() == "hosted",
            "provider": provider(),
            "versions": [render(r) for r in rows],
        }


@router.post("/extract")
def parse(file: UploadFile, ai: Literal["local", "hosted"] | None = Form(None)):
    try:
        result = extract(file.file.read(LIMIT + 1))
    except Exception as exc:
        # Malformed PDF parsers can raise several unrelated exceptions.
        raise HTTPException(
            422,
            "Cannot read this invoice. Choose a single-page synthetic WorkTwin PDF up to 2 MiB with unambiguous labels.",
        ) from exc

    if ai and not result["issues"]:
        if ai != provider():
            raise HTTPException(
                409, "Model configuration changed. Reload the dashboard."
            )
        try:
            result["review"] = audited("preview", lambda: review(result["fields"]))
        except Exception as exc:
            raise HTTPException(
                422,
                "AI review unavailable or inconsistent. Check the PDF or retry with AI off.",
            ) from exc
    return result


@router.post("/validate")
def check(fields: dict[str, str]):
    if set(fields) - set(LABELS):
        raise HTTPException(422, "Unexpected invoice fields.")
    return validate(fields)


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    demo: UUID
    hosted: StrictBool = False
    ai: Literal["local", "hosted"] | None = None


@router.post("/draft")
def draft(body: Draft):
    trace = demos.saved(body.demo)
    mode = body.ai or ("hosted" if body.hosted else None)
    if mode and mode != provider():
        raise HTTPException(409, "No model is configured.")
    try:
        plan = (
            audited("draft", lambda: interpret(body.demo.hex, trace["events"], True))
            if mode
            else interpret(body.demo.hex, trace["events"])
        )
    except Exception as exc:
        if mode:
            raise HTTPException(
                422,
                "Model or trace validation failed. Review the recording or try local drafting.",
            ) from exc
        raise HTTPException(
            422,
            "Use a single demonstration with field changes that reaches Review invoice.",
        ) from exc
    return append(uuid4().hex, 1, "draft", plan)


class Edit(Order):
    name: str = Field(min_length=1, max_length=80, pattern=r"\S")


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approve: StrictBool


def latest(key, version):
    with engine.connect() as db:
        row = db.execute(
            text("SELECT * FROM versions WHERE id=:id ORDER BY version DESC LIMIT 1"),
            {"id": key.hex},
        ).first()
        if not row or row.version != version:
            raise HTTPException(409, "Select the latest version before continuing.")
        return row


@router.post("/{key}/{version}/edit")
def edit(key: UUID, version: int, body: Edit):
    row = latest(key, version)
    plan = Workflow.model_validate(json.loads(row.payload)["plan"] | body.model_dump())
    return append(key.hex, version + 1, "draft", plan)


@router.post("/{key}/{version}/approve")
def approve(key: UUID, version: int, body: Approval):
    row = latest(key, version)
    if row.state != "draft" or not body.approve:
        raise HTTPException(409, "Explicit approval of a draft is required.")
    snapshot = render(row)
    if snapshot["steps"] != steps(snapshot["plan"]):
        raise HTTPException(409, "Workflow policy changed. Generate a fresh draft.")
    return append(key.hex, version + 1, "approved", snapshot["plan"])
