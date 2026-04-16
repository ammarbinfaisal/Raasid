"""Task management routes."""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from osint_harness.models.db import TaskRow, async_session
from osint_harness.models.schemas import TaskCreate, TaskState, TaskStatus, TaskType

router = APIRouter()


def _row_to_state(row: TaskRow) -> TaskState:
    return TaskState(
        id=row.id,
        task_type=TaskType(row.task_type),
        status=TaskStatus(row.status),
        params=row.params or {},
        result=row.result,
        error=row.error,
        identity_id=row.identity_id,
        investigation_id=row.investigation_id,
        created_at=row.created_at,
        started_at=row.started_at,
        completed_at=row.completed_at,
    )


@router.post("/", response_model=TaskState)
async def create_task(request: TaskCreate) -> TaskState:
    row = TaskRow(
        id=uuid.uuid4(),
        task_type=request.task_type.value,
        status=TaskStatus.PENDING.value,
        params=request.params,
        identity_id=request.identity_id,
        investigation_id=request.investigation_id,
        priority=request.priority,
    )
    async with async_session() as session:
        session.add(row)
        await session.commit()
        await session.refresh(row)
    return _row_to_state(row)


@router.get("/", response_model=list[TaskState])
async def list_tasks(
    status: TaskStatus | None = Query(default=None),
    task_type: TaskType | None = Query(default=None),
    identity_id: uuid.UUID | None = Query(default=None),
    investigation_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
) -> list[TaskState]:
    async with async_session() as session:
        stmt = select(TaskRow).order_by(TaskRow.created_at.desc())

        if status is not None:
            stmt = stmt.where(TaskRow.status == status.value)
        if task_type is not None:
            stmt = stmt.where(TaskRow.task_type == task_type.value)
        if identity_id is not None:
            stmt = stmt.where(TaskRow.identity_id == identity_id)
        if investigation_id is not None:
            stmt = stmt.where(TaskRow.investigation_id == investigation_id)

        stmt = stmt.offset(offset).limit(limit)
        result = await session.execute(stmt)
        rows = result.scalars().all()

    return [_row_to_state(row) for row in rows]


@router.get("/{task_id}", response_model=TaskState)
async def get_task(task_id: uuid.UUID) -> TaskState:
    async with async_session() as session:
        row = await session.get(TaskRow, task_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return _row_to_state(row)


@router.post("/{task_id}/cancel", response_model=TaskState)
async def cancel_task(task_id: uuid.UUID) -> TaskState:
    async with async_session() as session:
        row = await session.get(TaskRow, task_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Task not found")
        if row.status not in (TaskStatus.PENDING.value, TaskStatus.RUNNING.value):
            raise HTTPException(
                status_code=409,
                detail=f"Cannot cancel a task with status '{row.status}'",
            )
        row.status = TaskStatus.CANCELLED.value
        await session.commit()
        await session.refresh(row)
    return _row_to_state(row)
