"""Button platform for Acqualife RO-Check."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import AcqualifeConfigEntry
from .coordinator import AcqualifeRoCheckCoordinator
from .entity import AcqualifeRoCheckEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AcqualifeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Acqualife RO-Check button entities from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            AcqualifeSyncButton(coordinator),
            AcqualifeAcknowledgeAlarmButton(coordinator),
        ]
    )


class AcqualifeSyncButton(AcqualifeRoCheckEntity, ButtonEntity):
    """Button triggering device sync (`GET /sync?SYNC=1`)."""

    _attr_translation_key = "sync"
    _attr_icon = "mdi:sync"

    def __init__(self, coordinator: AcqualifeRoCheckCoordinator) -> None:
        """Initialize the sync button."""
        super().__init__(coordinator, "sync")

    async def async_press(self) -> None:
        """Handle button press."""
        await self.coordinator.async_sync()


class AcqualifeAcknowledgeAlarmButton(AcqualifeRoCheckEntity, ButtonEntity):
    """Button acknowledging current historical alarms until a new event arrives."""

    _attr_translation_key = "acknowledge_alarm"
    _attr_icon = "mdi:check-decagram"

    def __init__(self, coordinator: AcqualifeRoCheckCoordinator) -> None:
        """Initialize the acknowledge alarm button."""
        super().__init__(coordinator, "acknowledge_alarm")

    async def async_press(self) -> None:
        """Acknowledge current alarms and persist snapshot."""
        await self.coordinator.async_acknowledge_alarm()
