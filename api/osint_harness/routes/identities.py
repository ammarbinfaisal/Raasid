"""Identity management routes."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from osint_harness.clients.email import EmailClient
from osint_harness.identity import IdentityManager
from osint_harness.models.schemas import Account, Identity, IdentityCreate, Platform

router = APIRouter()


async def get_identity_manager():
    async with EmailClient() as email:
        yield IdentityManager(email)


class AddAccountRequest(BaseModel):
    platform: Platform
    username: str
    password: str


@router.post("/", response_model=Identity)
async def create_identity(
    request: IdentityCreate,
    manager: IdentityManager = Depends(get_identity_manager),
) -> Identity:
    return await manager.create_identity(request)


@router.get("/", response_model=list[Identity])
async def list_identities(
    manager: IdentityManager = Depends(get_identity_manager),
) -> list[Identity]:
    return await manager.list_identities()


@router.get("/{identity_id}", response_model=Identity)
async def get_identity(
    identity_id: uuid.UUID,
    manager: IdentityManager = Depends(get_identity_manager),
) -> Identity:
    try:
        return await manager.get_identity(identity_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Identity not found")


@router.post("/{identity_id}/accounts", response_model=Account)
async def add_account(
    identity_id: uuid.UUID,
    request: AddAccountRequest,
    manager: IdentityManager = Depends(get_identity_manager),
) -> Account:
    try:
        return await manager.add_account(
            identity_id,
            platform=request.platform,
            username=request.username,
            password=request.password,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="Identity not found")


@router.get("/{identity_id}/accounts", response_model=list[Account])
async def list_accounts(
    identity_id: uuid.UUID,
    manager: IdentityManager = Depends(get_identity_manager),
) -> list[Account]:
    try:
        # Verify the identity exists before listing accounts
        await manager.get_identity(identity_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Identity not found")
    return await manager.get_accounts(identity_id)
