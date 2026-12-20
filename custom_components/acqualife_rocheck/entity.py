"""Base entity classes for Acqualife RO-Check."""

from __future__ import annotations

from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DEFAULT_NAME, DOMAIN, MANUFACTURER
from .coordinator import AcqualifeRoCheckCoordinator


class AcqualifeRoCheckEntity(CoordinatorEntity[AcqualifeRoCheckCoordinator]):
    """Base entity for all Acqualife RO-Check entities."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: AcqualifeRoCheckCoordinator,
        key: str,
    ) -> None:
        """Initialize the base entity."""
        super().__init__(coordinator)
        serial = self._device_serial
        self._attr_unique_id = f"{serial}_{key}"

    @property
    def _device_serial(self) -> str:
        """Return the device serial number or fallback entry identifier."""
        if self.coordinator.data and self.coordinator.data.home.serial:
            return self.coordinator.data.home.serial
        return (
            self.coordinator.config_entry.unique_id
            or self.coordinator.config_entry.entry_id
        )

    @property
    def device_info(self) -> DeviceInfo:
        """Return dynamically populated DeviceInfo from `/`."""
        home = self.coordinator.data.home if self.coordinator.data else None
        serial = self._device_serial
        return DeviceInfo(
            identifiers={(DOMAIN, serial)},
            name=DEFAULT_NAME,
            manufacturer=MANUFACTURER,
            model=home.model if home and home.model else "RO-Check",
            serial_number=serial,
            sw_version=home.sw_version if home else None,
            configuration_url=self.coordinator.client.base_url,
        )


class AcqualifeRoCheckSettingsEntity(AcqualifeRoCheckEntity):
    """Base entity for controls backed by `/settings`.

    Automatically becomes unavailable whenever `/settings` is locked.
    """

    _attr_entity_category = EntityCategory.CONFIG

    @property
    def available(self) -> bool:
        """Return True only if coordinator is available and `/settings` is unlocked."""
        return (
            super().available
            and self.coordinator.data is not None
            and self.coordinator.data.settings_unlocked
            and self.coordinator.data.settings is not None
        )
