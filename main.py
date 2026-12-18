from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from api.calls import router as calls_router, scheduler_router
from api.dashboard import router as dashboard_router
from api.doctors import router as doctors_router
from api.patients import router as patients_router
from db import get_supabase_client
from scheduler.daily_caller import DailyCallScheduler


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_supabase_client()
    scheduler = DailyCallScheduler()
    scheduler.start()
    app.state.scheduler = scheduler
    logger.info("🚀 Post-Discharge Guardian Agent started")

    yield

    scheduler.stop()
    logger.info("👋 Scheduler stopped cleanly")


app = FastAPI(
    title="Post-Discharge Guardian Agent",
    description="Automated multilingual post-discharge calling system",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(patients_router, prefix="/patients", tags=["patients"])
app.include_router(doctors_router, prefix="/doctors", tags=["doctors"])
app.include_router(calls_router, prefix="/calls", tags=["calls"])
app.include_router(scheduler_router, tags=["scheduler"])
app.include_router(dashboard_router, prefix="/dashboard", tags=["dashboard"])
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/manage")
async def management_ui() -> RedirectResponse:
    return RedirectResponse("/static/management.html")
