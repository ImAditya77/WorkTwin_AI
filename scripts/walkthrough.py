"""Record an isolated, scripted browser walkthrough using real UI actions."""

import os
from contextlib import chdir
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from apps.mock_portal.main import create_app
from scripts.generate import generate
from scripts.launch import listen, service
from scripts.sample import seed


def record(url, output):
    size = {"width": 1440, "height": 900}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport=size, record_video_dir="video", record_video_size=size
        )
        page = context.new_page()
        page.set_default_timeout(15000)
        page.set_content("""<style>
          body{display:grid;place-content:center;height:100vh;margin:0;background:#103634;
               color:#f3fff8;font:24px system-ui}
          h1{font-size:72px;letter-spacing:-3px;margin:8px 0}
          b{color:#7ce7c2;letter-spacing:3px;font-size:18px}
          p{color:#d1e9df}
          </style><b>WORKTWIN AI &nbsp; / &nbsp; PRODUCT DEMO</b>
          <h1>From invoice to verified record</h1>
          <p>Scripted walkthrough with synthetic data and simulated approvals</p>""")
        page.wait_for_timeout(2300)
        page.goto(url + "/#record")
        page.add_style_tag(content=".rail .external,.rail .operator{visibility:hidden}")

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        def link(name):
            page.get_by_role("link", name=name, exact=True).click()

        def snapshot(name):
            page.screenshot(
                path=output.with_name(name + ".png"),
                animations="disabled",
                style="#walkthrough-caption{display:none!important}.rail .external,.rail .operator{visibility:visible!important}",
            )

        def note(text, delay=2200):
            page.evaluate(
                """message=>{
                let box=document.getElementById('walkthrough-caption')
                if(!box){
                    box=document.createElement('div')
                    box.id='walkthrough-caption'
                    box.style.cssText='position:fixed;bottom:12px;left:16px;width:192px;z-index:9;background:#143633;border-top:2px solid #7ce7c2;padding:16px 6px;color:white;font:600 16px/1.45 system-ui;pointer-events:none'
                    document.body.append(box)
                }
                box.textContent=message
            }""",
                text,
            )
            page.wait_for_timeout(delay)

        page.get_by_text("Scripted sample", exact=True).wait_for()
        note("1 / Scripted demo • Synthetic invoices only")
        click("Scripted sample")
        click("Play timeline")
        note("Replay the recorded steps. Field values stay hidden.", 4400)
        link("Create workflow")
        click("Generate draft")
        page.get_by_label("Workflow name").wait_for()
        note("2 / Turn the demonstration into a reusable draft.")
        page.locator(".confirm").scroll_into_view_if_needed()
        note("Check the field order and permissions.")
        page.get_by_role("checkbox").check()
        note("Simulated operator approves the workflow.", 1400)
        click("Approve workflow")
        page.get_by_text("Approved workflow", exact=True).wait_for()
        link("Run invoice →")
        click("Preview sample")
        page.get_by_text("Invoice validated").wait_for()
        note("3 / Validate a different invoice before entry.")
        click("Start run")
        note("Chromium fills the test ledger and checks the review.", 1400)
        page.get_by_text("Review submission", exact=True).wait_for()
        snapshot("review")
        note("4 / The executor is waiting. Nothing has been submitted.", 2800)
        page.get_by_role("checkbox").check()
        note("Separate approval for this invoice only. Simulated decision.")
        click("Approve and submit")
        expect(page.get_by_text("Saved record verified")).to_be_visible(timeout=20000)
        page.get_by_text("All fields match", exact=False).click()
        note("5 / Compare every persisted field with the expected record.", 2800)
        link("Run history")
        click("Audit WT-1001")
        page.get_by_text("Field comparison", exact=True).wait_for()
        snapshot("audit")
        page.wait_for_timeout(3000)
        page.keyboard.press("Escape")
        link("Dashboard")
        page.locator(".metrics").wait_for()
        snapshot("dashboard")
        note("One verified invoice. The run report is available in history.", 2600)
        video = page.video
        context.close()
        video.save_as(output)
        browser.close()


def main():
    root = Path.cwd()
    output = root / "artifacts" / "walkthrough.webm"
    output.parent.mkdir(exist_ok=True)
    # Only run as a dedicated CLI process. Import the API after changing to
    # temporary storage, never against the operator's databases.
    with TemporaryDirectory() as temp, chdir(temp):
        copytree(root / "apps/web/dist", "apps/web/dist")
        os.environ["WORKTWIN_RUN_DIR"] = "artifacts"
        os.environ["WORKTWIN_HEADLESS"] = "1"
        for key in ("WORKTWIN_MODEL_KEY", "WORKTWIN_MODEL_URL", "WORKTWIN_MODEL"):
            os.environ.pop(key, None)
        generate()
        seed()
        from apps.api import runs, studio
        from apps.api.main import app

        try:
            with listen() as a, listen() as b, service(create_app(), a) as ledger:
                runs.runs.origin = ledger
                with service(app, b) as url:
                    record(url, output)
                if runs.runs.read()["state"] != "completed":
                    raise RuntimeError("Demo did not complete")
        finally:
            studio.engine.dispose()
    print(output)


if __name__ == "__main__":
    main()
