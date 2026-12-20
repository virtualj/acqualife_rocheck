"""DataUpdateCoordinator for Acqualife RO-Check."""

from __future__ import annotations

from datetime import timedelta
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)
from homeassistant.util import dt as dt_util

from .api import AcqualifeConnectionError, AcqualifeRoCheckApiClient
from .const import (
    ALARMS_FALLBACK_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    LOGS_POLL_INTERVAL,
    SETTINGS_POLL_INTERVAL,
)
from .parser import (
    AcqualifeData,
    count_flood_alarms_in_history,
    evaluate_flood_alarm_active,
)

_LOGGER = logging.getLogger(__name__)
_ALARM_ACK_STORE_VERSION = 1


class AcqualifeRoCheckCoordinator(DataUpdateCoordinator[AcqualifeData]):
    """Single coordinator polling `/`, `/alarms`, `/logs`, and `/settings` sequentially."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        client: AcqualifeRoCheckApiClient,
    ) -> None:
        """Initialize the coordinator."""
        scan_interval = config_entry.options.get(
            CONF_SCAN_INTERVAL,
            config_entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN}_{config_entry.unique_id or client.host}",
            update_interval=timedelta(seconds=scan_interval),
        )
        self.client = client
        self._ack_store: Store[dict[str, Any]] = Store(
            hass,
            _ALARM_ACK_STORE_VERSION,
            f"{DOMAIN}.{config_entry.entry_id}.alarm_ack",
        )
        self._ack_loaded = False
        self.alarm_ack_at: str | None = None
        self.alarm_ack_flood_count: int | None = None
        self.alarm_ack_history_count: int | None = None

        # Tiered polling cache timestamps (monotonic seconds)
        self._last_alarms_fetch: float | None = None
        self._last_settings_fetch: float | None = None
        self._last_logs_fetch: float | None = None
        self._last_alarm_counters: tuple[int | None, ...] | None = None

    async def _async_load_alarm_ack(self) -> None:
        """Load persisted alarm acknowledge snapshot from HA storage."""
        if self._ack_loaded:
            return
        self._ack_loaded = True
        stored = await self._ack_store.async_load()
        if isinstance(stored, dict):
            self.alarm_ack_at = stored.get("acknowledged_at")
            self.alarm_ack_flood_count = stored.get("acknowledged_flood_count")
            self.alarm_ack_history_count = stored.get("acknowledged_history_count")

    @property
    def flood_alarm_active(self) -> bool | None:
        """Return True only if an unacknowledged or new flood alarm is present."""
        if self.data is None:
            return None
        return evaluate_flood_alarm_active(
            self.data,
            acknowledged_at=self.alarm_ack_at,
            acknowledged_flood_count=self.alarm_ack_flood_count,
            acknowledged_history_count=self.alarm_ack_history_count,
        )

    @property
    def flood_alarm_acknowledged(self) -> bool:
        """Return True when the current historical flood alarm has been acknowledged."""
        if self.data is None or self.alarm_ack_at is None:
            return False
        return (
            self.data.flood_alarm_active
            and not bool(self.flood_alarm_active)
        )

    async def async_acknowledge_alarm(self) -> None:
        """Acknowledge the current alarm history so it stops alerting until a new event."""
        await self._async_load_alarm_ack()
        data = self.data
        now_iso = dt_util.utcnow().isoformat()
        self.alarm_ack_at = now_iso
        self.alarm_ack_flood_count = data.home.flood_count if data else None
        self.alarm_ack_history_count = (
            count_flood_alarms_in_history(data.alarms) if data else 0
        )
        await self._ack_store.async_save(
            {
                "acknowledged_at": self.alarm_ack_at,
                "acknowledged_flood_count": self.alarm_ack_flood_count,
                "acknowledged_history_count": self.alarm_ack_history_count,
            }
        )
        self.async_update_listeners()

    async def _async_update_data(self) -> AcqualifeData:
        """Fetch latest data using fixed tiered polling intervals.

        - `/` (Home): every coordinator refresh (`scan_interval` or forced update)
        - `/alarms`: on first poll, when any alarm counter changes, or every 15 min
        - `/settings`: on first poll, after a setting write, or every 15 min
        - `/logs`: on first poll, or every 60 min
        """
        await self._async_load_alarm_ack()
        now = time.monotonic()
        prev = self.data

        try:
            home = await self.client.async_get_home()
            alarm_counters = (
                home.flood_count,
                home.quality_alarms_count,
                home.alarms_15m_count,
                home.inlet_pressure_alarms_count,
            )

            need_alarms = (
                prev is None
                or self._last_alarms_fetch is None
                or alarm_counters != self._last_alarm_counters
                or (now - self._last_alarms_fetch) >= ALARMS_FALLBACK_INTERVAL
            )
            if need_alarms:
                alarms = await self.client.async_get_alarms()
                self._last_alarms_fetch = now
            else:
                alarms = prev.alarms
            self._last_alarm_counters = alarm_counters

            need_settings = (
                prev is None
                or self._last_settings_fetch is None
                or (now - self._last_settings_fetch) >= SETTINGS_POLL_INTERVAL
            )
            if need_settings:
                settings_result = await self.client.async_get_settings()
                settings_unlocked = settings_result.unlocked
                settings = settings_result.settings
                self._last_settings_fetch = now
            else:
                settings_unlocked = prev.settings_unlocked
                settings = prev.settings

            need_logs = (
                prev is None
                or self._last_logs_fetch is None
                or (now - self._last_logs_fetch) >= LOGS_POLL_INTERVAL
            )
            if need_logs:
                logs = await self.client.async_get_logs()
                self._last_logs_fetch = now
            else:
                logs = prev.logs

            return AcqualifeData(
                home=home,
                alarms=alarms,
                logs=logs,
                settings_unlocked=settings_unlocked,
                settings=settings,
            )
        except AcqualifeConnectionError as err:
            raise UpdateFailed(str(err)) from err

    async def async_update_setting(self, field: str, value: Any) -> None:
        """Update a setting on `/settings` and refresh coordinator state."""
        await self.client.async_update_setting(field, value)
        self._last_settings_fetch = None
        await self.async_request_refresh()

    async def async_set_tds_calibration(self, value: int) -> None:
        """Update TDS calibration (`TARAQS`) and refresh coordinator state."""
        await self.client.async_set_tds_calibration(value)
        await self.async_request_refresh()

    async def async_sync(self) -> None:
        """Trigger device sync and refresh coordinator state."""
        await self.client.async_sync()
        await self.async_request_refresh()
