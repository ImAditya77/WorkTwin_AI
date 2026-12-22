import base64
import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from threading import Event, RLock, Thread
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import Error, sync_playwright

from worktwin.schemas.invoice import LABELS

PORTAL = "http://127.0.0.1:8001"
PAGES = {
    "Invoices",
    "New invoice",
    "Review invoice",
    "Invoice saved",
    "Invoice details",
}
BUTTONS = {
    "new": "New invoice",
    "home": "All invoices",
    "details": "Invoice details",
    "review": "Review invoice",
    "approve": "Approve and submit",
    "reject": "Reject",
    "cancel": "Cancel",
    "edit": "Edit",
}
SCRIPT = Path(__file__).with_name("listen.js").read_text(encoding="utf-8")
# Hide dynamic regions before Chromium paints the checkpoint. Never persist a raw frame.
MASK = """input,select,textarea,iframe,img,canvas,video,small,.row b,a.row,a.row *,[role=alert],
[contenteditable],.row input, .row select {visibility:hidden!important}
label {border-bottom:2px solid #cbdad9!important}
.row {background:#eff5f4!important}"""


def now():
    return datetime.now(UTC).isoformat()


def allowed(url, method, origin=PORTAL):
    parts = urlsplit(url)
    if f"{parts.scheme}://{parts.netloc}" != origin:
        return False
    if method == "POST":
        return parts.path in {"/review", "/decision"} and not parts.query
    return method == "GET" and (
        (parts.path in {"/", "/new"} and not parts.query)
        or (
            bool(re.fullmatch(r"/invoices/[0-9a-f-]{36}", parts.path))
            and parts.query in {"", "saved=1"}
        )
    )


class Recorder:
    def __init__(self, origin=PORTAL):
        self.origin = origin
        self.lock = RLock()
        self.stop = Event()
        self.state = "idle"
        self.events = []
        self.issue = ""
        self.id = ""
        self.started = ""
        self.checkpoint = None

    def snapshot(self):
        with self.lock:
            return {
                "id": self.id,
                "state": self.state,
                "started": self.started,
                "issue": self.issue,
                "events": [
                    {**e, "controls": list(e.get("controls", []))} for e in self.events
                ],
            }

    def start(self):
        with self.lock:
            if self.state != "idle":
                raise ValueError("Finish or discard the current recording first.")
            self.state = "starting"
            self.id = uuid4().hex
            self.started = now()
            self.stop.clear()
            Thread(target=self.run, daemon=True).start()

    def reset(self):
        with self.lock:
            self.state = "idle"
            self.id = self.started = self.issue = ""
            self.events = []
            self.checkpoint = None

    def receive(self, message):
        if (
            message.type != "debug"
            or not message.text.startswith("worktwin:")
            or self.stop.is_set()
        ):
            return
        try:
            action, target = json.loads(message.text.removeprefix("worktwin:"))
        except (ValueError, TypeError):
            return
        if not isinstance(target, str):
            return
        with self.lock:
            if len(self.events) >= 200:
                self.issue = "Stopped at 200 steps."
                self.stop.set()
                return
            event = {"at": now(), "action": action, "target": target}
            if action == "navigate" and target in PAGES:
                event.update(label=target, role="heading", controls=[])
                self.checkpoint = event
            elif action in ("control", "change") and target in LABELS:
                role = (
                    "combobox"
                    if target == "currency"
                    else "spinbutton"
                    if target in {"subtotal", "tax", "total"}
                    else "date"
                    if target.endswith("_date")
                    else "textbox"
                )
                if action == "control":
                    if self.events and self.events[-1]["action"] == "navigate":
                        self.events[-1]["controls"].append(
                            {"name": target, "role": role, "label": LABELS[target]}
                        )
                    return
                event.update(label=LABELS[target], role=role)
            elif action == "click" and target in BUTTONS:
                event.update(
                    label=BUTTONS[target],
                    role="link" if target in {"home", "new", "details"} else "button",
                )
            else:
                return
            self.events.append(event)

    def attach(self, context):
        page = context.new_page()
        context.on("page", lambda other: other.close() if other != page else None)

        def guard(route):
            req = route.request
            if (
                req.resource_type == "document"
                and req.frame == page.main_frame
                and allowed(req.url, req.method, self.origin)
            ):
                route.continue_()
            else:
                route.abort()

        context.route("**/*", guard)
        args = json.dumps({"origin": self.origin, "fields": list(LABELS)})
        page.add_init_script(script=f"({SCRIPT})({args})")
        page.on("console", self.receive)
        page.goto(self.origin, timeout=10000)
        return page

    def capture(self, page):
        event = self.checkpoint
        if event is None or self.stop.is_set():
            return
        self.checkpoint = None
        if sum("image" in item for item in self.events) >= 12:
            return
        try:
            if (
                not page.url.startswith(self.origin + "/")
                or page.locator("h1").inner_text(timeout=800) != event["label"]
            ):
                return
            png = page.screenshot(style=MASK, full_page=True, timeout=2000)
            if not self.stop.is_set() and not self.checkpoint:
                with self.lock:
                    event["image"] = base64.b64encode(png).decode("ascii")
        except Error:
            # A fast navigation can replace the document before a checkpoint is ready.
            return

    def launch(self, pw):
        return pw.chromium.launch(channel="chrome", headless=False)

    def run(self):
        try:
            with sync_playwright() as pw:
                browser = self.launch(pw)
                try:
                    context = browser.new_context(
                        accept_downloads=False,
                        service_workers="block",
                        viewport={"width": 1080, "height": 820},
                    )
                    page = self.attach(context)
                    if not self.events:
                        raise ValueError("Portal unavailable")
                    self.state = "recording"
                    deadline = time.monotonic() + 600
                    while not self.stop.is_set() and not page.is_closed():
                        if time.monotonic() > deadline:
                            self.issue = "Stopped after ten minutes."
                            break
                        self.capture(page)
                        page.wait_for_timeout(120)
                finally:
                    if browser.is_connected():
                        browser.close()
        except (Error, ValueError, OSError):
            self.issue = (
                "Recording ended early."
                if self.events
                else "Could not start. Check Chrome and the test portal on port 8001."
            )
        finally:
            self.stop.set()
            self.state = "review"
