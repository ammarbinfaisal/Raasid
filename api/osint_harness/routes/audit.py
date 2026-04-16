"""Audit log routes."""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter

from osint_harness.audit import AuditLogger

router = APIRouter()


@router.get("/")
async def list_audit_entries(
    task_id: uuid.UUID | None = None,
    identity_id: uuid.UUID | None = None,
    limit: int = 100,
    offset: int = 0,
):
    logger = AuditLogger()
    return await logger.get_entries(
        task_id=task_id, identity_id=identity_id, limit=limit, offset=offset
    )


@router.get("/costs")
async def llm_costs() -> dict[str, Any]:
    logger = AuditLogger()
    return await logger.get_llm_cost_summary()
