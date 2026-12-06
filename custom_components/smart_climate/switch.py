"""Switch entities for Smart Climate Optimizer (Auto Control & Dry-Run Mode)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME, VERSION
from .coordinator import SmartClimateCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Smart Climate control switches."""
    coordinator: SmartClimateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            SmartClimateAutomationSwitch(coordinator, entry),
            SmartClimateDryRunSwitch(coordinator, entry),
        ]
    )


class _BaseSmartClimateSwitch(CoordinatorEntity[SmartClimateCoordinator], SwitchEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: SmartClimateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=NAME,
            manufacturer="Smart Climate",
            model="Energy-Aware HVAC Optimizer",
            sw_version=VERSION,
        )


class SmartClimateAutomationSwitch(_BaseSmartClimateSwitch):
    """Master switch to enable or pause Smart Climate Optimizer."""

    _attr_name = "Automation Enabled"
    _attr_icon = "mdi:auto-mode"

    def __init__(self, coordinator: SmartClimateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_automation_enabled"

    @property
    def is_on(self) -> bool:
        return self.coordinator.automation_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_automation_enabled(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_automation_enabled(False)
        self.async_write_ha_state()


class SmartClimateDryRunSwitch(_BaseSmartClimateSwitch):
    """Toggle Dry-Run (advisory only) mode vs active HVAC control."""

    _attr_name = "Dry-Run Mode (Advise Only)"
    _attr_icon = "mdi:test-tube"

    def __init__(self, coordinator: SmartClimateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_dry_run_mode"

    @property
    def is_on(self) -> bool:
        return self.coordinator.dry_run

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_dry_run(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_dry_run(False)
        self.async_write_ha_state()
