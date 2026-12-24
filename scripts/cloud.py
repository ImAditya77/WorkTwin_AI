"""Single-operator deployment behind Railway's TLS edge."""

import base64
import os
import re
import secrets
from contextlib import ExitStack
from pathlib import Path

import uvicorn
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import PlainTextResponse

from scripts.launch import listen, service


class Gateway:
    def __init__(self, dashboard, ledger, host, password):
        if not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", host):
            raise ValueError("Configure a public DNS hostname without scheme or port.")
        if not re.fullmatch(r"[!-~]{24,128}", password) or len(set(password)) < 10:
            raise ValueError(
                "Set WORKTWIN_PASSWORD to a random 24-128 character ASCII secret."
            )
        self.host = host
        self.auth = b"Basic " + base64.b64encode(("operator:" + password).encode())
        self.dashboard = dashboard
        self.ledger = ledger

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.dashboard(scope, receive, send)
        if scope["type"] != "http":
            return await send({"type": "websocket.close", "code": 1008})
        headers = Headers(scope=scope)
        method = scope["method"]
        path = scope["path"]

        async def reply(status, message, **extra):
            response = PlainTextResponse(
                message,
                status_code=status,
                headers={"Cache-Control": "no-store", **extra},
            )
            await response(scope, receive, send)

        if path == "/healthz" and method == "GET":
            return await reply(200, "ok")
        if headers.getlist("host") != [self.host] or headers.getlist(
            "x-forwarded-proto"
        ) != ["https"]:
            return await reply(403, "Use the configured HTTPS address.")
        auth = headers.getlist("authorization")
        if len(auth) != 1 or not secrets.compare_digest(
            auth[0].encode("latin-1"), self.auth
        ):
            return await reply(
                401,
                "Operator sign-in required.",
                **{"WWW-Authenticate": 'Basic realm="WorkTwin"'},
            )
        if method not in {"GET", "HEAD"} and headers.getlist("origin") != [
            "https://" + self.host
        ]:
            return await reply(403, "Use the WorkTwin dashboard.")
        # Keep the application's local origin checks and never pass credentials
        # to either backend. Only the authenticated edge handles public origins.
        inner = dict(scope, scheme="http", headers=list(scope["headers"]))
        local = MutableHeaders(scope=inner)
        del local["authorization"]
        local["host"] = "127.0.0.1"
        if "origin" in local:
            local["origin"] = "http://127.0.0.1"

        async def secured(message):
            if message["type"] == "http.response.start":
                response = MutableHeaders(scope=message)
                response["Cache-Control"] = "private, no-store"
                response["X-Content-Type-Options"] = "nosniff"
                response["Referrer-Policy"] = "no-referrer"
                response["X-Frame-Options"] = "SAMEORIGIN"
                response["Strict-Transport-Security"] = "max-age=31536000"
                response["X-Robots-Tag"] = "noindex, nofollow"
                if response.get("location", "").startswith("http://127.0.0.1/"):
                    response["location"] = response["location"][
                        len("http://127.0.0.1") :
                    ]
            await send(message)

        target = (
            self.ledger
            if path == "/ledger" or path.startswith("/ledger/")
            else self.dashboard
        )
        await target(inner, receive, secured)


def prepare_storage():
    mount = Path("artifacts").resolve()
    if os.getenv("RAILWAY_VOLUME_MOUNT_PATH") != str(mount) or not mount.is_dir():
        raise SystemExit(
            "Mount persistent storage at /opt/worktwin/artifacts before starting."
        )
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        # Railway volumes can arrive owned by root. Drop privileges before
        # opening the network, importing the application or starting Chromium.
        os.chown(mount, 10001, 10001)
        os.setgroups([])
        os.setgid(10001)
        os.setuid(10001)
        os.environ["HOME"] = "/home/worktwin"
    if not os.access(mount, os.W_OK):
        raise SystemExit("The WorkTwin user needs write access to the volume.")


def main():
    password = os.environ.pop("WORKTWIN_PASSWORD", "")
    host = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "")
    port = int(os.environ.get("PORT", "8080"))
    if port == 8001:
        raise SystemExit("Port 8001 is reserved for the internal ledger.")
    prepare_storage()
    os.environ["WORKTWIN_HEADLESS"] = "1"
    os.environ["WORKTWIN_RUN_DIR"] = "artifacts"
    from apps.api.main import app
    from apps.mock_portal.main import create_app
    from scripts.sample import seed

    portal = create_app(prefix="/ledger")
    gateway = Gateway(app, portal, host, password)
    seed()
    with ExitStack() as stack:
        sock = stack.enter_context(listen(8001))
        stack.enter_context(service(create_app(), sock))
        uvicorn.run(
            gateway,
            host="0.0.0.0",
            port=port,
            proxy_headers=False,
            access_log=False,
            timeout_graceful_shutdown=10,
        )


if __name__ == "__main__":
    main()
