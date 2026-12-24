import json
import sqlite3
import time
from contextlib import closing
from datetime import UTC, datetime
from threading import Event, RLock, Thread
from uuid import uuid4

from worktwin.executor.ledger import PORTAL, Ledger
from worktwin.recovery.controls import Pause
from worktwin.schemas.invoice import Invoice
from worktwin.verifier.records import reconcile

FINISHED = {"completed", "paused", "cancelled", "rejected", "failed"}


def now():
    return datetime.now(UTC).isoformat()


class Runs:
    """One local worker. Append checkpoints before each consequential action."""

    def __init__(self, path, origin=PORTAL, *, recover_on_open=True):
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
        if recover_on_open:
            self.recover_interruption()

    def recover_interruption(self):
        if self.active:
            return
        last = self.read()
        if last and last["state"] not in FINISHED:
            dispatched = last["state"] in {"submitting", "verifying"} or bool(
                last.get("record_id")
            )
            recovery = (
                "verify"
                if last.get("record_id")
                else "inspect"
                if dispatched
                or last["state"] == "stopping"
                or last.get("resumes", 0) >= 2
                or last["actions"] >= 40
                or last.get("elapsed", 0) >= 120
                else "resume"
            )
            last.update(failure="interrupted", recovery=recovery, pause_id=uuid4().hex)
            last["state"] = "paused"
            last["events"].append(
                {
                    "state": "paused",
                    "at": now(),
                    "message": "Server interrupted. Previous approval cannot be reused.",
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

    def paused(self):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("""SELECT snapshot FROM checkpoints
                WHERE seq IN (SELECT MAX(seq) FROM checkpoints GROUP BY id)
                AND json_extract(snapshot,'$.state')='paused' ORDER BY seq DESC""")
            return [json.loads(row[0]) for row in rows]

    def check_unresolved(self, fields):
        key = Invoice.model_validate(fields).key()
        for old in self.paused():
            if (
                old.get("record_id")
                or any(e["state"] == "submitting" for e in old["events"])
            ) and Invoice.model_validate(old["fields"]).key() == key:
                raise ValueError(
                    "Submission unresolved. Inspect the previous run before entering this invoice again."
                )

    def recover(self, key, pause_id, mode, version):
        with self.lock:
            data = self.read(key)
            if (
                self.active
                or not data
                or data["state"] != "paused"
                or data.get("pause_id") != pause_id
                or data.get("recovery") != mode
            ):
                raise ValueError("Recovery is unavailable or has already started.")
            if mode == "resume":
                if (
                    data.get("resumes", 0) >= 2
                    or data["actions"] >= 40
                    or data.get("elapsed", 0) >= 120
                ):
                    raise ValueError("Recovery budget exhausted.")
                self.check_unresolved(data["fields"])
                if data.get("record_id") or any(
                    e["state"] == "submitting" for e in data["events"]
                ):
                    raise ValueError("Dispatched runs cannot be replayed.")
                for name in ("review", "portal", "decision"):
                    data.pop(name, None)
                data["resumes"] = data.get("resumes", 0) + 1
            elif mode != "verify" or not data.get("record_id"):
                raise ValueError("A dispatched record identifier is required.")
            job = Job(self, version, data["fields"], data["extracted"])
            job.data = data
            data.pop("pause_id", None)
            job.log(
                "verifying" if mode == "verify" else "queued",
                "Operator requested read-only verification"
                if mode == "verify"
                else "Operator resumed from validated input. Fresh approval required.",
                failure=None,
                recovery=None,
            )
            self.active = job
            Thread(target=job.run, args=(mode == "verify",), daemon=True).start()

    def start(self, version, fields, extracted, pdf):
        with self.lock:
            if self.active:
                raise ValueError("Another run is active.")
            self.check_unresolved(fields)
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
        self.timer = None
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
            if self.timer is not None:
                current = time.monotonic()
                self.data["elapsed"] = (
                    self.data.get("elapsed", 0) + current - self.timer
                )
                self.timer = current
            self.data.update(state=state, **changes)
            self.data["events"].append(
                {
                    "state": state,
                    "at": now(),
                    "message": message,
                    **(
                        {"failure": changes["failure"]}
                        if changes.get("failure")
                        else {}
                    ),
                }
            )
            self.runs.save(self.data, source)

    def action(self, message):
        with self.runs.lock:
            if self.cancelled or self.data["actions"] >= 40:
                raise Pause(
                    "Action budget exhausted or stop requested.", "budget_exhausted"
                )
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
            self.timer = None
        self.decision.wait()
        self.timer = time.monotonic()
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

    def authorize_write(self, record_id=None):
        with self.runs.lock:
            if (
                self.cancelled
                or not record_id
                or self.data["state"] != "approved"
                or self.data["portal"] != self.data["fields"]
            ):
                return False
            self.log(
                "submitting",
                "Dispatch reserved. Never repeat this submission.",
                record_id=record_id,
            )
            return True

    def verify(self, timeout=10):
        evidence = reconcile(
            self.runs.origin, self.data["record_id"], self.data["fields"], timeout
        )
        self.log(
            "verifying",
            "Compared saved record with the approved invoice",
            evidence=[*self.data.get("evidence", []), evidence],
        )
        if evidence["status"] == "unconfirmed":
            raise Pause(
                "Could not confirm the saved record. Only read-only verification is allowed.",
                "unconfirmed",
            )
        if evidence["status"] == "mismatch":
            raise Pause(
                "Saved fields differ. Inspect the ledger before checking again.",
                "mismatch",
            )
        self.log("completed", "Verified every saved field", actual=evidence["actual"])

    def pause(self, exc):
        mode = "inspect"
        if self.data.get("record_id"):
            mode = "verify"
        elif (
            exc.retry
            and self.data.get("resumes", 0) < 2
            and self.data["actions"] < 40
            and self.data.get("elapsed", 0) < 120
        ):
            mode = "resume"
        self.log(
            "paused", str(exc), failure=exc.code, recovery=mode, pause_id=uuid4().hex
        )

    def run(self, verify_only=False):
        try:
            self.timer = time.monotonic()
            if verify_only:
                self.verify()
                return
            with self.runs.lock:
                if self.cancelled:
                    return
                self.log("running", "Starting isolated Chromium")
            Ledger(self, self.runs.origin).run()
        except Pause as exc:
            if not self.cancelled:
                self.pause(exc)
        except Exception:  # noqa: BLE001 - fail closed at the worker boundary
            self.pause(
                Pause(
                    "Run interrupted. Inspect the ledger before restarting.",
                    "internal_error",
                )
            )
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
