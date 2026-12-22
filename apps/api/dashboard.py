"""Read-only projection of the most recent checkpoint for each invoice run."""

import json
import sqlite3
from contextlib import closing
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import JSONResponse

from apps.api import runs
from worktwin.schemas.invoice import LABELS

router = APIRouter(prefix="/api/dashboard")


def summary(item):
    events = item["events"]
    return {
        **{
            k: item.get(k)
            for k in (
                "id",
                "workflow",
                "version",
                "name",
                "state",
                "actions",
                "elapsed",
                "failure",
            )
        },
        "fields": {
            k: item["fields"].get(k, "")
            for k in ("invoice_number", "vendor", "currency", "total")
        },
        "started": events[0]["at"],
        "updated": events[-1]["at"],
    }


@router.get("")
def overview(response: Response):
    response.headers["Cache-Control"] = "no-store"
    with closing(sqlite3.connect(runs.runs.path)) as db:
        rows = db.execute("""SELECT snapshot FROM checkpoints
             WHERE seq IN (SELECT max(seq) FROM checkpoints GROUP BY id)
             ORDER BY seq DESC""")
        return [summary(json.loads(row[0])) for row in rows]


@router.get("/{key}/audit")
def audit(key: UUID):
    with closing(sqlite3.connect(runs.runs.path)) as db:
        rows = db.execute(
            "SELECT snapshot FROM checkpoints WHERE id=? ORDER BY seq", (key.hex,)
        )
        decisions = []
        latest = None
        for row in rows:
            latest = json.loads(row[0])
            event = latest["events"][-1]
            if event["state"] in {"approved", "stopping"} and latest.get("decision"):
                decisions.append(
                    {
                        "at": event["at"],
                        "decision": latest["decision"],
                        "operator": "local",
                        "workflow": latest["workflow"],
                        "version": latest["version"],
                        "fields": latest["fields"],
                        "portal": latest.get("portal"),
                    }
                )
    if not latest:
        raise HTTPException(404, "Unknown run.")
    latest.pop("review", None)
    latest.pop("pause_id", None)
    return JSONResponse(
        {"run": latest, "decisions": decisions, "labels": LABELS},
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="worktwin-{key.hex}.json"',
        },
    )
