import asyncio
import json
import os
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Response, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

from apps.api import demos, studio
from worktwin.extraction.invoice import LIMIT, extract
from worktwin.orchestrator.run import Runs
from worktwin.planner.invoice import steps
from worktwin.schemas.invoice import Invoice

router = APIRouter(prefix="/api/runs", dependencies=[Depends(demos.check_origin)])
runs = Runs(
    Path(os.getenv("WORKTWIN_RUN_DIR", "artifacts")) / "runs.sqlite",
    recover_on_open=False,
)


@router.get("")
def current():
    return runs.read()


@router.get("/live")
async def live():
    async def stream():
        previous = ""
        while True:
            snapshot = json.dumps(await run_in_threadpool(runs.read))
            if snapshot != previous:
                yield f"data: {snapshot}\n\n"
                previous = snapshot
            await asyncio.sleep(0.4)

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
    )


@router.get("/paused")
def exceptions():
    return [
        {
            k: item.get(k)
            for k in (
                "id",
                "name",
                "version",
                "failure",
                "recovery",
                "pause_id",
                "fields",
                "events",
                "evidence",
                "record_id",
            )
        }
        for item in runs.paused()
    ]


@router.get("/{key}")
def report(key: UUID):
    data = runs.read(key.hex)
    if not data:
        raise HTTPException(404, "Unknown run.")
    return data


@router.get("/{key}/source")
def source(key: UUID):
    pdf = runs.source(key.hex)
    if not pdf:
        raise HTTPException(404, "Unknown run.")
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


def approved(workflow, version, verify_only=False):
    with studio.engine.connect() as db:
        row = db.execute(
            text(
                "SELECT * FROM versions WHERE id=:id AND version=:version AND state='approved'"
            ),
            {"id": workflow.hex, "version": version},
        ).first()
    if not row:
        raise HTTPException(409, "Select an approved workflow version.")
    snapshot = studio.render(row)
    if not verify_only and snapshot["steps"] != steps(snapshot["plan"]):
        raise HTTPException(409, "Workflow policy changed. Create a new draft.")
    return snapshot


class Recovery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["resume", "verify"]
    pause_id: UUID


@router.post("/{key}/recover")
def recover(key: UUID, body: Recovery):
    data = report(key)
    snapshot = approved(UUID(data["workflow"]), data["version"], body.mode == "verify")
    if body.mode == "resume":
        try:
            checked = Invoice.model_validate(data["fields"]).values_for_form()
            if (
                checked != data["fields"]
                or extract(runs.source(key.hex))["fields"] != data["extracted"]
            ):
                raise ValueError("Changed input")
        except Exception as exc:
            raise HTTPException(
                409, "Checkpoint source or validated fields changed."
            ) from exc
    try:
        runs.recover(key.hex, body.pause_id.hex, body.mode, snapshot)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"id": key.hex}


@router.post("")
def start(
    file: UploadFile,
    workflow: Annotated[UUID, Form()],
    version: Annotated[int, Form()],
    fields: Annotated[str, Form()],
):
    snapshot = approved(workflow, version)
    pdf = file.file.read(LIMIT + 1)
    try:
        original = extract(pdf)["fields"]
        checked = Invoice.model_validate(json.loads(fields)).values_for_form()
    except Exception as exc:
        raise HTTPException(
            422, "Check the source PDF and validate all invoice fields."
        ) from exc
    try:
        return {"id": runs.start(snapshot, checked, original, pdf)}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    choice: Literal["approve", "reject", "cancel", "edit"]
    review: str = ""


@router.post("/{key}/decision")
def decide(key: UUID, body: Decision):
    with runs.lock:
        job = runs.active
        if not job or job.data["id"] != key.hex:
            raise HTTPException(409, "No active run with that identifier.")
        try:
            job.decide(body.choice, body.review)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
    return {"ok": True}
