"""Lightweight Home Assistant stubs for running unit tests without HA core installed."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import sys
import types
from typing import Any


@dataclass
class FakeState:
    """Minimal stand-in for homeassistant.core.State."""

    state: str
    attributes: dict[str, Any] = field(default_factory=dict)


class FakeStateMachine:
    """Minimal stand-in for hass.states."""

    def __init__(self) -> None:
        self._states: dict[str, FakeState] = {}

    def set(self, entity_id: str, state: str, attributes: dict[str, Any] | None = None) -> None:
        self._states[entity_id] = FakeState(state=state, attributes=attributes or {})

    def get(self, entity_id: str) -> FakeState | None:
        return self._states.get(entity_id)


class FakeServiceRegistry:
    """Minimal stand-in for hass.services that records calls and optional mock responses."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, Any]]] = []
        self._registered: set[tuple[str, str]] = set()
        self.responses: dict[tuple[str, str], Any] = {}

    async def async_call(
        self,
        domain: str,
        service: str,
        service_data: dict[str, Any],
        blocking: bool = False,
        return_response: bool = False,
    ) -> Any:
        self.calls.append((domain, service, dict(service_data)))
        if return_response:
            return self.responses.get((domain, service))
        return None

    def has_service(self, domain: str, service: str) -> bool:
        return (domain, service) in self._registered

    def async_register(self, domain: str, service: str, handler: Any, schema: Any = None) -> None:
        self._registered.add((domain, service))


class FakeHass:
    """Minimal stand-in for HomeAssistant."""

    def __init__(self) -> None:
        self.states = FakeStateMachine()
        self.services = FakeServiceRegistry()
        self.data: dict[str, Any] = {}
        self.storage: dict[str, Any] = {}


@dataclass
class FakeConfigEntry:
    """Minimal stand-in for homeassistant.config_entries.ConfigEntry."""

    entry_id: str = "test_entry_1"
    data: dict[str, Any] = field(default_factory=dict)
    options: dict[str, Any] = field(default_factory=dict)


