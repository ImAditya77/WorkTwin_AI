import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from threading import Event, RLock, Thread
from uuid import uuid4

from worktwin.executor.ledger import PORTAL, Ledger, Pause

FINISHED = {"completed", "paused", "cancelled", "rejected", "failed"}


def now():
    return datetime.now(UTC).isoformat()


class Runs:
    """One local worker. Append checkpoints before each consequential action."""

    def __init__(self, path, origin=PORTAL):
        self.path = path
        self.origin = origin
        self.lock = RLock()
        self.active = None
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS source(id TEXT PRIMARY KEY,pdf BLOB)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS checkpoints(seq INTEGER PRIMARY KEY,id TEXT,snapshot TEXT)"
            )
        last = self.read()
        if last and last["state"] not in FINISHED:
            last["state"] = "paused"
            last["events"].append(
                {
                    "state": "paused",
                    "at": now(),
                    "message": "Server interrupted. Inspect the ledger before restarting. No automatic retry.",
                }
            )
            self.save(last)

    def save(self, data, source=None):
        with closing(sqlite3.connect(self.path)) as db, db:
            if source is not None:
                db.execute("INSERT INTO source VALUES (?,?)", (data["id"], source))
            db.execute(
                "INSERT INTO checkpoints(id,snapshot) VALUES (?,?)",
                (data["id"], json.dumps(data)),
            )

    def read(self, key=None):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT snapshot FROM checkpoints WHERE (? IS NULL OR id=?) ORDER BY seq DESC LIMIT 1",
                (key, key),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def source(self, key):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT pdf FROM source WHERE id=?", (key,)).fetchone()
        return row[0] if row else None

    def start(self, version, fields, extracted, pdf):
        with self.lock:
            if self.active:
                raise ValueError("Another run is active.")
            job = Job(self, version, fields, extracted)
            job.log(
                "queued",
                "Validated synthetic PDF, invoice fields and approved workflow",
                source=pdf,
            )
            self.active = job
            Thread(target=job.run, daemon=True).start()
            return job.data["id"]


class Job:
    def __init__(self, runs, version, fields, extracted):
        self.runs = runs
        self.order = version["plan"].order
        self.decision = Event()
        self.cancelled = False
        self.data = {
            "id": uuid4().hex,
            "workflow": version["id"],
            "version": version["version"],
            "name": version["plan"].name,
            "fields": fields,
            "extracted": extracted,
            "events": [],
            "actions": 0,
            "state": "queued",
        }

    def log(self, state, message, source=None, **changes):
        with self.runs.lock:
            self.data.update(state=state, **changes)
            self.data["events"].append(
                {"state": state, "at": now(), "message": message}
            )
            self.runs.save(self.data, source)

    def action(self, message):
        with self.runs.lock:
            if self.cancelled or self.data["actions"] >= 40:
                raise Pause("Action budget exhausted or stop requested.")
            self.log(self.data["state"], message, actions=self.data["actions"] + 1)

    def wait_for_decision(self, actual):
        with self.runs.lock:
            if self.cancelled:
                return False
            self.log(
                "awaiting_approval",
                "Portal fields match. Waiting for operator.",
                portal=actual,
                review=uuid4().hex,
            )
        self.decision.wait()
        return not self.cancelled

    def decide(self, choice, review):
        with self.runs.lock:
            state = self.data["state"]
            if self.cancelled or state not in {
                "queued",
                "running",
                "awaiting_approval",
                "approved",
            }:
                raise ValueError("Decision closed. Refresh the run.")
            if choice != "cancel" and (
                state != "awaiting_approval" or review != self.data["review"]
            ):
                raise ValueError("Review is missing or stale.")
            self.cancelled = choice != "approve"
            self.log(
                "approved" if not self.cancelled else "stopping",
                "Local operator · " + choice,
                decision=choice,
            )
            self.decision.set()

    def authorize_write(self):
        with self.runs.lock:
            if (
                self.cancelled
                or self.data["state"] != "approved"
                or self.data["portal"] != self.data["fields"]
            ):
                return False
            self.log("submitting", "One approved submission dispatched")
            return True

    def run(self):
        try:
            with self.runs.lock:
                if self.cancelled:
                    return
                self.log("running", "Starting isolated Chromium")
            Ledger(self, self.runs.origin).run()
        except Pause as exc:
            if not self.cancelled:
                self.log("paused", str(exc))
        except Exception:  # noqa: BLE001 - fail closed at the worker boundary
            self.log("paused", "Run interrupted. Inspect the ledger before restarting.")
        finally:
            with self.runs.lock:
                if self.cancelled:
                    self.log(
                        "rejected"
                        if self.data["decision"] == "reject"
                        else "cancelled",
                        "Stopped without submission",
                    )
                self.runs.active = None
