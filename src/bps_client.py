from __future__ import annotations

import random
import time
from typing import Any

import requests

from src.config import BPS_BASE_URL, BPS_DOMAIN_NASIONAL, get_api_key

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class BpsApiError(RuntimeError):
    """Error aman dari BPS API dengan API key yang sudah disamarkan."""


class BpsClient:
    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = BPS_BASE_URL,
        timeout: int = 30,
        max_retries: int = 4,
        base_sleep: float = 0.5,
    ) -> None:
        self.api_key = (api_key or get_api_key()).strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.base_sleep = base_sleep
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})

    def _redact(self, text: str) -> str:
        if not self.api_key:
            return text
        return text.replace(self.api_key, "***")

    def _build_url(self, resource_path: str, page: int | None = None) -> str:
        clean = resource_path.strip("/")
        page_seg = f"/page/{page}" if page and page > 1 else ""
        return f"{self.base_url}/{clean}{page_seg}/key/{self.api_key}/"

    def get_json(self, resource_path: str, page: int | None = None) -> dict[str, Any]:
        url = self._build_url(resource_path, page=page)
        last_exc: Exception | None = None

        for attempt in range(1, self.max_retries + 1):
            try:
                resp = self.session.get(url, timeout=self.timeout)
            except requests.RequestException as exc:
                last_exc = exc
                if attempt == self.max_retries:
                    raise BpsApiError(
                        f"Koneksi gagal setelah {self.max_retries} percobaan: {self._redact(str(exc))}"
                    ) from None
                delay = (2 ** (attempt - 1)) + random.uniform(0.1, 0.5)
                time.sleep(delay)
                continue

            if resp.status_code == 200:
                try:
                    return resp.json()
                except ValueError as exc:
                    raise BpsApiError(
                        f"Respons bukan JSON valid pada {self._redact(resource_path)}: {exc}"
                    ) from None

            if resp.status_code in RETRYABLE_STATUS and attempt < self.max_retries:
                retry_after = resp.headers.get("Retry-After", "").strip()
                if retry_after.isdigit():
                    delay = float(retry_after)
                else:
                    delay = (2**attempt) + random.uniform(0.2, 0.8)
                time.sleep(delay)
                continue

            snippet = self._redact(resp.text[:300])
            raise BpsApiError(
                f"HTTP {resp.status_code} pada '{self._redact(resource_path)}' (page={page}): {snippet}"
            )

        raise BpsApiError(f"Gagal memanggil API: {self._redact(str(last_exc))}")

    def fetch_paginated(
        self,
        resource_path: str,
        max_pages: int | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        payload = self.get_json(resource_path, page=1)
        if payload.get("data-availability") != "available":
            return [], {
                "status": payload.get("status"),
                "data-availability": payload.get("data-availability"),
                "total": 0,
                "pages": 0,
            }

        data = payload.get("data")
        if not isinstance(data, list) or len(data) < 2 or not isinstance(data[1], list):
            return [], {
                "status": payload.get("status"),
                "data-availability": payload.get("data-availability"),
                "top_keys": list(payload.keys()),
                "total": 0,
                "pages": 0,
            }

        meta: dict[str, Any] = data[0] if isinstance(data[0], dict) else {}
        items: list[dict[str, Any]] = list(data[1])
        total_pages = int(meta.get("pages") or 1)
        limit_pages = min(total_pages, max_pages) if max_pages else total_pages

        for page in range(2, limit_pages + 1):
            time.sleep(self.base_sleep)
            page_payload = self.get_json(resource_path, page=page)
            page_data = page_payload.get("data")
            if isinstance(page_data, list) and len(page_data) >= 2 and isinstance(page_data[1], list):
                items.extend(page_data[1])

        return items, meta

    def fetch_var_data(
        self,
        var_id: int | str,
        th_param: str | None = None,
        domain: str = BPS_DOMAIN_NASIONAL,
        lang: str = "ind",
    ) -> dict[str, Any]:
        """Tarik payload data dinamis. th_param bisa berupa single th_id atau rentang kecil '123:125'."""
        path = f"list/model/data/lang/{lang}/domain/{domain}/var/{var_id}"
        if th_param:
            path += f"/th/{th_param}"
        return self.get_json(path)