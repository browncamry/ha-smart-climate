"""Sensor entities for Smart Climate Optimizer."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME, VERSION
from .coordinator import SmartClimateCoordinator
from .models import ClimateDecision


@dataclass(frozen=True, kw_only=True)
class SmartClimateSensorDescription(SensorEntityDescription):
    """Describe a Smart Climate sensor."""

    value_fn: Callable[[ClimateDecision], Any]
    attrs_fn: Callable[[SmartClimateCoordinator, ClimateDecision], dict[str, Any]] | None = None
    enabled_fn: Callable[[SmartClimateCoordinator], bool] = lambda _c: True


def _strategy_attrs(
    coordinator: SmartClimateCoordinator, decision: ClimateDecision
) -> dict[str, Any]:
    return {
        "dry_run": coordinator.dry_run,
        "automation_enabled": coordinator.automation_enabled,
        "reason": decision.reason,
        "cycle_guard_held": decision.cycle_guard_held,
        "damper_max_pct": decision.damper_max_pct,
        "damper_min_pct": decision.damper_min_pct,
        "zone_commands": [
            {
                "entity_id": z.entity_id,
                "hvac_mode": z.hvac_mode,
                "target_temp_c": z.target_temp_c,
            }
            for z in decision.zone_commands
        ],
        "last_actions": coordinator.last_actions,
        **decision.diagnostics,
    }


SENSORS: tuple[SmartClimateSensorDescription, ...] = (
    SmartClimateSensorDescription(
        key="active_strategy",
        name="Active Strategy",
        icon="mdi:brain",
        value_fn=lambda d: d.strategy.value,
        attrs_fn=_strategy_attrs,
    ),
    SmartClimateSensorDescription(
        key="energy_tier",
        name="Energy Tier",
        icon="mdi:solar-power",
        value_fn=lambda d: d.energy_tier.value,
    ),
    SmartClimateSensorDescription(
        key="ideal_temperature",
        name="Ideal Temperature",
        icon="mdi:thermometer-auto",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.ideal_temp_c,
    ),
    SmartClimateSensorDescription(
        key="effective_target_temperature",
        name="Effective Target Temperature",
        icon="mdi:thermometer-check",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.effective_target_temp_c,
    ),
    SmartClimateSensorDescription(
        key="recommended_hvac_mode",
        name="Recommended HVAC Mode",
        icon="mdi:hvac",
        value_fn=lambda d: d.recommended_hvac_mode,
    ),
    SmartClimateSensorDescription(
        key="recommended_fan_mode",
        name="Recommended Fan Mode",
        icon="mdi:fan",
        value_fn=lambda d: d.recommended_fan_mode or "off",
    ),
    SmartClimateSensorDescription(
        key="decision_reason",
        name="Decision Reason",
        icon="mdi:text-box-outline",
        value_fn=lambda d: d.reason[:255],
        attrs_fn=lambda _c, d: {"full_reason": d.reason},
    ),
    SmartClimateSensorDescription(
        key="usable_battery_energy",
        name="Usable Battery Energy",
        icon="mdi:battery-charging-80",
        device_class=SensorDeviceClass.ENERGY_STORAGE,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.usable_battery_kwh,
        enabled_fn=lambda c: c.has_battery_capacity,
    ),
    SmartClimateSensorDescription(
        key="projected_end_of_peak_soc",
        name="Projected End-of-Peak SOC",
        icon="mdi:battery-clock",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.projected_end_of_peak_soc_pct,
        enabled_fn=lambda c: c.has_battery_capacity,
    ),
    SmartClimateSensorDescription(
        key="estimated_battery_hvac_runtime",
        name="Estimated Battery HVAC Runtime",
        icon="mdi:timer-outline",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.estimated_battery_hvac_runtime_h,
        enabled_fn=lambda c: c.has_battery_capacity,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Smart Climate sensors relevant to configured hardware."""
    coordinator: SmartClimateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        SmartClimateSensor(coordinator, entry, description)
        for description in SENSORS
        if description.enabled_fn(coordinator)
    )


class SmartClimateSensor(CoordinatorEntity[SmartClimateCoordinator], SensorEntity):
    """Representation of a Smart Climate diagnostic/intelligence sensor."""

    entity_description: SmartClimateSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SmartClimateCoordinator,
        entry: ConfigEntry,
        description: SmartClimateSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=NAME,
            manufacturer="Smart Climate",
            model="Energy-Aware HVAC Optimizer",
            sw_version=VERSION,
        )

    @property
    def native_value(self) -> Any:
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.coordinator.data is None or self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator, self.coordinator.data)
