from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from apps.api.dashboard import router as dashboard_router
from apps.api.demos import router
from apps.api.runs import router as runs_router
from apps.api.studio import router as studio_router


@asynccontextmanager
async def lifespan(app):
    from apps.api import runs

    runs.runs.recover_interruption()
    yield


app = FastAPI(title="WorkTwin AI", lifespan=lifespan)
app.include_router(router)
app.include_router(studio_router)
app.include_router(runs_router)
app.include_router(dashboard_router)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
root = Path("data/synthetic_invoices/development")


@app.get("/api/invoices")
def invoices():
    return sorted(p.name for p in root.glob("WT-*.pdf"))


app.mount("/samples", StaticFiles(directory=root, check_dir=False))
app.mount("/", StaticFiles(directory="apps/web/dist", html=True, check_dir=False))
