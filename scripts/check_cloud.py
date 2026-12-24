"""Smoke-test the Railway entrypoint in a disposable, network-isolated CI container."""

import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

import httpx


def main():
    if os.getenv("WORKTWIN_DISPOSABLE_TEST") != "1" or any(Path("artifacts").iterdir()):
        raise SystemExit("Requires an empty disposable CI volume.")
    host = "worktwin.example.test"
    password = secrets.token_urlsafe(32)
    env = dict(
        os.environ,
        RAILWAY_PROJECT_ID="ci",
        RAILWAY_PUBLIC_DOMAIN=host,
        RAILWAY_VOLUME_MOUNT_PATH="/opt/worktwin/artifacts",
        PORT="8080",
        WORKTWIN_PASSWORD=password,
    )
    proc = subprocess.Popen([sys.executable, "-m", "scripts.cloud"], env=env)
    try:
        with httpx.Client(
            base_url="http://127.0.0.1:8080", trust_env=False, timeout=10
        ) as client:
            for _ in range(120):
                if proc.poll() is not None:
                    raise RuntimeError("Cloud process stopped.")
                try:
                    if client.get("/healthz").status_code == 200:
                        break
                except httpx.ConnectError:
                    pass
                time.sleep(0.5)
            else:
                raise RuntimeError("Startup timed out.")
            client.headers.update(
                {
                    "Host": host,
                    "X-Forwarded-Proto": "https",
                    "Origin": "https://" + host,
                }
            )
            assert client.get("/").status_code == 401
            client.auth = ("operator", password)
            assert client.get("/").is_success
            demo = client.get("/api/demos").raise_for_status().json()["saved"][0]
            draft = (
                client.post("/api/studio/draft", json={"demo": demo})
                .raise_for_status()
                .json()
            )
            assert draft["state"] == "draft"
            assert "0 saved" in client.get("/ledger/").text
            print("Cloud startup, password gate, sample drafting and ledger passed.")
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=20)


if __name__ == "__main__":
    main()
