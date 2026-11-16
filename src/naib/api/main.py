"""FastAPI application.

``/health`` reports that the process is up. ``/ready`` additionally checks that the
database answers, and returns 503 when it does not. Run endpoints live in
``naib.api.routes.runs``. When ``ui/dist`` exists (after ``npm run build``) the same
process serves the web panel, so the frontend bundle never needs an API key or a URL.
"""

from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Response, status
from fastapi.staticfiles import StaticFiles

from naib.api.routes import runs
from naib.settings import Settings, get_settings
from naib.store.db import database_reachable

app = FastAPI(
    title="Naib",
    version="1.0.0rc1",
    description="Arabic-first legal research assistant for Saudi commercial law",
)

SettingsDep = Annotated[Settings, Depends(get_settings)]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready(response: Response, settings: SettingsDep) -> dict[str, str]:
    if not database_reachable(settings.db_url, settings.db_connect_timeout_seconds):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not-ready", "database": "unreachable"}
    return {"status": "ready", "database": "reachable"}


@app.get("/config")
def config(settings: SettingsDep) -> dict[str, object]:
    """Non-secret settings the UI needs."""
    return {
        "evaluation_mode": settings.evaluation_mode,
        "provider": settings.llm_provider,
        "model": "fake-scripted" if settings.llm_provider == "fake" else settings.llm_model,
        "tool_call_budget": settings.tool_call_budget,
    }


app.include_router(runs.router, prefix="/api")

_UI_DIST = Path(__file__).parents[3] / "ui" / "dist"
if _UI_DIST.is_dir():
    app.mount("/", StaticFiles(directory=_UI_DIST, html=True), name="ui")
