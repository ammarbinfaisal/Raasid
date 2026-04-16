"""OSINT Harness API server."""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from osint_harness.models.db import engine, Base
from osint_harness.routes import identities, tasks, sessions, audit, investigations


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create tables on startup (dev mode — alembic for prod)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


app = FastAPI(
    title="OSINT Harness",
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

app.include_router(identities.router, prefix="/api/identities", tags=["identities"])
app.include_router(tasks.router, prefix="/api/tasks", tags=["tasks"])
app.include_router(sessions.router, prefix="/api/sessions", tags=["sessions"])
app.include_router(audit.router, prefix="/api/audit", tags=["audit"])
app.include_router(investigations.router, prefix="/api/investigations", tags=["investigations"])


@app.get("/health")
async def health() -> dict[str, object]:
    return {"ok": True, "service": "osint-harness"}
