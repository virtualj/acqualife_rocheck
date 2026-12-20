"""Binary sensor platform for Acqualife RO-Check."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import AcqualifeConfigEntry
from .const import ENDPOINT_SETTINGS
from .coordinator import AcqualifeRoCheckCoordinator
from .entity import AcqualifeRoCheckEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AcqualifeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Acqualife RO-Check binary sensors from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            AcqualifeFloodAlarmBinarySensor(coordinator),
            AcqualifeSettingsUnlockedBinarySensor(coordinator),
        ]
    )


class AcqualifeFloodAlarmBinarySensor(
    AcqualifeRoCheckEntity, BinarySensorEntity
):
    """Binary sensor indicating an active flood alarm in `/alarms`."""

    _attr_translation_key = "flood_alarm"
    _attr_device_class = BinarySensorDeviceClass.MOISTURE

    def __init__(self, coordinator: AcqualifeRoCheckCoordinator) -> None:
        """Initialize the flood alarm binary sensor."""
        super().__init__(coordinator, "flood_alarm")

    @property
    def is_on(self) -> bool | None:
        """Return True if an unacknowledged or new flood alarm is active."""
        return self.coordinator.flood_alarm_active

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose historical vs acknowledged alarm details."""
        data = self.coordinator.data
        return {
            "raw_alarm_in_history": data.flood_alarm_active if data else False,
            "acknowledged": self.coordinator.flood_alarm_acknowledged,
            "acknowledged_at": self.coordinator.alarm_ack_at,
            "acknowledged_flood_count": self.coordinator.alarm_ack_flood_count,
            "current_flood_count": data.home.flood_count if data else None,
            "history_alarms": data.alarms if data else [],
        }


class AcqualifeSettingsUnlockedBinarySensor(
    AcqualifeRoCheckEntity, BinarySensorEntity
):
    """Diagnostic binary sensor indicating whether `/settings` is unlocked."""

    _attr_translation_key = "settings_unlocked"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: AcqualifeRoCheckCoordinator) -> None:
        """Initialize the settings unlocked binary sensor."""
        super().__init__(coordinator, "settings_unlocked")

    @property
    def is_on(self) -> bool | None:
        """Return True if `/settings` is currently unlocked."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.settings_unlocked

    @property
    def icon(self) -> str:
        """Return lock/unlock icon reflecting current state."""
        return "mdi:lock-open-variant" if self.is_on else "mdi:lock"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose direct URL to unlock settings in the device web panel."""
        return {
            "settings_url": f"{self.coordinator.client.base_url}{ENDPOINT_SETTINGS}",
        }
