"""Optional native Qwen session. No global installation or background daemon."""

import argparse
import hashlib
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from playwright.sync_api import sync_playwright
from starlette.middleware.trustedhost import TrustedHostMiddleware

from scripts import check_ai, launch
from worktwin.models.chat import LOCAL_URL
from worktwin.models.review import Review
from worktwin.planner.invoice import Sequence

WEIGHTS = Path(".runtime/qwen.gguf")
DIGEST = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"


def server(pool, stack, check):
    assets = Path(".runtime/package/esm")
    hashes = {
        WEIGHTS: DIGEST,
        assets
        / "index.js": "39fe66c525981b00933f01f2d974cca051fd408cac27cf00720f8daf0421ac39",
        assets
        / "wasm/wllama.wasm": "4479bbad00e1d88b434c846313ceac3e47b4fb96107e691546e78ea3d99f62f5",
    }
    for path, digest in hashes.items():
        if not path.is_file():
            raise SystemExit(f"Missing {path}. Follow the README local model setup.")
        with path.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != digest:
                raise SystemExit(f"Unexpected checksum for {path}.")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
    lock = Lock()

    @app.get("/")
    def home():
        return HTMLResponse(
            "<title>WorkTwin local inference</title>",
            headers={
                "Cross-Origin-Opener-Policy": "same-origin",
                "Cross-Origin-Embedder-Policy": "require-corp",
            },
        )

    @app.get("/index.js")
    def module():
        return FileResponse(assets / "index.js", media_type="text/javascript")

    @app.get("/wllama.wasm")
    def wasm():
        return FileResponse(assets / "wasm/wllama.wasm", media_type="application/wasm")

    @app.get("/weights")
    def model():
        return FileResponse(WEIGHTS)

    def initialize():
        pw = stack.enter_context(sync_playwright())
        browser = pw.chromium.launch()
        stack.callback(browser.close)
        page = browser.new_page()
        page.goto("http://127.0.0.1:8080/")
        page.evaluate("""async () => {
          const {Wllama} = await import('/index.js')
          window.model = new Wllama({default: '/wllama.wasm'})
          const blob = await (await fetch('/weights')).blob()
          await window.model.loadModel([blob], {n_ctx:2048,n_threads:4,n_gpu_layers:0})
        }""")
        return page

    @app.post("/v1/chat/completions")
    def complete(body: dict, request: Request):
        if "origin" in request.headers or len(str(body)) > 10000:
            raise HTTPException(403)
        if not hasattr(app.state, "page"):
            raise HTTPException(503)
        messages = body.get("messages", [])
        if (
            not isinstance(messages, list)
            or len(messages) != 2
            or any(
                not isinstance(message, dict)
                or set(message) != {"role", "content"}
                or message["role"] != role
                or not isinstance(message["content"], str)
                for message, role in zip(messages, ("system", "user"), strict=True)
            )
        ):
            raise HTTPException(422)
        schema = body["response_format"]["json_schema"]["schema"]
        if schema not in (Review.model_json_schema(), Sequence.model_json_schema()):
            raise HTTPException(422)
        if not lock.acquire(blocking=False):
            raise HTTPException(429)
        try:
            return pool.submit(
                app.state.page.evaluate,
                "input => window.model.createChatCompletion(input)",
                {
                    "messages": body["messages"],
                    "temperature": 0,
                    "max_tokens": min(64, body["max_tokens"]),
                    "response_format": body["response_format"],
                },
            ).result()
        finally:
            lock.release()

    with launch.listen(8080) as sock, launch.service(app, sock):
        app.state.page = pool.submit(initialize).result()
        if check:
            check_ai.main()
        else:
            launch.main()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--check", action="store_true", help="Run synthetic checks only"
    )
    args = parser.parse_args()
    os.environ["WORKTWIN_MODEL_URL"] = LOCAL_URL
    os.environ["WORKTWIN_MODEL"] = "Qwen2.5-0.5B-Instruct-Q4_K_M"
    with ThreadPoolExecutor(1) as pool:
        stack = ExitStack()
        try:
            server(pool, stack, args.check)
        finally:
            pool.submit(stack.close).result()


if __name__ == "__main__":
    main()
