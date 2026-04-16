"""Investigation routes."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from osint_harness.models.db import InvestigationRow, async_session
from osint_harness.models.schemas import Investigation, InvestigationCreate

router = APIRouter()


@router.post("/", response_model=Investigation)
async def create_investigation(request: InvestigationCreate) -> Investigation:
    row = InvestigationRow(name=request.name, description=request.description)
    async with async_session() as session:
        session.add(row)
        await session.commit()
        await session.refresh(row)
    return Investigation(id=row.id, name=row.name, description=row.description, created_at=row.created_at)


@router.get("/", response_model=list[Investigation])
async def list_investigations() -> list[Investigation]:
    async with async_session() as session:
        result = await session.execute(
            select(InvestigationRow).order_by(InvestigationRow.created_at.desc())
        )
        rows = result.scalars().all()
    return [
        Investigation(id=r.id, name=r.name, description=r.description, created_at=r.created_at)
        for r in rows
    ]


@router.get("/{investigation_id}", response_model=Investigation)
async def get_investigation(investigation_id: uuid.UUID) -> Investigation:
    async with async_session() as session:
        row = await session.get(InvestigationRow, investigation_id)
    if not row:
        raise HTTPException(status_code=404, detail="Investigation not found")
    return Investigation(id=row.id, name=row.name, description=row.description, created_at=row.created_at)
