"""Fixed browser vocabulary for the local simulated ledger."""

import time
from urllib.parse import parse_qs
from uuid import UUID

from playwright.sync_api import Error, sync_playwright
from playwright.sync_api import TimeoutError as BrowserTimeout

from worktwin.recovery.controls import Pause, resolve_field, review_values
from worktwin.schemas.invoice import LABELS

PORTAL = "http://127.0.0.1:8001"


class Ledger:
    def __init__(self, job, origin=PORTAL):
        self.job = job
        self.origin = origin
        self.fields = job.data["fields"]
        self.key = None
        self.permit = None
        self.blocked = False
        self.posted = False
        self.deadline = time.monotonic() + 120 - job.data.get("elapsed", 0)
        self.confirmation = False

    def check(self):
        if self.job.cancelled:
            raise Pause("Operator cancelled.")
        if self.blocked:
            raise Pause("Unexpected browser action or dialog blocked.")
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise Pause("Automated time budget exhausted.", "budget_exhausted")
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
                    if not self.job.authorize_write(self.key):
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
                        self.confirmation = True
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
        if (
            path
            and self.page.locator(
                'dialog[open], [role="dialog"]:visible, [role="alertdialog"]:visible'
            ).count()
        ):
            raise Pause("Unexpected dialog. Inspect the ledger.", "unexpected_dialog")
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
                field, label = resolve_field(form, key)
                if label != LABELS[key]:
                    self.job.log(
                        "running", f"Matched approved label {label} for {LABELS[key]}"
                    )
                if key == "currency":
                    field.select_option(value, timeout=self.check())
                else:
                    field.fill(value, timeout=self.check())
                return
            except BrowserTimeout:
                if attempt == 2:
                    raise Pause(
                        "A required field did not become available.",
                        "field_timeout",
                        True,
                    ) from None

    def review(self):
        self.action("Compare ledger review with validated fields", "/review")
        if self.page.locator("[role=alert]").count():
            if (
                self.page.locator("[role=alert]")
                .first.inner_text()
                .startswith("Duplicate invoice")
            ):
                raise Pause(
                    "Duplicate invoice. Inspect the existing ledger record.",
                    "duplicate",
                )
            raise Pause(
                "Ledger rejected the form. Review invoice values.", "validation_failed"
            )
        rows = self.page.locator("section .row")
        # Read each visible pair together. Separate flattened lists can silently
        # associate a label with the value in an adjacent malformed row.
        pairs = rows.evaluate_all("""rows => rows.map(row => {
            const parts = [...row.children]
            if (parts.length !== 2 || !parts[0].matches('span') || !parts[1].matches('b') ||
                parts.some(el => el.childElementCount || !el.checkVisibility({opacityProperty:true, visibilityProperty:true})) ||
                [...row.childNodes].some(node => node.nodeType === 3 && node.textContent.trim())) return null
            return parts.map(el => el.textContent)
        })""")
        if len(pairs) != len(LABELS) or None in pairs:
            raise Pause("Missing, hidden or ambiguous review row.", "review_changed")
        labels, values = zip(*pairs, strict=True)
        actual = review_values(labels, values, self.fields)
        draft = self.page.locator(
            'form[action="/decision"] input[name=draft_id]'
        ).input_value(timeout=self.check())
        if (
            str(UUID(draft)) != draft
            or (self.key and self.key != draft)
            or actual != self.fields
        ):
            raise Pause("Review changed. No submission authorized.", "review_changed")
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
        form = self.page.locator('form[action="/review"]')
        button = form.get_by_role("button", name="Review invoice", exact=True)
        alternative = form.get_by_role("button", name="Check invoice", exact=True)
        if button.count() + alternative.count() != 1:
            raise Pause("Review button missing or ambiguous.", "review_control", True)
        if not button.count():
            self.job.log("running", "Matched approved alternative Check invoice")
            button = alternative
        button.click()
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
        submit = self.page.get_by_role("button", name="Approve and submit", exact=True)
        if submit.count() != 1 or submit.get_attribute("value") != "approve":
            raise Pause(
                "Submission control changed. A fresh review is required.",
                "submit_control",
                True,
            )
        submit.click()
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
                if self.blocked:
                    raise Pause(
                        "Unexpected navigation or dialog blocked.", "policy_blocked"
                    ) from exc
                raise Pause(
                    "Browser interrupted before dispatch. Check the test portal.",
                    "browser_interrupted",
                    True,
                ) from exc
        if self.posted:
            self.job.log(
                "verifying",
                "Receipt received"
                if self.confirmation
                else "Missing confirmation. Reconcile without resubmitting.",
                confirmation=self.confirmation,
            )
            self.job.verify(self.check() / 1000)
