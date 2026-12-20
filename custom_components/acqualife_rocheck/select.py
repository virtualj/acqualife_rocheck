"""Select platform for Acqualife RO-Check (`/settings` configuration)."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import AcqualifeConfigEntry
from .const import (
    FCAP_DISPLAY_ORDER,
    FCAP_OPTIONS,
    FCAP_VALUES,
    FDAYS_DISPLAY_ORDER,
    FDAYS_OPTIONS,
    FDAYS_VALUES,
    TDS_UNIT_OPTIONS,
    TDS_UNIT_VALUES,
)
from .coordinator import AcqualifeRoCheckCoordinator
from .entity import AcqualifeRoCheckSettingsEntity


@dataclass(frozen=True, kw_only=True)
class AcqualifeSelectEntityDescription(SelectEntityDescription):
    """Describes an Acqualife RO-Check settings select."""

    field_name: str
    code_to_label: dict[str, str]
    label_to_code: dict[str, str]


SELECT_DESCRIPTIONS: tuple[AcqualifeSelectEntityDescription, ...] = (
    AcqualifeSelectEntityDescription(
        key="quality_unit",
        translation_key="quality_unit",
        field_name="tds",
        icon="mdi:ruler",
        options=["ppm", "uS/cm"],
        code_to_label=TDS_UNIT_OPTIONS,
        label_to_code=TDS_UNIT_VALUES,
    ),
    AcqualifeSelectEntityDescription(
        key="filter_capacity_setting",
        translation_key="filter_capacity_setting",
        field_name="Fcap",
        icon="mdi:filter-settings-outline",
        options=FCAP_DISPLAY_ORDER,
        code_to_label=FCAP_OPTIONS,
        label_to_code=FCAP_VALUES,
    ),
    AcqualifeSelectEntityDescription(
        key="filter_days_setting",
        translation_key="filter_days_setting",
        field_name="Fdays",
        icon="mdi:calendar-range",
        options=FDAYS_DISPLAY_ORDER,
        code_to_label=FDAYS_OPTIONS,
        label_to_code=FDAYS_VALUES,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AcqualifeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Acqualife RO-Check select entities from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        AcqualifeRoCheckSelect(coordinator, description)
        for description in SELECT_DESCRIPTIONS
    )


class AcqualifeRoCheckSelect(AcqualifeRoCheckSettingsEntity, SelectEntity):
    """Representation of an Acqualife RO-Check `/settings` dropdown."""

    entity_description: AcqualifeSelectEntityDescription

    def __init__(
        self,
        coordinator: AcqualifeRoCheckCoordinator,
        description: AcqualifeSelectEntityDescription,
    ) -> None:
        """Initialize the select entity."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def current_option(self) -> str | None:
        """Return the currently active option label."""
        if not self.available or self.coordinator.data.settings is None:
            return None
        code = self.coordinator.data.settings.get(
            self.entity_description.field_name
        )
        if code is None:
            return None
        return self.entity_description.code_to_label.get(str(code))

    async def async_select_option(self, option: str) -> None:
        """Update the selected option on `/settings`."""
        code = self.entity_description.label_to_code.get(option)
        if code is None:
            raise ValueError(f"Invalid option '{option}' for {self.entity_id}")
        await self.coordinator.async_update_setting(
            self.entity_description.field_name, code
        )
