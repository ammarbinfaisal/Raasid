"""Async client for the mailboxes email API."""

from __future__ import annotations

import asyncio
import re
import secrets
import time
from typing import Any

import httpx

from osint_harness.config import settings
from osint_harness.models.schemas import EmailMessage


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class EmailClientError(Exception):
    def __init__(self, message: str, status_code: int = 0) -> None:
        super().__init__(message)
        self.status_code = status_code


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


class EmailClient:
    def __init__(
        self,
        base_url: str | None = None,
        domain: str | None = None,
    ) -> None:
        self._base_url: str = (base_url or settings.mailboxes_url).rstrip("/")
        self._domain: str = domain or settings.mailboxes_domain
        self._http: httpx.AsyncClient = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=30.0,
        )

    # ------------------------------------------------------------------
    # Context manager
    # ------------------------------------------------------------------

    async def close(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> EmailClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _raise_for_status(self, response: httpx.Response, context: str = "") -> None:
        if response.is_error:
            detail = context or response.url.path
            try:
                body = response.json()
                msg = body.get("detail") or body.get("message") or str(body)
            except Exception:
                msg = response.text or response.reason_phrase
            raise EmailClientError(
                f"{detail}: HTTP {response.status_code} — {msg}",
                status_code=response.status_code,
            )

    def _parse_address(self, email_address: str) -> tuple[str, str]:
        """Split ``user@domain`` into ``(username, domain)``."""
        parts = email_address.split("@", 1)
        if len(parts) != 2 or not parts[0] or not parts[1]:
            raise EmailClientError(
                f"Invalid email address: {email_address!r}"
            )
        return parts[0], parts[1]

    def _parse_email_list(self, data: Any) -> list[EmailMessage]:
        raw_list: list[Any] = data if isinstance(data, list) else data.get("emails", [])
        return [EmailMessage.model_validate(item) for item in raw_list]

    # ------------------------------------------------------------------
    # Address management
    # ------------------------------------------------------------------

    async def create_address(self, username: str | None = None) -> str:
        """Create a mailbox and return the full ``username@domain`` address.

        If *username* is ``None`` a random name is generated in the form
        ``osint_<8 hex chars>``.
        """
        if username is None:
            username = f"osint_{secrets.token_hex(4)}"

        response = await self._http.post(
            "/api/users",
            json={"username": username, "domain": self._domain},
        )
        self._raise_for_status(response, f"create_address({username!r})")
        return f"{username}@{self._domain}"

    async def delete_address(self, email_address: str) -> None:
        """Delete the mailbox for *email_address*."""
        username, domain = self._parse_address(email_address)
        response = await self._http.delete(f"/api/users/{username}/{domain}")
        self._raise_for_status(response, f"delete_address({email_address!r})")

    # ------------------------------------------------------------------
    # Reading mail
    # ------------------------------------------------------------------

    async def check_inbox(
        self,
        email_address: str,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[EmailMessage]:
        """Return messages in the inbox for *email_address*."""
        username, domain = self._parse_address(email_address)
        response = await self._http.get(
            "/api/emails",
            params={
                "username": username,
                "domain": domain,
                "limit": limit,
                "offset": offset,
            },
        )
        self._raise_for_status(response, f"check_inbox({email_address!r})")
        return self._parse_email_list(response.json())

    async def get_email(self, email_id: int) -> EmailMessage:
        """Fetch a single message by *email_id*."""
        response = await self._http.get(f"/api/emails/{email_id}")
        self._raise_for_status(response, f"get_email({email_id})")
        return EmailMessage.model_validate(response.json())

    async def get_email_raw(self, email_id: int) -> str:
        """Return the raw RFC-2822 text of a message."""
        response = await self._http.get(f"/api/emails/{email_id}/raw")
        self._raise_for_status(response, f"get_email_raw({email_id})")
        return response.text

    async def delete_email(self, email_id: int) -> None:
        """Delete a single message by *email_id*."""
        response = await self._http.delete(f"/api/emails/{email_id}")
        self._raise_for_status(response, f"delete_email({email_id})")

    # ------------------------------------------------------------------
    # Polling
    # ------------------------------------------------------------------

    async def wait_for_email(
        self,
        email_address: str,
        *,
        subject_pattern: str | None = None,
        from_pattern: str | None = None,
        timeout_seconds: float = 120.0,
        poll_interval: float = 3.0,
    ) -> EmailMessage:
        """Poll the inbox until a matching message arrives or *timeout_seconds* elapses.

        Raises :class:`EmailClientError` on timeout.
        """
        subject_re = re.compile(subject_pattern, re.IGNORECASE) if subject_pattern else None
        from_re = re.compile(from_pattern, re.IGNORECASE) if from_pattern else None

        deadline = time.monotonic() + timeout_seconds
        seen_ids: set[int] = set()

        while True:
            emails = await self.check_inbox(email_address)

            for msg in emails:
                if msg.id in seen_ids:
                    continue
                seen_ids.add(msg.id)

                if subject_re and not subject_re.search(msg.subject):
                    continue
                if from_re and not from_re.search(msg.from_addr):
                    continue

                # Fetch full body if not included in the list response
                if msg.body is None:
                    msg = await self.get_email(msg.id)

                return msg

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise EmailClientError(
                    f"Timed out after {timeout_seconds}s waiting for email "
                    f"(subject_pattern={subject_pattern!r}, "
                    f"from_pattern={from_pattern!r}) "
                    f"in {email_address!r}"
                )

            await asyncio.sleep(min(poll_interval, remaining))

    # ------------------------------------------------------------------
    # Extraction helpers
    # ------------------------------------------------------------------

    @staticmethod
    def extract_verification_code(text: str) -> str | None:
        """Return the first 4-8 digit verification code found in *text*, or ``None``."""
        # Prefer codes preceded by a label keyword so plain prose numbers are
        # not accidentally matched (e.g. "your code is 123456").
        labelled = re.search(
            r"(?:code|otp|pin|token|verification)[^\d]{0,20}(\d{4,8})",
            text,
            re.IGNORECASE,
        )
        if labelled:
            return labelled.group(1)

        # Fall back to any standalone 4-8 digit run not embedded in a longer number
        standalone = re.search(r"(?<!\d)(\d{4,8})(?!\d)", text)
        if standalone:
            return standalone.group(1)

        return None

    @staticmethod
    def extract_verification_link(text: str) -> str | None:
        """Return the first ``http(s)://`` URL found in *text*, or ``None``."""
        match = re.search(r"https?://\S+", text)
        if match:
            # Strip trailing punctuation that is unlikely to be part of the URL
            url = match.group(0).rstrip(".,;:\"')")
            return url
        return None
