"""Async HTTP client for the tabductor browser automation API."""

from __future__ import annotations

from typing import Any

import httpx

from osint_harness.config import settings
from osint_harness.models.schemas import (
    BrowserSessionState,
    NavigateResult,
    RunJsResult,
    ScreenshotResult,
)


class TabductorError(Exception):
    def __init__(self, message: str, status_code: int = 0) -> None:
        super().__init__(message)
        self.status_code = status_code


class TabductorClient:
    def __init__(self, base_url: str | None = None) -> None:
        self._base_url = (base_url or settings.tabductor_url).rstrip("/")
        self._client = httpx.AsyncClient(base_url=self._base_url)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def close(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> TabductorClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _get(self, path: str, **params: Any) -> Any:
        resp = await self._client.get(path, params={k: v for k, v in params.items() if v is not None})
        return self._unwrap(resp)

    async def _post(self, path: str, body: dict[str, Any] | None = None) -> Any:
        resp = await self._client.post(path, json=body)
        return self._unwrap(resp)

    @staticmethod
    def _unwrap(resp: httpx.Response) -> Any:
        if resp.status_code >= 400:
            try:
                detail = resp.json()
                msg = detail.get("error") or detail.get("message") or resp.text
            except Exception:
                msg = resp.text
            raise TabductorError(msg, status_code=resp.status_code)
        return resp.json()

    # ------------------------------------------------------------------
    # Endpoints
    # ------------------------------------------------------------------

    async def health(self) -> dict[str, Any]:
        return await self._get("/health")

    async def list_sessions(self, profile: str | None = None) -> list[BrowserSessionState]:
        data = await self._get("/sessions", profile=profile)
        return [BrowserSessionState.model_validate(s) for s in data["sessions"]]

    async def get_session(self, session_id: str) -> BrowserSessionState:
        data = await self._get(f"/sessions/{session_id}")
        return BrowserSessionState.model_validate(data["session"])

    async def navigate(
        self,
        session_id: str,
        url: str,
        *,
        wait_until: str = "url-change",
        timeout_ms: int = 5000,
    ) -> NavigateResult:
        body: dict[str, Any] = {"url": url, "waitUntil": wait_until, "timeoutMs": timeout_ms}
        data = await self._post(f"/sessions/{session_id}/navigate", body)
        return NavigateResult.model_validate(data)

    async def run_js(
        self,
        session_id: str,
        code: str,
        *,
        args: Any = None,
        timeout_ms: int = 30000,
    ) -> RunJsResult:
        body: dict[str, Any] = {"code": code, "timeoutMs": timeout_ms}
        if args is not None:
            body["args"] = args
        data = await self._post(f"/sessions/{session_id}/run-js", body)
        return RunJsResult.model_validate(data)

    async def screenshot(self, session_id: str) -> ScreenshotResult:
        data = await self._post(f"/sessions/{session_id}/screenshot")
        return ScreenshotResult.model_validate(data)

    async def go_back(self, session_id: str) -> NavigateResult:
        data = await self._post(f"/sessions/{session_id}/go-back")
        return NavigateResult.model_validate(data)

    async def go_forward(self, session_id: str) -> NavigateResult:
        data = await self._post(f"/sessions/{session_id}/go-forward")
        return NavigateResult.model_validate(data)

    async def wait(self, session_id: str, seconds: float) -> None:
        await self._post(f"/sessions/{session_id}/wait", {"time": seconds})

    async def console_logs(self, session_id: str) -> list[dict[str, Any]]:
        data = await self._get(f"/sessions/{session_id}/console-logs")
        return data["logs"]

    async def new_tab(
        self,
        session_id: str,
        url: str,
        *,
        auto_connect: bool = True,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"sessionId": session_id, "url": url, "autoConnect": auto_connect}
        return await self._post("/sessions/new-tab", body)
