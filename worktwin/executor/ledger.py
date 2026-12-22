"""Fixed browser vocabulary for the local simulated ledger."""

import time
from urllib.parse import parse_qs
from uuid import UUID

import httpx
from playwright.sync_api import Error, sync_playwright
from playwright.sync_api import TimeoutError as BrowserTimeout

from worktwin.schemas.invoice import LABELS

PORTAL = "http://127.0.0.1:8001"


class Pause(Exception):
    pass


class Ledger:
    def __init__(self, job, origin=PORTAL):
        self.job = job
        self.origin = origin
        self.fields = job.data["fields"]
        self.key = None
        self.permit = None
        self.blocked = False
        self.posted = False
        self.deadline = time.monotonic() + 120

    def check(self):
        if self.job.cancelled:
            raise Pause("Operator cancelled.")
        if self.blocked:
            raise Pause("Unexpected browser action or dialog blocked.")
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise Pause("Automated time budget exhausted.")
        return min(10000, max(1, int(left * 1000)))

    def guard(self, route):
        req = route.request
        if req.resource_type != "document":
            route.abort()
            return
        if (
            req.frame == self.page.main_frame
            and self.permit
            and not self.blocked
            and not self.job.cancelled
            and time.monotonic() < self.deadline
        ):
            method, path, body = self.permit
            if (req.method, req.url) == (method, self.origin + path) and parse_qs(
                req.post_data or "", keep_blank_values=True
            ) == {k: [v] for k, v in body.items()}:
                self.permit = None
                if path == "/decision":
                    if not self.job.authorize_write():
                        route.abort()
                        return
                    self.posted = True
                # Playwright follows redirects without invoking the route guard again.
                # Handle the response here so a redirect can never leave the ledger.
                try:
                    response = route.fetch(max_redirects=0, timeout=self.check())
                except (Error, Pause):
                    route.abort()
                    return
                if 300 <= response.status < 400:
                    if (
                        self.posted
                        and response.status == 303
                        and response.headers.get("location")
                        == f"/invoices/{self.key}?saved=1"
                    ):
                        route.fulfill(
                            status=200,
                            content_type="text/plain",
                            body="Check persisted record",
                        )
                    else:
                        self.blocked = True
                        route.abort()
                    return
                route.fulfill(response=response)
                return
        self.blocked = True
        route.abort()

    def action(self, title, path=None):
        limit = self.check()
        if path and self.page.url != self.origin + path:
            raise Pause("Unexpected ledger route.")
        self.job.action(title)
        self.page.set_default_timeout(limit)

    def fill(self, key):
        value = self.fields[key]
        if not value and key in ("description", "purchase_order"):
            return
        for attempt in range(3):
            self.action(
                ("Retry " + str(attempt) + " · " if attempt else "")
                + "Enter "
                + LABELS[key],
                "/new",
            )
            try:
                form = self.page.locator('form[action="/review"]')
                field = (
                    form.get_by_role("combobox", name="Currency", exact=True)
                    if key == "currency"
                    else form.get_by_label(LABELS[key], exact=True)
                )
                if field.get_attribute("name") != key or field.get_attribute(
                    "type"
                ) in {"hidden", "password"}:
                    raise Pause("Field identity changed.")
                if key == "currency":
                    field.select_option(value, timeout=self.check())
                else:
                    field.fill(value, timeout=self.check())
                return
            except BrowserTimeout:
                if attempt == 2:
                    raise Pause("A required field did not become available.") from None

    def review(self):
        self.action("Compare ledger review with validated fields", "/review")
        if self.page.locator("[role=alert]").count():
            raise Pause(
                "Ledger declined review. Check for an existing vendor and invoice number."
            )
        rows = self.page.locator("section .row")
        labels = rows.locator("span").all_text_contents()
        values = rows.locator("b").all_text_contents()
        if labels != list(LABELS.values()) or len(values) != len(labels):
            raise Pause("Unexpected review fields.")
        actual = {
            k: "" if v == "—" and not self.fields[k] else v
            for k, v in zip(LABELS, values, strict=True)
        }
        draft = self.page.locator(
            'form[action="/decision"] input[name=draft_id]'
        ).input_value(timeout=self.check())
        if (
            str(UUID(draft)) != draft
            or (self.key and self.key != draft)
            or actual != self.fields
        ):
            raise Pause("Review changed. No submission authorized.")
        self.key = draft
        return actual

    def operate(self, context):
        self.page = context.new_page()

        def block(*_):
            self.blocked = True

        def dialog(d):
            block()
            d.dismiss()

        self.page.on("dialog", dialog)
        context.on("page", block)
        context.route("**/*", self.guard)
        self.action("Open the simulated invoice form")
        self.permit = ("GET", "/new", {})
        self.page.goto(self.origin + "/new")
        for key in self.job.order:
            self.fill(key)
        self.action("Request ledger review", "/new")
        self.permit = ("POST", "/review", self.fields)
        self.page.get_by_role("button", name="Review invoice", exact=True).click()
        actual = self.review()
        start = time.monotonic()
        if not self.job.wait_for_decision(actual):
            return
        self.deadline += time.monotonic() - start
        self.review()
        self.action("Submit the approved invoice once", "/review")
        self.permit = (
            "POST",
            "/decision",
            {"decision": "approve", "draft_id": self.key},
        )
        self.page.get_by_role("button", name="Approve and submit", exact=True).click()
        if not self.posted:
            raise Pause("Submission was blocked.")

    def run(self):
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(timeout=self.check())
                try:
                    self.operate(
                        browser.new_context(
                            accept_downloads=False,
                            service_workers="block",
                            java_script_enabled=False,
                        )
                    )
                finally:
                    browser.close()
        except (Error, Pause, ValueError) as exc:
            if not self.posted:
                if isinstance(exc, Pause):
                    raise
                raise Pause(
                    "Browser could not confirm a unique, permitted ledger control."
                ) from exc
        if self.posted:
            self.job.log(
                "verifying", "Read saved record independently", record_id=self.key
            )
            try:
                response = httpx.get(
                    self.origin + "/records/" + self.key,
                    timeout=self.check() / 1000,
                    trust_env=False,
                )
                response.raise_for_status()
                saved = response.json()
            except (httpx.HTTPError, ValueError, Pause) as exc:
                raise Pause(
                    "Submission outcome uncertain. Check saved invoices before any further action."
                ) from exc
            if saved != self.fields:
                raise Pause(
                    "Saved record mismatch. Review the ledger before continuing."
                )
            self.job.log("completed", "Verified every saved field", actual=saved)
