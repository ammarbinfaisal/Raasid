"""Identity manager — creates and manages OSINT personas, emails, and platform accounts."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select

from osint_harness.clients.email import EmailClient
from osint_harness.models.db import AccountRow, IdentityRow, async_session
from osint_harness.models.schemas import (
    Account,
    AccountStatus,
    BrowserProfile,
    Identity,
    IdentityCreate,
    Persona,
    Platform,
)


class IdentityManager:
    def __init__(self, email_client: EmailClient) -> None:
        self._email = email_client

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_identity(row: IdentityRow) -> Identity:
        return Identity(
            id=row.id,
            persona=Persona.model_validate(row.persona),
            email=row.email,
            browser_profile=BrowserProfile.model_validate(row.browser_profile),
            notes=row.notes,
            created_at=row.created_at,
            last_used_at=row.last_used_at,
        )

    @staticmethod
    def _row_to_account(row: AccountRow) -> Account:
        return Account(
            id=row.id,
            identity_id=row.identity_id,
            platform=Platform(row.platform),
            username=row.username,
            password=row.password,
            status=AccountStatus(row.status),
            cookies_encrypted=row.cookies_encrypted,
            created_at=row.created_at,
            last_login_at=row.last_login_at,
        )

    # ------------------------------------------------------------------
    # Identity CRUD
    # ------------------------------------------------------------------

    async def create_identity(self, request: IdentityCreate) -> Identity:
        """Create a new OSINT identity with optional auto-created email."""
        email: str | None = None
        if request.auto_create_email:
            email = await self._email.create_address()

        identity_id = uuid.uuid4()
        profile_name = f"osint-{identity_id.hex[:8]}"

        browser_profile = request.browser_profile.model_copy(
            update={"profile_name": profile_name}
        )

        async with async_session() as session:
            row = IdentityRow(
                id=identity_id,
                persona=request.persona.model_dump(),
                email=email,
                browser_profile=browser_profile.model_dump(),
                notes=request.notes,
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return self._row_to_identity(row)

    async def get_identity(self, identity_id: uuid.UUID) -> Identity:
        """Load identity from DB."""
        async with async_session() as session:
            row = await session.get(IdentityRow, identity_id)
            if row is None:
                raise KeyError(f"Identity {identity_id} not found")
            return self._row_to_identity(row)

    async def list_identities(self) -> list[Identity]:
        """List all identities."""
        async with async_session() as session:
            result = await session.execute(select(IdentityRow))
            rows = result.scalars().all()
            return [self._row_to_identity(row) for row in rows]

    # ------------------------------------------------------------------
    # Account management
    # ------------------------------------------------------------------

    async def add_account(
        self,
        identity_id: uuid.UUID,
        platform: Platform,
        username: str,
        password: str,
    ) -> Account:
        """Register a platform account for this identity."""
        async with async_session() as session:
            row = AccountRow(
                id=uuid.uuid4(),
                identity_id=identity_id,
                platform=platform.value,
                username=username,
                password=password,
                status=AccountStatus.ACTIVE.value,
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return self._row_to_account(row)

    async def get_accounts(self, identity_id: uuid.UUID) -> list[Account]:
        """Get all accounts for an identity."""
        async with async_session() as session:
            result = await session.execute(
                select(AccountRow).where(AccountRow.identity_id == identity_id)
            )
            rows = result.scalars().all()
            return [self._row_to_account(row) for row in rows]

    async def update_account_status(
        self,
        account_id: uuid.UUID,
        status: AccountStatus,
    ) -> None:
        async with async_session() as session:
            row = await session.get(AccountRow, account_id)
            if row is None:
                raise KeyError(f"Account {account_id} not found")
            row.status = status.value
            await session.commit()

    async def touch_identity(self, identity_id: uuid.UUID) -> None:
        """Update last_used_at timestamp."""
        async with async_session() as session:
            row = await session.get(IdentityRow, identity_id)
            if row is None:
                raise KeyError(f"Identity {identity_id} not found")
            row.last_used_at = datetime.utcnow()
            await session.commit()
