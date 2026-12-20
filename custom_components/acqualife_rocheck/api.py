"""Async HTTP client for the Acqualife RO-Check local ESP webserver."""

from __future__ import annotations

import asyncio
import logging
from typing import Any
from urllib.parse import urlencode

import aiohttp
from homeassistant.exceptions import HomeAssistantError

from .const import (
    ENDPOINT_ALARMS,
    ENDPOINT_HOME,
    ENDPOINT_LOGS,
    ENDPOINT_SETTINGS,
    ENDPOINT_SYNC,
    REQUEST_TIMEOUT,
    SETTINGS_LOCKED_ERROR_MESSAGE,
)
from .parser import (
    AcqualifeData,
    HomeData,
    SettingsResult,
    build_settings_query_params,
    parse_alarms,
    parse_home,
    parse_logs,
    parse_settings,
)

_LOGGER = logging.getLogger(__name__)


class AcqualifeApiError(Exception):
    """Base exception for Acqualife RO-Check API errors."""


class AcqualifeConnectionError(AcqualifeApiError):
    """Raised when communication with the ESP device fails."""


class AcqualifeSettingsLockedError(HomeAssistantError):
    """Raised when attempting to write settings while /settings is locked."""


def normalize_host(host: str) -> str:
    """Normalize a user-provided host or URL into a clean host[:port]."""
    cleaned = host.strip()
    for prefix in ("http://", "https://"):
        if cleaned.lower().startswith(prefix):
            cleaned = cleaned[len(prefix) :]
            break
    return cleaned.rstrip("/")


class AcqualifeRoCheckApiClient:
    """Sequential HTTP client for the Acqualife RO-Check ESP webserver."""

    def __init__(
        self,
        host: str,
        session: aiohttp.ClientSession,
        timeout: int = REQUEST_TIMEOUT,
    ) -> None:
        """Initialize the API client."""
        self.host = normalize_host(host)
        self._base_url = f"http://{self.host}"
        self._session = session
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        self._lock = asyncio.Lock()

    @property
    def base_url(self) -> str:
        """Return the base HTTP URL for the device."""
        return self._base_url

    async def _async_get(
        self,
        endpoint: str,
        params: dict[str, str] | None = None,
    ) -> str:
        """Perform an HTTP GET request to the ESP device."""
        url = f"{self._base_url}{endpoint}"
        try:
            async with self._session.get(
                url,
                params=params,
                timeout=self._timeout,
            ) as response:
                response.raise_for_status()
                raw = await response.read()
                return raw.decode("utf-8", errors="replace")
        except (aiohttp.ClientError, TimeoutError) as err:
            raise AcqualifeConnectionError(
                f"Error communicating with Acqualife RO-Check at {url}: {err}"
            ) from err

    async def async_get_home(self) -> HomeData:
        """Fetch and parse `/`."""
        async with self._lock:
            html = await self._async_get(ENDPOINT_HOME)
        return parse_home(html)

    async def async_get_alarms(self) -> list[str]:
        """Fetch and parse `/alarms`."""
        async with self._lock:
            html = await self._async_get(ENDPOINT_ALARMS)
        return parse_alarms(html)

    async def async_get_logs(self) -> list[str]:
        """Fetch and parse `/logs`."""
        async with self._lock:
            html = await self._async_get(ENDPOINT_LOGS)
        return parse_logs(html)

    async def async_get_settings(self) -> SettingsResult:
        """Fetch and passively parse `/settings` without sending credentials."""
        async with self._lock:
            html = await self._async_get(ENDPOINT_SETTINGS)
        return parse_settings(html)

    async def async_get_all_data(self) -> AcqualifeData:
        """Fetch `/`, `/alarms`, `/logs`, and `/settings` strictly sequentially."""
        async with self._lock:
            home_html = await self._async_get(ENDPOINT_HOME)
            alarms_html = await self._async_get(ENDPOINT_ALARMS)
            logs_html = await self._async_get(ENDPOINT_LOGS)
            settings_html = await self._async_get(ENDPOINT_SETTINGS)

        home = parse_home(home_html)
        alarms = parse_alarms(alarms_html)
        logs = parse_logs(logs_html)
        settings_result = parse_settings(settings_html)

        return AcqualifeData(
            home=home,
            alarms=alarms,
            logs=logs,
            settings_unlocked=settings_result.unlocked,
            settings=settings_result.settings,
        )

    async def async_set_tds_calibration(self, value: int) -> None:
        """Update TDS calibration (`TARAQS`) via `GET /?TARAQS=<val>`."""
        clamped = max(-20, min(20, int(value)))
        async with self._lock:
            await self._async_get(ENDPOINT_HOME, params={"TARAQS": str(clamped)})

    async def async_sync(self) -> None:
        """Trigger device sync via `GET /sync?SYNC=1`."""
        async with self._lock:
            await self._async_get(ENDPOINT_SYNC, params={"SYNC": "1"})

    async def async_update_setting(
        self,
        field: str,
        value: Any,
    ) -> dict[str, str]:
        """Safely update a single setting on `/settings`.

        1. Performs `GET /settings` first.
        2. If locked, raises HomeAssistantError without sending any update.
        3. Preserves all other fields from the current page, updates `field`,
           omits unchecked checkboxes, sets checked checkboxes to `1`, adds
           `salva=salva`, and submits `GET /settings?...`.
        """
        async with self._lock:
            current_html = await self._async_get(ENDPOINT_SETTINGS)
            settings_result = parse_settings(current_html)

            if not settings_result.unlocked or settings_result.settings is None:
                raise AcqualifeSettingsLockedError(SETTINGS_LOCKED_ERROR_MESSAGE)

            params = build_settings_query_params(
                settings_result.settings,
                field,
                value,
            )
            _LOGGER.debug(
                "Updating Acqualife setting %s=%s (query: %s)",
                field,
                value,
                urlencode(params),
            )
            await self._async_get(ENDPOINT_SETTINGS, params=params)
            return params
