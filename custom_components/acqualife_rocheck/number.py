"""Number platform for Acqualife RO-Check."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import AcqualifeConfigEntry
from .const import TDS_UNIT_OPTIONS
from .coordinator import AcqualifeRoCheckCoordinator
from .entity import AcqualifeRoCheckEntity, AcqualifeRoCheckSettingsEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AcqualifeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Acqualife RO-Check number entities from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            AcqualifeTdsCalibrationNumber(coordinator),
            AcqualifeTdsBlockThresholdNumber(coordinator),
        ]
    )


class AcqualifeTdsCalibrationNumber(AcqualifeRoCheckEntity, NumberEntity):
    """TDS calibration offset (`TARAQS`) on `/`, always available."""

    _attr_translation_key = "tds_calibration"
    _attr_icon = "mdi:tune-variant"
    _attr_native_min_value = -20.0
    _attr_native_max_value = 20.0
    _attr_native_step = 1.0
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: AcqualifeRoCheckCoordinator) -> None:
        """Initialize the TDS calibration number entity."""
        super().__init__(coordinator, "tds_calibration")

    @property
    def native_value(self) -> float | None:
        """Return the current TARAQS calibration offset."""
        if self.coordinator.data is None:
            return None
        val = self.coordinator.data.home.tds_calibration
        return float(val) if val is not None else None

    async def async_set_native_value(self, value: float) -> None:
        """Set a new TARAQS calibration offset via `GET /?TARAQS=<val>`."""
        await self.coordinator.async_set_tds_calibration(int(round(value)))


class AcqualifeTdsBlockThresholdNumber(
    AcqualifeRoCheckSettingsEntity, NumberEntity
):
    """TDS quality block threshold (`TpermQ`) on `/settings`."""

    _attr_translation_key = "tds_block_threshold"
    _attr_icon = "mdi:water-alert-outline"
    _attr_native_min_value = 0.0
    _attr_native_max_value = 999.0
    _attr_native_step = 1.0
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: AcqualifeRoCheckCoordinator) -> None:
        """Initialize the TDS block threshold number entity."""
        super().__init__(coordinator, "tds_block_threshold")

    @property
    def native_value(self) -> float | None:
        """Return the current TpermQ threshold."""
        if not self.available or self.coordinator.data.settings is None:
            return None
        val = self.coordinator.data.settings.get("TpermQ")
        if val is None:
            return None
        try:
            return float(val)
        except (TypeError, ValueError):
            return None

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the active TDS unit (`ppm` or `uS/cm`)."""
        if self.coordinator.data is None:
            return None
        if self.coordinator.data.settings is not None:
            code = str(self.coordinator.data.settings.get("tds", "0"))
            return TDS_UNIT_OPTIONS.get(code, self.coordinator.data.home.water_quality_unit)
        return self.coordinator.data.home.water_quality_unit

    async def async_set_native_value(self, value: float) -> None:
        """Update `TpermQ` on `/settings`."""
        await self.coordinator.async_update_setting("TpermQ", int(round(value)))
