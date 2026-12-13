"""Private Forge runtime. One loopback listener serves the bundle and six applications."""
from contextlib import asynccontextmanager, AsyncExitStack
import os
from pathlib import Path
import sys

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend import erp, forge_api, agent_api, impact_api, recovery_api, approval_api
from backend import local_pg

PORT = int(os.getenv("FORGE_PORT", "8090"))
ROOT = Path(__file__).resolve().parents[1]
services = dict(erp=erp,graph=forge_api,agent=agent_api,impact=impact_api,
                recovery=recovery_api,approval=approval_api)


@asynccontextmanager
async def lifespan(app):
    for key, name in [("FORGE_ERP_URL","erp"),("FORGE_ONTOLOGY_URL","graph"),
                      ("FORGE_AGENT_API","agent"),("FORGE_IMPACT_API","impact")]:
        os.environ[key] = f"http://127.0.0.1:{PORT}/api/{name}"
    async with AsyncExitStack() as stack:
        for module in services.values():
            await stack.enter_async_context(module.lifespan(module.app))
        yield


app = FastAPI(title="Forge Private", lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1","localhost"])


@app.middleware("http")
async def local_only(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin and origin not in (f"http://127.0.0.1:{PORT}",f"http://localhost:{PORT}"):
        return JSONResponse({"detail":"Local requests only"},403)
    if request.headers.get("sec-fetch-site") == "cross-site" and request.method != "GET":
        return JSONResponse({"detail":"Cross-site write refused"},403)
    response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health():
    return erp.health()


for name, module in services.items():
    app.mount("/api/"+name, module.app)
app.mount("/", StaticFiles(directory=ROOT/"dashboard"/"dist", html=True))


if __name__ == "__main__":
    if not os.getenv("FORGE_DATABASE_URL"):
        local_pg.main("start")
    uvicorn.run(app, host="127.0.0.1", port=PORT, access_log=False, log_config=None)
