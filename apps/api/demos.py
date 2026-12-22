import json
import os
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, StrictBool

from worktwin.capture.recorder import Recorder

recorder = Recorder()
folder = Path("artifacts/demonstrations")


def check_origin(request: Request):
    if request.method != "GET" and request.headers.get("origin") != str(
        request.base_url
    ).rstrip("/"):
        raise HTTPException(403, "Use the local WorkTwin dashboard.")


router = APIRouter(prefix="/api/demos", dependencies=[Depends(check_origin)])


class Consent(BaseModel):
    consent: StrictBool


@router.get("")
def current():
    data = recorder.snapshot()
    data["desktop"] = os.getenv("WORKTWIN_HEADLESS") != "1"
    if data["state"] != "review":
        for event in data["events"]:
            event.pop("image", None)
    data["saved"] = [
        p.stem
        for p in sorted(
            folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True
        )
    ]
    return data


@router.post("/start")
def start(body: Consent):
    if os.getenv("WORKTWIN_HEADLESS") == "1":
        raise HTTPException(409,"Desktop capture requires a native Chrome session.")
    if not body.consent:
        raise HTTPException(400, "Consent is required.")
    try:
        recorder.start()
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"id": recorder.id}


@router.post("/{key}/{action}")
def update(key: UUID, action: str):
    with recorder.lock:
        if key.hex != recorder.id:
            raise HTTPException(409, "This recording is no longer active.")
        if action == "stop" and recorder.state in {"starting", "recording"}:
            recorder.stop.set()
        elif recorder.state == "review" and action in {"discard", "save"}:
            if action == "save":
                if not recorder.events:
                    raise HTTPException(409, "No events to save.")
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / f"{key.hex}.json"
                temp = path.with_suffix(".tmp")
                temp.write_text(json.dumps(recorder.snapshot()), encoding="utf-8")
                temp.replace(path)
            recorder.reset()
        else:
            raise HTTPException(409, "Wait for recording to finish before reviewing.")
    return {"ok": True}


@router.get("/{key}")
def saved(key: UUID):
    path = folder / f"{key.hex}.json"
    if not path.is_file():
        raise HTTPException(404, "Recording not found.")
    return json.loads(path.read_text(encoding="utf-8"))
