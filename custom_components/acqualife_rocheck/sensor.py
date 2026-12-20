"""Sensor platform for Acqualife RO-Check."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    PERCENTAGE,
    UnitOfTime,
    UnitOfVolume,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import AcqualifeConfigEntry
from .const import DEFAULT_FLOW_RATE_LPH
from .coordinator import AcqualifeRoCheckCoordinator
from .entity import AcqualifeRoCheckEntity
from .parser import (
    AcqualifeData,
    calculate_dispensed_liters,
    is_machine_active,
    resolve_flow_rate_lph,
)


@dataclass(frozen=True, kw_only=True)
class AcqualifeSensorEntityDescription(SensorEntityDescription):
    """Describes an Acqualife RO-Check sensor entity."""

    value_fn: Callable[[AcqualifeData], Any]
    attrs_fn: Callable[[AcqualifeData], dict[str, Any]] | None = None
    unit_fn: Callable[[AcqualifeData], str | None] | None = None


def _truncate_state(value: str | None) -> str | None:
    """Truncate string state to Home Assistant's 255-character limit."""
    if value is None:
        return None
    return value[:255]


SENSOR_DESCRIPTIONS: tuple[AcqualifeSensorEntityDescription, ...] = (
    AcqualifeSensorEntityDescription(
        key="machine_state",
        translation_key="machine_state",
        icon="mdi:water-boiler",
        value_fn=lambda d: d.home.machine_state,
    ),
    AcqualifeSensorEntityDescription(
        key="water_quality",
        translation_key="water_quality",
        icon="mdi:water-check",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.home.water_quality,
        unit_fn=lambda d: d.home.water_quality_unit,
    ),
    AcqualifeSensorEntityDescription(
        key="filter_capacity",
        translation_key="filter_capacity",
        icon="mdi:water-percent",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.home.filter_capacity_pct,
        attrs_fn=lambda d: {
            "raw_value": d.home.filter_capacity,
            "max_value": d.home.filter_capacity_max,
        },
    ),
    AcqualifeSensorEntityDescription(
        key="filter_days",
        translation_key="filter_days",
        icon="mdi:calendar-clock",
        native_unit_of_measurement=UnitOfTime.DAYS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.home.filter_days,
        attrs_fn=lambda d: {"max_days": d.home.filter_days_max},
    ),
    AcqualifeSensorEntityDescription(
        key="cpu_time",
        translation_key="cpu_time",
        icon="mdi:cpu-32-bit",
        value_fn=lambda d: d.home.cpu_time_raw,
        attrs_fn=lambda d: {
            "total_hours": d.home.cpu_total_hours,
            "years": d.home.cpu_years,
            "months": d.home.cpu_months,
            "days": d.home.cpu_days,
            "hours": d.home.cpu_hours,
        },
    ),
    AcqualifeSensorEntityDescription(
        key="motor_time",
        translation_key="motor_time",
        icon="mdi:engine",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: d.home.motor_hours,
    ),
    AcqualifeSensorEntityDescription(
        key="motor_starts_over_2s",
        translation_key="motor_starts_over_2s",
        icon="mdi:counter",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: d.home.motor_starts_over_2s,
    ),
    AcqualifeSensorEntityDescription(
        key="motor_starts_under_2s",
        translation_key="motor_starts_under_2s",
        icon="mdi:counter",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: d.home.motor_starts_under_2s,
    ),
    AcqualifeSensorEntityDescription(
        key="flood_count",
        translation_key="flood_count",
        icon="mdi:water-alert",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: d.home.flood_count,
    ),
    AcqualifeSensorEntityDescription(
        key="quality_alarms_count",
        translation_key="quality_alarms_count",
        icon="mdi:alert-circle-outline",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: d.home.quality_alarms_count,
    ),
    AcqualifeSensorEntityDescription(
        key="alarms_15m_count",
        translation_key="alarms_15m_count",
        icon="mdi:timer-alert-outline",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: d.home.alarms_15m_count,
    ),
    AcqualifeSensorEntityDescription(
        key="inlet_pressure_alarms_count",
        translation_key="inlet_pressure_alarms_count",
        icon="mdi:gauge-low",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: d.home.inlet_pressure_alarms_count,
    ),
    AcqualifeSensorEntityDescription(
        key="filter_resets_count",
        translation_key="filter_resets_count",
        icon="mdi:restart",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: d.home.filter_resets_count,
    ),
    AcqualifeSensorEntityDescription(
        key="reboots_count",
        translation_key="reboots_count",
        icon="mdi:power-cycle",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: d.home.reboots_count,
    ),
    AcqualifeSensorEntityDescription(
        key="wifi_signal_quality",
        translation_key="wifi_signal_quality",
        icon="mdi:wifi",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.home.wifi_quality,
        attrs_fn=lambda d: {"ssid": d.home.wifi_ssid},
    ),
    AcqualifeSensorEntityDescription(
        key="network_status",
        translation_key="network_status",
        icon="mdi:web-check",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.home.network_status,
    ),
    AcqualifeSensorEntityDescription(
        key="last_alarm",
        translation_key="last_alarm",
        icon="mdi:bell-alert-outline",
        value_fn=lambda d: _truncate_state(d.alarms[0]) if d.alarms else None,
        attrs_fn=lambda d: {
            "alarms": d.alarms,
            "count": len(d.alarms),
        },
    ),
    AcqualifeSensorEntityDescription(
        key="last_log",
        translation_key="last_log",
        icon="mdi:text-box-outline",
        value_fn=lambda d: _truncate_state(d.logs[0]) if d.logs else None,
        attrs_fn=lambda d: {
            "logs": d.logs,
            "count": len(d.logs),
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AcqualifeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Acqualife RO-Check sensors from a config entry."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [
        AcqualifeRoCheckSensor(coordinator, description)
        for description in SENSOR_DESCRIPTIONS
    ]
    entities.append(AcqualifeTotalLitersSensor(coordinator))
    async_add_entities(entities)


class AcqualifeRoCheckSensor(AcqualifeRoCheckEntity, SensorEntity):
    """Representation of an Acqualife RO-Check sensor."""

    entity_description: AcqualifeSensorEntityDescription

    def __init__(
        self,
        coordinator: AcqualifeRoCheckCoordinator,
        description: AcqualifeSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Return the sensor value."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the dynamic or static unit of measurement."""
        if (
            self.entity_description.unit_fn is not None
            and self.coordinator.data is not None
        ):
            return self.entity_description.unit_fn(self.coordinator.data)
        return super().native_unit_of_measurement

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return additional state attributes."""
        if (
            self.entity_description.attrs_fn is None
            or self.coordinator.data is None
        ):
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)


class AcqualifeTotalLitersSensor(AcqualifeRoCheckEntity, RestoreSensor):
    """Cumulative estimated liters dispensed based on time spent in 'ATTIVO' state."""

    _attr_translation_key = "total_liters_dispensed"
    _attr_icon = "mdi:water-plus"
    _attr_device_class = SensorDeviceClass.VOLUME
    _attr_native_unit_of_measurement = UnitOfVolume.LITERS
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator: AcqualifeRoCheckCoordinator) -> None:
        """Initialize the cumulative liters sensor."""
        super().__init__(coordinator, "total_liters_dispensed")
        self._total_liters: float = 0.0
        self._was_active: bool = False
        self._last_update_ts: datetime | None = None
        self._active_since: datetime | None = None
        self._flow_rate_lph: float = DEFAULT_FLOW_RATE_LPH

    async def async_added_to_hass(self) -> None:
        """Restore previous cumulative liters total after HA restart."""
        await super().async_added_to_hass()
        last_data = await self.async_get_last_sensor_data()
        if last_data is not None and last_data.native_value is not None:
            try:
                self._total_liters = float(last_data.native_value)
            except (TypeError, ValueError):
                self._total_liters = 0.0

        # Initialize observation baseline without counting downtime
        now = dt_util.utcnow()
        if self.coordinator.data is not None:
            self._flow_rate_lph = resolve_flow_rate_lph(self.coordinator.data)
            is_active = is_machine_active(self.coordinator.data.home.machine_state)
            self._was_active = is_active
            self._active_since = now if is_active else None
        self._last_update_ts = now

    @callback
    def _handle_coordinator_update(self) -> None:
        """Accumulate liters whenever the device was in 'ATTIVO' since last update."""
        now = dt_util.utcnow()
        data = self.coordinator.data

        if data is not None and self.coordinator.last_update_success:
            flow_rate = resolve_flow_rate_lph(data)
            is_active = is_machine_active(data.home.machine_state)

            if self._was_active and self._last_update_ts is not None:
                elapsed = (now - self._last_update_ts).total_seconds()
                self._total_liters += calculate_dispensed_liters(
                    elapsed, self._flow_rate_lph
                )

            if is_active and not self._was_active:
                self._active_since = now
            elif not is_active:
                self._active_since = None

            self._was_active = is_active
            self._flow_rate_lph = flow_rate
            self._last_update_ts = now
        else:
            # Pause accumulation if polling failed so we don't invent flow during outages
            self._last_update_ts = now

        super()._handle_coordinator_update()

    @property
    def native_value(self) -> float:
        """Return total estimated liters dispensed."""
        return round(self._total_liters, 2)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose calculation diagnostics."""
        return {
            "flow_rate_lph": self._flow_rate_lph,
            "is_dispensing": self._was_active,
            "active_since": (
                self._active_since.isoformat() if self._active_since else None
            ),
        }
