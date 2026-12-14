"""Small client for the Energietracker API (no SDK, aiohttp of Home Assistant)."""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp

from .const import REQUEST_TIMEOUT
from .logic import answer_kind, app_too_old, auth_headers, endpoint, error_code, unwrap


class EnergietrackerError(Exception):
    """Base class."""


class CannotConnect(EnergietrackerError):
    """The app is not reachable."""


class InvalidAuth(EnergietrackerError):
    """Sign-in is on and the read key is missing or wrong (401/403)."""


class InvalidResponse(EnergietrackerError):
    """The answer is not what Energietracker sends (another service at that address?)."""


class AppTooOld(EnergietrackerError):
    """Energietracker is older than 3.9.0 (no ``/api/todo`` yet)."""

    def __init__(self, version: str) -> None:
        super().__init__(version)
        self.version = version


class NotSupported(EnergietrackerError):
    """The app does not know this endpoint yet (404 for a route that came with a later version)."""


class ReadOnlyKey(EnergietrackerError):
    """The key may only read (``errors.auth.readOnlyKey``): a write needs a key with more rights. Not a re-login."""


class Refused(EnergietrackerError):
    """The app refuses a write for a reason of its own (404, 409, 422): ``code`` is its catalogue key."""

    def __init__(self, status: int, code: str | None) -> None:
        super().__init__(f"HTTP {status} {code or ''}".strip())
        self.status = status
        self.code = code


class EnergietrackerClient:
    """Reads ``/api/summary``, ``/api/todo`` and ``/api/calendar``; ticks off with ``POST /api/todo/done``."""

    def __init__(self, session: aiohttp.ClientSession, base: str, token: str | None) -> None:
        self._session = session
        self._base = base
        self._headers = {"Accept": "application/json", **auth_headers(token)}

    async def _request(self, method: str, name: str, body: dict[str, Any] | None = None, *, optional: bool = False) -> dict[str, Any]:
        """One call. 401 and 403 are a wrong or missing key (re-login), except the 403 of a key that may only read;
        ``optional``: a 404 means the app does not know the endpoint yet. A write refused for a reason of the app
        (404, 409, 422) raises :class:`Refused` with its code."""
        try:
            async with self._session.request(
                method,
                endpoint(self._base, name),
                headers=self._headers,
                json=body,
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
                allow_redirects=False,
            ) as resp:
                status = resp.status
                try:
                    payload = await resp.json(content_type=None)
                except ValueError:
                    payload = None
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise CannotConnect(str(err)) from err
        code = error_code(payload)
        kind = answer_kind(method, status, code, optional)
        if kind == "read_only_key":
            raise ReadOnlyKey(code)
        if kind == "invalid_auth":
            raise InvalidAuth
        if kind == "not_supported":
            raise NotSupported(name)
        if kind == "refused":
            raise Refused(status, code)
        if kind != "ok":
            raise InvalidResponse(f"HTTP {status}")
        if payload is None:
            raise InvalidResponse("no JSON")
        try:
            return unwrap(payload)
        except ValueError as err:
            raise InvalidResponse("no data") from err

    async def _get(self, name: str) -> dict[str, Any]:
        return await self._request("GET", name)

    async def todo(self) -> dict[str, Any]:
        return await self._get("todo")

    async def calendar(self) -> dict[str, Any]:
        """Calendar with deadlines and advance payments (Energietracker 3.15.0; older: :class:`NotSupported`)."""
        return await self._request("GET", "calendar", optional=True)

    async def todo_done(self, uid: str, occurrence: str) -> dict[str, Any]:
        """Tick off one item of "To do" (Energietracker 3.15.0). The key needs scope "Read and tick off" (or more);
        a read key raises :class:`ReadOnlyKey`, a reason of the app :class:`Refused`."""
        return await self._request("POST", "todo/done", {"uid": uid, "occurrence": occurrence})

    async def summary(self) -> dict[str, Any]:
        return await self._get("summary")

    async def fetch(self) -> tuple[dict[str, Any], dict[str, Any]]:
        """Summary and "To do"; the summary first, it tells the app version.

        ``/api/summary`` exists since Energietracker 3.1.0, ``/api/todo`` since
        3.9.0: an older app raises :class:`AppTooOld` instead of a 404.
        """
        summary = await self.summary()
        if (version := app_too_old(summary)) is not None:
            raise AppTooOld(version)
        return summary, await self.todo()
