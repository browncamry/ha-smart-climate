"""The Smart Climate Optimizer Home Assistant integration."""

from __future__ import annotations

import logging
import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall

from .const import DOMAIN, PLATFORMS, SERVICE_FORCE_EVALUATE, SERVICE_SET_OVERRIDE
from .coordinator import SmartClimateCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Smart Climate Optimizer from a config entry."""
    coordinator = SmartClimateCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _register_services(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unload_ok


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload coordinator config when options are updated via UI."""
    coordinator: SmartClimateCoordinator | None = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if coordinator is not None:
        await coordinator.async_request_refresh()


def _register_services(hass: HomeAssistant) -> None:
    """Register domain services once."""
    if not hass.services.has_service(DOMAIN, SERVICE_FORCE_EVALUATE):

        async def _handle_force_evaluate(call: ServiceCall) -> None:
            for coordinator in hass.data.get(DOMAIN, {}).values():
                await coordinator.async_request_refresh()

        hass.services.async_register(DOMAIN, SERVICE_FORCE_EVALUATE, _handle_force_evaluate)

    if not hass.services.has_service(DOMAIN, SERVICE_SET_OVERRIDE):

        async def _handle_set_override(call: ServiceCall) -> None:
            minutes = int(call.data.get("minutes", 60))
            for coordinator in hass.data.get(DOMAIN, {}).values():
                await coordinator.async_set_temporary_override(minutes)

        hass.services.async_register(
            DOMAIN,
            SERVICE_SET_OVERRIDE,
            _handle_set_override,
            schema=vol.Schema({vol.Required("minutes", default=60): vol.All(int, vol.Range(min=0, max=720))}),
        )
