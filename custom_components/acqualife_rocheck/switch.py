"""Switch platform for Acqualife RO-Check (`/settings` configuration)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import AcqualifeConfigEntry
from .coordinator import AcqualifeRoCheckCoordinator
from .entity import AcqualifeRoCheckSettingsEntity


@dataclass(frozen=True, kw_only=True)
class AcqualifeSwitchEntityDescription(SwitchEntityDescription):
    """Describes an Acqualife RO-Check settings switch."""

    field_name: str


SWITCH_DESCRIPTIONS: tuple[AcqualifeSwitchEntityDescription, ...] = (
    AcqualifeSwitchEntityDescription(
        key="show_quality",
        translation_key="show_quality",
        field_name="VpermQ",
        icon="mdi:eye-outline",
    ),
    AcqualifeSwitchEntityDescription(
        key="block_quality",
        translation_key="block_quality",
        field_name="BpermQ",
        icon="mdi:water-off-outline",
    ),
    AcqualifeSwitchEntityDescription(
        key="show_filter_capacity",
        translation_key="show_filter_capacity",
        field_name="Vfcap",
        icon="mdi:water-percent",
    ),
    AcqualifeSwitchEntityDescription(
        key="block_filter",
        translation_key="block_filter",
        field_name="Bf",
        icon="mdi:filter-off-outline",
    ),
    AcqualifeSwitchEntityDescription(
        key="show_filter_days",
        translation_key="show_filter_days",
        field_name="Vfdays",
        icon="mdi:calendar-clock",
    ),
    AcqualifeSwitchEntityDescription(
        key="block_15min",
        translation_key="block_15min",
        field_name="B15",
        icon="mdi:timer-lock-outline",
    ),
    AcqualifeSwitchEntityDescription(
        key="enable_logo",
        translation_key="enable_logo",
        field_name="Ulogo",
        icon="mdi:image-outline",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AcqualifeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Acqualife RO-Check switches from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        AcqualifeRoCheckSwitch(coordinator, description)
        for description in SWITCH_DESCRIPTIONS
    )


class AcqualifeRoCheckSwitch(AcqualifeRoCheckSettingsEntity, SwitchEntity):
    """Representation of an Acqualife RO-Check `/settings` checkbox switch."""

    entity_description: AcqualifeSwitchEntityDescription

    def __init__(
        self,
        coordinator: AcqualifeRoCheckCoordinator,
        description: AcqualifeSwitchEntityDescription,
    ) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        """Return True if the corresponding checkbox is checked."""
        if not self.available or self.coordinator.data.settings is None:
            return None
        return bool(
            self.coordinator.data.settings.get(
                self.entity_description.field_name, False
            )
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable the setting on `/settings`."""
        await self.coordinator.async_update_setting(
            self.entity_description.field_name, True
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable the setting on `/settings`."""
        await self.coordinator.async_update_setting(
            self.entity_description.field_name, False
        )