def install_ha_stubs(now_fn: Any | None = None) -> None:
    """Install minimal homeassistant stub modules into sys.modules if HA is not installed."""
    if "homeassistant" in sys.modules:
        return

    ha = types.ModuleType("homeassistant")
    sys.modules["homeassistant"] = ha

    # voluptuous stub if not installed
    if "voluptuous" not in sys.modules:
        try:
            import voluptuous  # noqa: F401
        except ImportError:
            vol = types.ModuleType("voluptuous")
            vol.Schema = lambda x: x
            vol.Required = lambda key, default=None, **kwargs: key
            vol.Optional = lambda key, default=None, **kwargs: key
            vol.All = lambda *args: args
            vol.Range = lambda **kwargs: kwargs
            sys.modules["voluptuous"] = vol

    const = types.ModuleType("homeassistant.const")
    const.STATE_UNKNOWN = "unknown"
    const.STATE_UNAVAILABLE = "unavailable"
    sys.modules["homeassistant.const"] = const

    core = types.ModuleType("homeassistant.core")
    core.HomeAssistant = FakeHass
    core.ServiceCall = object
    core.callback = lambda fn: fn
    sys.modules["homeassistant.core"] = core

    data_entry_flow = types.ModuleType("homeassistant.data_entry_flow")
    data_entry_flow.FlowResult = dict

    class _FakeSection:
        def __init__(self, schema: Any, options: dict[str, Any] | None = None) -> None:
            self.schema = schema
            self.options = options or {}

    data_entry_flow.section = lambda schema, options=None: _FakeSection(schema, options)
    sys.modules["homeassistant.data_entry_flow"] = data_entry_flow

    config_entries = types.ModuleType("homeassistant.config_entries")
    config_entries.ConfigEntry = FakeConfigEntry

    class _FakeConfigFlow:
        def __init_subclass__(cls, domain: str | None = None, **kwargs: Any) -> None:
            super().__init_subclass__(**kwargs)
            cls.domain = domain

        def async_show_form(
            self,
            *,
            step_id: str,
            data_schema: Any = None,
            errors: dict[str, str] | None = None,
            description_placeholders: dict[str, str] | None = None,
        ) -> dict[str, Any]:
            return {
                "type": "form",
                "step_id": step_id,
                "data_schema": data_schema,
                "errors": errors or {},
                "description_placeholders": description_placeholders,
            }

        def async_create_entry(
            self, *, title: str, data: dict[str, Any], options: dict[str, Any] | None = None
        ) -> dict[str, Any]:
            res: dict[str, Any] = {"type": "create_entry", "title": title, "data": data}
            if options is not None:
                res["options"] = options
            return res

        def async_update_reload_and_abort(
            self,
            entry: FakeConfigEntry,
            *,
            data: dict[str, Any] | None = None,
            options: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            if data is not None:
                entry.data = dict(data)
            if options is not None:
                entry.options = dict(options)
            return {"type": "abort", "reason": "reconfigure_successful", "entry": entry}

        def _get_reconfigure_entry(self) -> FakeConfigEntry:
            return getattr(self, "_test_reconfigure_entry")

    class _FakeOptionsFlow:
        def async_show_menu(
            self, *, step_id: str, menu_options: list[str] | dict[str, str]
        ) -> dict[str, Any]:
            return {"type": "menu", "step_id": step_id, "menu_options": list(menu_options)}

        def async_show_form(
            self,
            *,
            step_id: str,
            data_schema: Any = None,
            errors: dict[str, str] | None = None,
        ) -> dict[str, Any]:
            return {
                "type": "form",
                "step_id": step_id,
                "data_schema": data_schema,
                "errors": errors or {},
            }

        def async_create_entry(self, *, title: str, data: dict[str, Any]) -> dict[str, Any]:
            return {"type": "create_entry", "title": title, "data": data}

    config_entries.ConfigFlow = _FakeConfigFlow
    config_entries.OptionsFlow = _FakeOptionsFlow
    sys.modules["homeassistant.config_entries"] = config_entries

    helpers = types.ModuleType("homeassistant.helpers")
    selector_mod = types.ModuleType("homeassistant.helpers.selector")

    class _AnySelector:
        def __init__(self, config: Any = None, **kwargs: Any) -> None:
            self.config = config
            self.kwargs = kwargs

    class _NumberSelectorMode:
        BOX = "box"
        SLIDER = "slider"

    class _SelectSelectorMode:
        DROPDOWN = "dropdown"
        LIST = "list"

    selector_mod.EntitySelector = _AnySelector
    selector_mod.EntitySelectorConfig = lambda **kwargs: kwargs
    selector_mod.NumberSelector = _AnySelector
    selector_mod.NumberSelectorConfig = lambda **kwargs: kwargs
    selector_mod.NumberSelectorMode = _NumberSelectorMode
    selector_mod.TimeSelector = _AnySelector
    selector_mod.BooleanSelector = _AnySelector
    selector_mod.SelectSelector = _AnySelector
    selector_mod.SelectSelectorConfig = lambda **kwargs: kwargs
    selector_mod.SelectSelectorMode = _SelectSelectorMode
    selector_mod.SelectOptionDict = lambda **kwargs: kwargs

    helpers.selector = selector_mod
    sys.modules["homeassistant.helpers"] = helpers
    sys.modules["homeassistant.helpers.selector"] = selector_mod

    coord_mod = types.ModuleType("homeassistant.helpers.update_coordinator")

    class _FakeCoordinator:
        def __init__(self, hass: Any, logger: Any, *, name: str, update_interval: Any = None) -> None:
            self.hass = hass
            self.logger = logger
            self.name = name
            self.update_interval = update_interval
            self.data = None

        def __class_getitem__(cls, _item: Any) -> type:
            return cls

        async def async_request_refresh(self) -> None:
            self.data = await self._async_update_data()

        async def async_config_entry_first_refresh(self) -> None:
            self.data = await self._async_update_data()

    coord_mod.DataUpdateCoordinator = _FakeCoordinator
    sys.modules["homeassistant.helpers.update_coordinator"] = coord_mod

    storage_mod = types.ModuleType("homeassistant.helpers.storage")

    class _FakeStore:
        def __init__(self, hass: Any, version: int, key: str) -> None:
            self._hass = hass
            self._key = key

        def __class_getitem__(cls, _item: Any) -> type:
            return cls

        async def async_load(self) -> Any:
            return self._hass.storage.get(self._key)

        async def async_save(self, data: Any) -> None:
            self._hass.storage[self._key] = dict(data)

    storage_mod.Store = _FakeStore
    sys.modules["homeassistant.helpers.storage"] = storage_mod

    util_pkg = types.ModuleType("homeassistant.util")
    dt_mod = types.ModuleType("homeassistant.util.dt")
    dt_mod.now = now_fn if now_fn is not None else datetime.now
    util_pkg.dt = dt_mod
    sys.modules["homeassistant.util"] = util_pkg
    sys.modules["homeassistant.util.dt"] = dt_mod
