"""DocuAgent AI — FastAPI application entry point.

    uvicorn app.main:app --reload --port 8000      (from the backend/ folder)
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.database.session import init_db
from app.routes import dataset, documentation, drift, evaluation, llm, projects, system, training
from app.services.watcher import watcher_manager

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield
    watcher_manager.stop_all()


settings = get_settings()
app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan,
              description="Static-analysis-first documentation agent with its own trained models (DocGen from scratch, LoRA fine-tune).")
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
                   allow_credentials=False, allow_methods=["*"], allow_headers=["*"])
for module in (system, projects, documentation, drift, llm, dataset, training, evaluation):
    app.include_router(module.router)
