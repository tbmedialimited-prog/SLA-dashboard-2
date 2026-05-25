"""Mintsoft API client.

Auth: send the API key directly as the `ms-apikey` header on every request.
No login/token-exchange step is needed.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any

import httpx

from .config import settings

log = logging.getLogger(__name__)


class MintsoftError(Exception):
    pass


class MintsoftClient:
    def __init__(self) -> None:
        self.base_url = settings.mintsoft_base_url.rstrip("/")
        self.api_key = settings.mintsoft_api_key
        self._lock = asyncio.Lock()
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=15.0))

    async def close(self) -> None:
        await self._client.aclose()

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        if not self.api_key:
            raise MintsoftError("MINTSOFT_API_KEY is not set in Secrets")
        headers = kwargs.pop("headers", {})
        headers = {**headers, "ms-apikey": self.api_key, "Accept": "application/json"}
        url = f"{self.base_url}{path}"
        if settings.debug_api:
            log.info("Mintsoft %s %s params=%s", method, url, kwargs.get("params"))
        r = await self._client.request(method, url, headers=headers, **kwargs)
        if r.status_code >= 400:
            raise MintsoftError(f"Mintsoft {method} {path} -> {r.status_code}: {r.text[:300]}")
        if not r.content:
            return None
        try:
            return r.json()
        except Exception:
            return r.text

    async def get_orders(
        self,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        page: int = 1,
        page_size: int = 200,
    ) -> list[dict]:
        """Fetch a page of orders via /api/Order/List."""
        params: dict[str, Any] = {"PageNumber": page, "PageSize": page_size}
        if start:
            params["OrderDateStart"] = start.strftime("%Y-%m-%d")
        if end:
            params["OrderDateEnd"] = end.strftime("%Y-%m-%d")
        data = await self._request("GET", "/api/Order/List", params=params)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return data.get("Results") or data.get("Orders") or data.get("data") or []
        return []

    async def iter_orders(self, *, start: datetime, end: datetime, page_size: int = 200):
        page = 1
        while True:
            batch = await self.get_orders(start=start, end=end, page=page, page_size=page_size)
            if not batch:
                return
            for o in batch:
                yield o
            if len(batch) < page_size:
                return
            page += 1

    async def get_order_detail(self, order_id: int) -> dict | None:
        try:
            return await self._request("GET", f"/api/Order/{order_id}")
        except MintsoftError as e:
            log.warning("Failed to fetch order %s: %s", order_id, e)
            return None

    async def get_clients(self) -> list[dict]:
        try:
            data = await self._request("GET", "/api/Client")
            if isinstance(data, list):
                return data
            return data.get("Results") or []
        except MintsoftError:
            return []


mintsoft_client = MintsoftClient()
