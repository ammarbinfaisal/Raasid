"""Append-only audit logger — records every harness action with LLM call metadata."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select

from osint_harness.models.db import AuditRow, async_session
from osint_harness.models.schemas import AuditEntry, LLMProvider, LLMResponse


class AuditLogger:

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_entry(row: AuditRow) -> AuditEntry:
        llm_calls = [LLMResponse.model_validate(c) for c in (row.llm_calls or [])]
        return AuditEntry(
            id=row.id,
            timestamp=row.timestamp,
            action=row.action,
            task_id=row.task_id,
            identity_id=row.identity_id,
            target_url=row.target_url,
            details=row.details or {},
            llm_calls=llm_calls,
            duration_ms=row.duration_ms,
        )

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    async def log(
        self,
        action: str,
        *,
        task_id: uuid.UUID | None = None,
        identity_id: uuid.UUID | None = None,
        target_url: str | None = None,
        details: dict[str, Any] | None = None,
        llm_calls: list[LLMResponse] | None = None,
        duration_ms: int = 0,
    ) -> AuditEntry:
        """Write an audit entry to the database."""
        serialised_calls = [c.model_dump() for c in llm_calls] if llm_calls else []

        async with async_session() as session:
            row = AuditRow(
                id=uuid.uuid4(),
                action=action,
                task_id=task_id,
                identity_id=identity_id,
                target_url=target_url,
                details=details or {},
                llm_calls=serialised_calls,
                duration_ms=duration_ms,
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return self._row_to_entry(row)

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    async def get_entries(
        self,
        *,
        task_id: uuid.UUID | None = None,
        identity_id: uuid.UUID | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AuditEntry]:
        """Query audit entries with optional filters."""
        async with async_session() as session:
            stmt = select(AuditRow).order_by(AuditRow.timestamp.desc())

            if task_id is not None:
                stmt = stmt.where(AuditRow.task_id == task_id)
            if identity_id is not None:
                stmt = stmt.where(AuditRow.identity_id == identity_id)

            stmt = stmt.offset(offset).limit(limit)
            result = await session.execute(stmt)
            rows = result.scalars().all()
            return [self._row_to_entry(row) for row in rows]

    async def get_llm_cost_summary(self) -> dict[str, Any]:
        """Sum up LLM costs across all audit entries.

        Returns::

            {
                "total_cost_usd": float,
                "total_calls": int,
                "by_provider": {
                    "anthropic": {"cost_usd": float, "calls": int},
                    "openai":    {"cost_usd": float, "calls": int},
                    ...
                },
            }
        """
        total_cost: float = 0.0
        total_calls: int = 0
        by_provider: dict[str, dict[str, Any]] = {}

        async with async_session() as session:
            result = await session.execute(select(AuditRow))
            rows = result.scalars().all()

        for row in rows:
            for call_dict in (row.llm_calls or []):
                call = LLMResponse.model_validate(call_dict)
                total_cost += call.cost_usd
                total_calls += 1

                provider_key = call.provider.value if isinstance(call.provider, LLMProvider) else str(call.provider)
                bucket = by_provider.setdefault(provider_key, {"cost_usd": 0.0, "calls": 0})
                bucket["cost_usd"] += call.cost_usd
                bucket["calls"] += 1

        return {
            "total_cost_usd": total_cost,
            "total_calls": total_calls,
            "by_provider": by_provider,
        }
