"""Browser session routes — proxy to tabductor."""
from fastapi import APIRouter
from osint_harness.clients.tabductor import TabductorClient
from osint_harness.models.schemas import BrowserSessionState

router = APIRouter()


@router.get("/")
async def list_sessions(profile: str | None = None) -> list[BrowserSessionState]:
    async with TabductorClient() as client:
        return await client.list_sessions(profile=profile)


@router.get("/{session_id}")
async def get_session(session_id: str) -> BrowserSessionState:
    async with TabductorClient() as client:
        return await client.get_session(session_id)


@router.post("/{session_id}/navigate")
async def navigate(session_id: str, url: str):
    async with TabductorClient() as client:
        return await client.navigate(session_id, url)


@router.post("/{session_id}/screenshot")
async def screenshot(session_id: str):
    async with TabductorClient() as client:
        return await client.screenshot(session_id)
