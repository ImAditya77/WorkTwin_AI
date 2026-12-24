"""Start the local ledger and dashboard together. Reserve both ports before startup."""

import os
import socket
import time
from contextlib import ExitStack, contextmanager
from threading import Thread

import uvicorn


@contextmanager
def listen(port=0, host="127.0.0.1"):
    with socket.socket() as sock:
        sock.bind((host, port))
        sock.listen(128)
        yield sock


@contextmanager
def service(app, sock):
    server = uvicorn.Server(
        uvicorn.Config(app, log_level="warning", timeout_graceful_shutdown=4)
    )
    thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        for _ in range(300):
            if server.started:
                break
            if not thread.is_alive():
                raise RuntimeError("Local server failed to start.")
            time.sleep(0.05)
        if not server.started:
            raise RuntimeError("Local server startup timed out.")
        yield f"http://127.0.0.1:{sock.getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join(6)


def main():
    if os.getenv("RAILWAY_ENVIRONMENT_ID") or os.getenv("RAILWAY_PROJECT_ID"):
        from scripts.cloud import main as cloud_main

        return cloud_main()
    headless = os.environ.get("WORKTWIN_HEADLESS") == "1"
    host = (
        "0.0.0.0"
        if headless and os.environ.get("WORKTWIN_CONTAINER") == "1"
        else "127.0.0.1"
    )
    with ExitStack() as stack:
        try:
            ledger = stack.enter_context(listen(8001, host))
            dashboard = stack.enter_context(listen(8000, host))
        except OSError as exc:
            raise SystemExit(
                "Port 8000 or 8001 is busy. Finish the existing session before starting another."
            ) from exc
        if headless:
            from scripts.sample import seed

            seed()
        from apps.mock_portal.main import create_app

        stack.enter_context(service(create_app(), ledger))
        print("WorkTwin dashboard http://127.0.0.1:8000", flush=True)
        uvicorn.Server(
            uvicorn.Config("apps.api.main:app", timeout_graceful_shutdown=5)
        ).run(sockets=[dashboard])


if __name__ == "__main__":
    main()
