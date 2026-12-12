"""Conditional live-tunable number entities for Smart Climate Optimizer."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONCENTRATION_PARTS_PER_MILLION,
    PERCENTAGE,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    CONF_BASE_IDEAL_TEMP,
    CONF_FREE_COOL_TARGET,
    CONF_FREE_HEAT_TARGET,
    CONF_PEAK_SOC_MIN,
    CONF_PROJECTED_SOC_MIN,
    CONF_PV_SURPLUS_KW,
    CONF_TARGET_CO2_PPM,
    DEFAULT_BASE_IDEAL_TEMP,
    DEFAULT_FREE_COOL_TARGET,
    DEFAULT_FREE_HEAT_TARGET,
    DEFAULT_PEAK_SOC_MIN,
    DEFAULT_PROJECTED_SOC_MIN,
    DEFAULT_PV_SURPLUS_KW,
    DEFAULT_TARGET_CO2_PPM,
    DOMAIN,
    NAME,
    VERSION,
)
from .coordinator import SmartClimateCoordinator


@dataclass(frozen=True, kw_only=True)
class SmartClimateNumberDescription(NumberEntityDescription):
    """Describe a live-tunable parameter conditionally exposed based on user hardware."""

    config_key: str
    default_value: float
    enabled_fn: Callable[[SmartClimateCoordinator], bool] = lambda _c: True


NUMBERS: tuple[SmartClimateNumberDescription, ...] = (
    SmartClimateNumberDescription(
        key="base_ideal_temp",
        name="Base Ideal Temperature",
        icon="mdi:thermometer",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=18.0,
        native_max_value=28.0,
        native_step=0.5,
        mode=NumberMode.BOX,
        config_key=CONF_BASE_IDEAL_TEMP,
        default_value=DEFAULT_BASE_IDEAL_TEMP,
    ),
    SmartClimateNumberDescription(
        key="peak_soc_min",
        name="Peak Battery SOC Reserve",
        icon="mdi:battery-charging-medium",
        native_unit_of_measurement=PERCENTAGE,
        native_min_value=10.0,
        native_max_value=95.0,
        native_step=1.0,
        mode=NumberMode.SLIDER,
        config_key=CONF_PEAK_SOC_MIN,
        default_value=DEFAULT_PEAK_SOC_MIN,
        enabled_fn=lambda c: c.has_battery and not c.has_battery_capacity,
    ),
    SmartClimateNumberDescription(
        key="projected_soc_min",
        name="Projected End-of-Peak SOC Floor",
        icon="mdi:battery-clock",
        native_unit_of_measurement=PERCENTAGE,
        native_min_value=10.0,
        native_max_value=80.0,
        native_step=1.0,
        mode=NumberMode.SLIDER,
        config_key=CONF_PROJECTED_SOC_MIN,
        default_value=DEFAULT_PROJECTED_SOC_MIN,
        enabled_fn=lambda c: c.has_battery_capacity,
    ),
    SmartClimateNumberDescription(
        key="pv_surplus_kw",
        name="Solar Surplus Threshold",
        icon="mdi:solar-power-variant",
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        native_min_value=0.5,
        native_max_value=20.0,
        native_step=0.5,
        mode=NumberMode.BOX,
        config_key=CONF_PV_SURPLUS_KW,
        default_value=DEFAULT_PV_SURPLUS_KW,
        enabled_fn=lambda c: c.has_solar,
    ),
    SmartClimateNumberDescription(
        key="free_cool_target",
        name="Free-Period Pre-Cool Target",
        icon="mdi:snowflake-thermometer",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=16.0,
        native_max_value=25.0,
        native_step=0.5,
        mode=NumberMode.BOX,
        config_key=CONF_FREE_COOL_TARGET,
        default_value=DEFAULT_FREE_COOL_TARGET,
        enabled_fn=lambda c: c.enable_free_period or c.enable_solar_banking,
    ),
    SmartClimateNumberDescription(
        key="free_heat_target",
        name="Free-Period Pre-Heat Target",
        icon="mdi:fire",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=18.0,
        native_max_value=26.0,
        native_step=0.5,
        mode=NumberMode.BOX,
        config_key=CONF_FREE_HEAT_TARGET,
        default_value=DEFAULT_FREE_HEAT_TARGET,
        enabled_fn=lambda c: c.enable_free_period or c.enable_solar_banking,
    ),
    SmartClimateNumberDescription(
        key="target_co2_ppm",
        name="Target CO2 Threshold",
        icon="mdi:molecule-co2",
        native_unit_of_measurement=CONCENTRATION_PARTS_PER_MILLION,
        native_min_value=450.0,
        native_max_value=1500.0,
        native_step=25.0,
        mode=NumberMode.BOX,
        config_key=CONF_TARGET_CO2_PPM,
        default_value=DEFAULT_TARGET_CO2_PPM,
        enabled_fn=lambda c: c.has_co2,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up only the Smart Climate number controls relevant to configured sensors."""
    coordinator: SmartClimateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        SmartClimateNumber(coordinator, entry, description)
        for description in NUMBERS
        if description.enabled_fn(coordinator)
    )


class SmartClimateNumber(CoordinatorEntity[SmartClimateCoordinator], NumberEntity):
    """Live-tunable numeric parameter for Smart Climate Optimizer."""

    entity_description: SmartClimateNumberDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SmartClimateCoordinator,
        entry: ConfigEntry,
        description: SmartClimateNumberDescription,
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
    def native_value(self) -> float:
        return self.coordinator.get_live_value(
            self.entity_description.config_key,
            self.entity_description.default_value,
        )

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_live_value(self.entity_description.config_key, value)
        self.async_write_ha_state()
