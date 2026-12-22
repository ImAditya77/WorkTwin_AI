from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

app = FastAPI(title="WorkTwin AI")
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
root = Path("data/synthetic_invoices/development")


@app.get("/api/invoices")
def invoices():
    return sorted(p.name for p in root.glob("WT-*.pdf"))


app.mount("/samples", StaticFiles(directory=root, check_dir=False))
app.mount("/", StaticFiles(directory="apps/web/dist", html=True, check_dir=False))
