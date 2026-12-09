"""Conditional binary sensor entities for Smart Climate Optimizer."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME, VERSION
from .coordinator import SmartClimateCoordinator
from .models import ClimateDecision


@dataclass(frozen=True, kw_only=True)
class SmartClimateBinarySensorDescription(BinarySensorEntityDescription):
    """Describe a Smart Climate binary sensor conditionally enabled by user hardware."""

    value_fn: Callable[[ClimateDecision], bool]
    enabled_fn: Callable[[SmartClimateCoordinator], bool] = lambda _c: True


BINARY_SENSORS: tuple[SmartClimateBinarySensorDescription, ...] = (
    SmartClimateBinarySensorDescription(
        key="free_period_active",
        name="Free Energy Period Active",
        icon="mdi:lightning-bolt-circle",
        value_fn=lambda d: d.free_period_active,
        enabled_fn=lambda c: c.enable_free_period,
    ),
    SmartClimateBinarySensorDescription(
        key="solar_surplus_active",
        name="Solar Surplus Active",
        icon="mdi:white-balance-sunny",
        value_fn=lambda d: d.solar_surplus_active,
        enabled_fn=lambda c: c.has_solar,
    ),
    SmartClimateBinarySensorDescription(
        key="economizer_available",
        name="Economizer Free Cooling Available",
        icon="mdi:weather-windy",
        value_fn=lambda d: d.economizer_available,
        enabled_fn=lambda c: c.has_outdoor_source,
    ),
    SmartClimateBinarySensorDescription(
        key="high_usage_guard_active",
        name="High Usage Guard Active",
        icon="mdi:shield-alert",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda d: d.high_usage_guard_active,
        enabled_fn=lambda c: c.has_usage_sensor,
    ),
    SmartClimateBinarySensorDescription(
        key="hot_duct_protection_active",
        name="Hot Duct Protection Active",
        icon="mdi:thermometer-alert",
        device_class=BinarySensorDeviceClass.HEAT,
        value_fn=lambda d: d.hot_duct_protection_active,
        enabled_fn=lambda c: c.has_duct_temp_source,
    ),
    SmartClimateBinarySensorDescription(
        key="cold_room_alert",
        name="Overnight Cold Room Alert",
        icon="mdi:snowflake-alert",
        device_class=BinarySensorDeviceClass.COLD,
        value_fn=lambda d: d.cold_room_alert,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up only the Smart Climate binary sensors relevant to configured hardware."""
    coordinator: SmartClimateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        SmartClimateBinarySensor(coordinator, entry, description)
        for description in BINARY_SENSORS
        if description.enabled_fn(coordinator)
    )


class SmartClimateBinarySensor(CoordinatorEntity[SmartClimateCoordinator], BinarySensorEntity):
    """Representation of a Smart Climate binary indicator."""

    entity_description: SmartClimateBinarySensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SmartClimateCoordinator,
        entry: ConfigEntry,
        description: SmartClimateBinarySensorDescription,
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
    def is_on(self) -> bool | None:
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)
