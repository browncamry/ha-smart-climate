"""Streamlined Config flow, Reconfigure flow, and Menu-based Options flow for Smart Climate Optimizer."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult, section
from homeassistant.helpers import selector

from .const import (
    CONF_ADAPTIVE_CO2_ENABLED,
    CONF_BASE_IDEAL_TEMP,
    CONF_BATTERY_CAPACITY_KWH,
    CONF_BATTERY_RESERVE_SOC,
    CONF_BATTERY_SOC_SENSOR,
    CONF_BEDROOM_TEMP_SENSORS,
    CONF_BEDROOM_ZONES,
    CONF_CHEAP_OVERNIGHT_COOL_TARGET,
    CONF_CHEAP_OVERNIGHT_END,
    CONF_CHEAP_OVERNIGHT_HEAT_TARGET,
    CONF_CHEAP_OVERNIGHT_INCLUDE_LIVING,
    CONF_CHEAP_OVERNIGHT_START,
    CONF_CO2_SENSORS,
    CONF_CONSUMED_POWER_SENSOR,
    CONF_COOL_LIVING_IN_PEAK,
    CONF_DAMPER_COVER_ENTITIES,
    CONF_DAMPER_MAX_ENTITIES,
    CONF_DAMPER_MIN_ENTITIES,
    CONF_DAY_ZONE_END,
    CONF_DAY_ZONE_START,
    CONF_DISABLED_SENSORS,
    CONF_DISABLED_ZONES,
    CONF_DRY_RUN,
    CONF_DUCT_TEMP_SENSOR,
    CONF_ECONOMIZER_DELTA_C,
    CONF_ENABLE_CHEAP_OVERNIGHT,
    CONF_ENABLE_COMFORT_FAN,
    CONF_ENABLE_FREE_PERIOD,
    CONF_ENABLE_MORNING_WARMUP,
    CONF_ENABLE_OVERNIGHT_HEATING,
    CONF_ENABLE_SOLAR_BANKING,
    CONF_FORECAST_MAX_SENSOR,
    CONF_FREE_COOL_TARGET,
    CONF_FREE_EARLY_MIN_SOC,
    CONF_FREE_EARLY_MIN_USABLE_KWH,
    CONF_FREE_EARLY_START_MINUTES,
    CONF_FREE_HEAT_TARGET,
    CONF_FREE_PERIOD_END,
    CONF_FREE_PERIOD_START,
    CONF_GRID_IMPORT_SENSOR,
    CONF_GRID_INVERT_SIGN,
    CONF_HAS_FRESH_AIR_INTAKE,
    CONF_HIGH_USAGE_LIMIT_KW,
    CONF_HUMIDITY_SENSORS,
    CONF_HVAC_POWER_KW,
    CONF_HVAC_TOPOLOGY,
    CONF_LIVING_DAY_BEDROOMS_NIGHT,
    CONF_LIVING_TEMP_SENSORS,
    CONF_LIVING_ZONES,
    CONF_MAIN_CLIMATE,
    CONF_MAX_VENT_SUPPLY_TEMP,
    CONF_MIN_OFF_MINUTES,
    CONF_MIN_RUN_MINUTES,
    CONF_OUTDOOR_TEMP_SENSOR,
    CONF_OVERNIGHT_END,
    CONF_OVERNIGHT_FLAT_TARGET,
    CONF_OVERNIGHT_START,
    CONF_OVERNIGHT_USE_STEPPED_CURVE,
    CONF_PEAK_ALLOW_GRID_COOLING,
    CONF_PEAK_END,
    CONF_PEAK_MAX_TEMP,
    CONF_PEAK_SOC_ABUNDANT,
    CONF_PEAK_SOC_MIN,
    CONF_PEAK_START,
    CONF_PRECOOL_LIVING_IN_FREE,
    CONF_PROJECTED_SOC_ABUNDANT,
    CONF_PROJECTED_SOC_MIN,
    CONF_PV_POWER_SENSOR,
    CONF_PV_SURPLUS_KW,
    CONF_SOLAR_BANKING_LEAD_MINUTES,
    CONF_TARGET_CO2_PPM,
    CONF_VENT_DAMPER_MILD_PCT,
    CONF_VENT_DAMPER_WARM_PCT,
    CONF_VENT_MAX_FAN_MODE,
    CONF_WEATHER_ENTITY,
    DEFAULT_ADAPTIVE_CO2_ENABLED,
    DEFAULT_BASE_IDEAL_TEMP,
    DEFAULT_BATTERY_RESERVE_SOC,
    DEFAULT_CHEAP_OVERNIGHT_COOL_TARGET,
    DEFAULT_CHEAP_OVERNIGHT_END,
    DEFAULT_CHEAP_OVERNIGHT_HEAT_TARGET,
    DEFAULT_CHEAP_OVERNIGHT_INCLUDE_LIVING,
    DEFAULT_CHEAP_OVERNIGHT_START,
    DEFAULT_COOL_LIVING_IN_PEAK,
    DEFAULT_DAY_ZONE_END,
    DEFAULT_DAY_ZONE_START,
    DEFAULT_DRY_RUN,
    DEFAULT_ECONOMIZER_DELTA_C,
    DEFAULT_ENABLE_CHEAP_OVERNIGHT,
    DEFAULT_ENABLE_COMFORT_FAN,
    DEFAULT_ENABLE_FREE_PERIOD,
    DEFAULT_ENABLE_MORNING_WARMUP,
    DEFAULT_ENABLE_OVERNIGHT_HEATING,
    DEFAULT_FREE_COOL_TARGET,
    DEFAULT_FREE_EARLY_MIN_SOC,
    DEFAULT_FREE_EARLY_MIN_USABLE_KWH,
    DEFAULT_FREE_EARLY_START_MINUTES,
    DEFAULT_FREE_HEAT_TARGET,
    DEFAULT_FREE_PERIOD_END,
    DEFAULT_FREE_PERIOD_START,
    DEFAULT_GRID_INVERT_SIGN,
    DEFAULT_HAS_FRESH_AIR_INTAKE,
    DEFAULT_HIGH_USAGE_LIMIT_KW,
    DEFAULT_HVAC_POWER_KW_DUCTED,
    DEFAULT_HVAC_POWER_KW_MULTI,
    DEFAULT_HVAC_POWER_KW_SINGLE,
    DEFAULT_HVAC_TOPOLOGY,
    DEFAULT_LIVING_DAY_BEDROOMS_NIGHT,
    DEFAULT_MAX_VENT_SUPPLY_TEMP,
    DEFAULT_MIN_OFF_MINUTES,
    DEFAULT_MIN_RUN_MINUTES,
    DEFAULT_OVERNIGHT_END,
    DEFAULT_OVERNIGHT_FLAT_TARGET,
    DEFAULT_OVERNIGHT_START,
    DEFAULT_OVERNIGHT_USE_STEPPED_CURVE,
    DEFAULT_PEAK_ALLOW_GRID_COOLING,
    DEFAULT_PEAK_END,
    DEFAULT_PEAK_MAX_TEMP,
    DEFAULT_PEAK_SOC_ABUNDANT,
    DEFAULT_PEAK_SOC_MIN,
    DEFAULT_PEAK_START,
    DEFAULT_PRECOOL_LIVING_IN_FREE,
    DEFAULT_PROJECTED_SOC_ABUNDANT,
    DEFAULT_PROJECTED_SOC_MIN,
    DEFAULT_PV_SURPLUS_KW,
    DEFAULT_SOLAR_BANKING_LEAD_MINUTES,
    DEFAULT_TARGET_CO2_PPM,
    DEFAULT_VENT_DAMPER_MILD_PCT,
    DEFAULT_VENT_DAMPER_WARM_PCT,
    DEFAULT_VENT_MAX_FAN_MODE,
    DOMAIN,
    HvacTopology,
    NAME,
)

SECTION_KEYS: frozenset[str] = frozenset(
    {
        "dampers",
        "grid_meters",
        "room_sensors",
        "advanced_targets",
        "cheap_overnight_settings",
        "day_night_zone_schedule",
        "seasonal_exclusions",
        "battery_advanced",
        "solar_banking_advanced",
        "vent_advanced",
    }
)


def flatten_section_input(user_input: dict[str, Any]) -> dict[str, Any]:
    """Flatten HA collapsible section dicts back into top-level flat config keys."""
    flat: dict[str, Any] = {}
    for key, value in user_input.items():
        if key in SECTION_KEYS and isinstance(value, dict):
            flat.update(value)
        else:
            flat[key] = value
    return flat


def _entity_selector(
    domain: str,
    multiple: bool = False,
    device_class: str | None = None,
) -> selector.EntitySelector:
    kwargs: dict[str, Any] = {"domain": domain, "multiple": multiple}
    if device_class is not None:
        kwargs["device_class"] = device_class
    return selector.EntitySelector(selector.EntitySelectorConfig(**kwargs))


def _number_selector(min_val: float, max_val: float, step: float = 0.5) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=min_val,
            max=max_val,
            step=step,
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def _time_selector() -> selector.TimeSelector:
    return selector.TimeSelector()


def _fan_cap_selector() -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[
                selector.SelectOptionDict(value="low", label="Low (quietest / lowest pressure)"),
                selector.SelectOptionDict(value="medium", label="Medium"),
                selector.SelectOptionDict(value="auto", label="Auto"),
                selector.SelectOptionDict(value="high", label="High (maximum airflow)"),
            ],
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _time_default(data: dict[str, Any], key: str, fallback: str) -> str:
    val = str(data.get(key, fallback))
    return val if len(val) >= 8 else f"{val}:00"


def _opt_entity_key(
    data: dict[str, Any], key: str, multiple: bool = False
) -> vol.Optional:
    existing = data.get(key)
    if multiple:
        return vol.Optional(key, default=existing if isinstance(existing, list) else [])
    if existing:
        return vol.Optional(key, description={"suggested_value": existing})
    return vol.Optional(key)


def _default_hvac_kw(data: dict[str, Any]) -> float:
    topology = data.get(CONF_HVAC_TOPOLOGY, DEFAULT_HVAC_TOPOLOGY)
    return {
        HvacTopology.DUCTED_ZONES.value: DEFAULT_HVAC_POWER_KW_DUCTED,
        HvacTopology.SINGLE_ZONE.value: DEFAULT_HVAC_POWER_KW_SINGLE,
        HvacTopology.MULTI_SPLIT.value: DEFAULT_HVAC_POWER_KW_MULTI,
    }.get(topology, DEFAULT_HVAC_POWER_KW_DUCTED)


class SmartClimateConfigFlow(ConfigFlow, domain=DOMAIN):
    """Streamlined 4-step UI setup & reconfigure flow with collapsible advanced sections."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._reconfigure_entry: ConfigEntry | None = None
        self._has_solar: bool = False
        self._has_battery: bool = False

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Swap inverters, HVAC entities, or sensors in-place without losing history."""
        self._reconfigure_entry = self._get_reconfigure_entry()
        self._data = {**self._reconfigure_entry.data, **self._reconfigure_entry.options}
        self._has_solar = bool(self._data.get(CONF_PV_POWER_SENSOR))
        self._has_battery = bool(self._data.get(CONF_BATTERY_SOC_SENSOR))
        return await self.async_step_user(user_input)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Step 1: Minimal essentials — HVAC type, Solar/Battery presence & Dry-Run toggle."""
        if user_input is not None:
            flat = flatten_section_input(user_input)
            self._has_solar = bool(flat.pop("has_solar", False))
            self._has_battery = bool(flat.pop("has_battery", False))
            if not self._has_solar:
                self._data.pop(CONF_PV_POWER_SENSOR, None)
            if not self._has_battery:
                self._data.pop(CONF_BATTERY_SOC_SENSOR, None)
                self._data.pop(CONF_BATTERY_CAPACITY_KWH, None)
            if not self._has_solar and not self._has_battery:
                self._data.pop(CONF_GRID_IMPORT_SENSOR, None)
                self._data.pop(CONF_CONSUMED_POWER_SENSOR, None)
            self._data.update(flat)
            return await self.async_step_hvac()

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_HVAC_TOPOLOGY,
                    default=self._data.get(CONF_HVAC_TOPOLOGY, DEFAULT_HVAC_TOPOLOGY),
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            selector.SelectOptionDict(
                                value=HvacTopology.DUCTED_ZONES.value,
                                label="Ducted HVAC with Zone Controllers (iZone, Actron, AirTouch, MyAir)",
                            ),
                            selector.SelectOptionDict(
                                value=HvacTopology.SINGLE_ZONE.value,
                                label="Single-Zone / Split System / Smart Thermostat (Daikin, Sensibo, Ecobee)",
                            ),
                            selector.SelectOptionDict(
                                value=HvacTopology.MULTI_SPLIT.value,
                                label="Multi-Split (Independent Room AC Units, no master controller)",
                            ),
                        ],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required("has_solar", default=self._has_solar): selector.BooleanSelector(),
                vol.Required("has_battery", default=self._has_battery): selector.BooleanSelector(),
                vol.Required(
                    CONF_DRY_RUN,
                    default=bool(self._data.get(CONF_DRY_RUN, DEFAULT_DRY_RUN)),
                ): selector.BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_hvac(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Step 2: Pick climate entities (optional dampers tucked into a collapsible section)."""
        topology = self._data.get(CONF_HVAC_TOPOLOGY, DEFAULT_HVAC_TOPOLOGY)
        errors: dict[str, str] = {}

        if user_input is not None:
            flat = flatten_section_input(user_input)
            if topology == HvacTopology.MULTI_SPLIT.value and not (
                flat.get(CONF_BEDROOM_ZONES) or flat.get(CONF_LIVING_ZONES)
            ):
                errors["base"] = "no_climate_units"
            else:
                if topology == HvacTopology.SINGLE_ZONE.value:
                    self._data[CONF_BEDROOM_ZONES] = []
                    self._data[CONF_LIVING_ZONES] = []
                    self._data[CONF_DAMPER_MAX_ENTITIES] = []
                    self._data[CONF_DAMPER_MIN_ENTITIES] = []
                    self._data[CONF_DAMPER_COVER_ENTITIES] = []
                elif topology == HvacTopology.MULTI_SPLIT.value:
                    self._data.pop(CONF_MAIN_CLIMATE, None)
                    self._data[CONF_DAMPER_MAX_ENTITIES] = []
                    self._data[CONF_DAMPER_MIN_ENTITIES] = []
                    self._data[CONF_DAMPER_COVER_ENTITIES] = []
                self._data.update(flat)
                return await self.async_step_sensors()

        fields: dict[Any, Any] = {}
        if topology == HvacTopology.SINGLE_ZONE.value:
            existing_main = self._data.get(CONF_MAIN_CLIMATE)
            key = (
                vol.Required(CONF_MAIN_CLIMATE, default=existing_main)
                if existing_main
                else vol.Required(CONF_MAIN_CLIMATE)
            )
            fields[key] = _entity_selector("climate")
        elif topology == HvacTopology.MULTI_SPLIT.value:
            fields[_opt_entity_key(self._data, CONF_BEDROOM_ZONES, multiple=True)] = (
                _entity_selector("climate", multiple=True)
            )
            fields[_opt_entity_key(self._data, CONF_LIVING_ZONES, multiple=True)] = (
                _entity_selector("climate", multiple=True)
            )
        else:  # DUCTED_ZONES
            existing_main = self._data.get(CONF_MAIN_CLIMATE)
            key = (
                vol.Required(CONF_MAIN_CLIMATE, default=existing_main)
                if existing_main
                else vol.Required(CONF_MAIN_CLIMATE)
            )
            fields[key] = _entity_selector("climate")
            fields[_opt_entity_key(self._data, CONF_BEDROOM_ZONES, multiple=True)] = (
                _entity_selector("climate", multiple=True)
            )
            fields[_opt_entity_key(self._data, CONF_LIVING_ZONES, multiple=True)] = (
                _entity_selector("climate", multiple=True)
            )
            fields[vol.Required("dampers")] = section(
                vol.Schema(
                    {
                        _opt_entity_key(self._data, CONF_DAMPER_MAX_ENTITIES, multiple=True): (
                            _entity_selector("number", multiple=True)
                        ),
                        _opt_entity_key(self._data, CONF_DAMPER_MIN_ENTITIES, multiple=True): (
                            _entity_selector("number", multiple=True)
                        ),
                        _opt_entity_key(self._data, CONF_DAMPER_COVER_ENTITIES, multiple=True): (
                            _entity_selector("cover", multiple=True)
                        ),
                    }
                ),
                {"collapsed": True},
            )

        return self.async_show_form(
            step_id="hvac",
            data_schema=vol.Schema(fields),
            errors=errors,
        )

    async def async_step_sensors(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Step 3: Core Weather/Solar/Battery sensors up top; Grid & Room sensors collapsed."""
        if user_input is not None:
            flat = flatten_section_input(user_input)
            for key in (
                CONF_WEATHER_ENTITY,
                CONF_PV_POWER_SENSOR,
                CONF_BATTERY_SOC_SENSOR,
                CONF_BATTERY_CAPACITY_KWH,
                CONF_GRID_IMPORT_SENSOR,
                CONF_CONSUMED_POWER_SENSOR,
                CONF_FORECAST_MAX_SENSOR,
                CONF_OUTDOOR_TEMP_SENSOR,
                CONF_DUCT_TEMP_SENSOR,
            ):
                self._data.pop(key, None)
            self._data.update(flat)
            return await self.async_step_schedule()

        fields: dict[Any, Any] = {
            _opt_entity_key(self._data, CONF_WEATHER_ENTITY): _entity_selector("weather"),
        }

        if self._has_solar:
            fields[_opt_entity_key(self._data, CONF_PV_POWER_SENSOR)] = _entity_selector(
                "sensor", device_class="power"
            )

        if self._has_battery:
            fields[_opt_entity_key(self._data, CONF_BATTERY_SOC_SENSOR)] = _entity_selector(
                "sensor", device_class="battery"
            )
            cap_default = self._data.get(CONF_BATTERY_CAPACITY_KWH)
            cap_key = (
                vol.Optional(
                    CONF_BATTERY_CAPACITY_KWH, description={"suggested_value": cap_default}
                )
                if cap_default
                else vol.Optional(CONF_BATTERY_CAPACITY_KWH)
            )
            fields[cap_key] = _number_selector(0.0, 200.0, 0.5)

        if self._has_solar or self._has_battery:
            fields[vol.Required("grid_meters")] = section(
                vol.Schema(
                    {
                        _opt_entity_key(self._data, CONF_GRID_IMPORT_SENSOR): _entity_selector(
                            "sensor", device_class="power"
                        ),
                        vol.Optional(
                            CONF_GRID_INVERT_SIGN,
                            default=bool(
                                self._data.get(CONF_GRID_INVERT_SIGN, DEFAULT_GRID_INVERT_SIGN)
                            ),
                        ): selector.BooleanSelector(),
                        _opt_entity_key(self._data, CONF_CONSUMED_POWER_SENSOR): _entity_selector(
                            "sensor", device_class="power"
                        ),
                    }
                ),
                {"collapsed": True},
            )

        fields[vol.Required("room_sensors")] = section(
            vol.Schema(
                {
                    _opt_entity_key(self._data, CONF_FORECAST_MAX_SENSOR): _entity_selector(
                        "sensor"
                    ),
                    _opt_entity_key(self._data, CONF_OUTDOOR_TEMP_SENSOR): _entity_selector(
                        "sensor", device_class="temperature"
                    ),
                    _opt_entity_key(self._data, CONF_DUCT_TEMP_SENSOR): _entity_selector(
                        "sensor", device_class="temperature"
                    ),
                    _opt_entity_key(
                        self._data, CONF_BEDROOM_TEMP_SENSORS, multiple=True
                    ): _entity_selector("sensor", multiple=True, device_class="temperature"),
                    _opt_entity_key(
                        self._data, CONF_LIVING_TEMP_SENSORS, multiple=True
                    ): _entity_selector("sensor", multiple=True, device_class="temperature"),
                    _opt_entity_key(self._data, CONF_CO2_SENSORS, multiple=True): _entity_selector(
                        "sensor", multiple=True, device_class="carbon_dioxide"
                    ),
                    _opt_entity_key(
                        self._data, CONF_HUMIDITY_SENSORS, multiple=True
                    ): _entity_selector("sensor", multiple=True, device_class="humidity"),
                }
            ),
            {"collapsed": True},
        )

        return self.async_show_form(step_id="sensors", data_schema=vol.Schema(fields))

    async def async_step_schedule(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Step 4: Only 6 core schedule fields visible; everything else tucked into Advanced."""
        if user_input is not None:
            self._data.update(flatten_section_input(user_input))
            if self._reconfigure_entry is not None:
                return self.async_update_reload_and_abort(
                    self._reconfigure_entry,
                    data=self._data,
                    options={},
                )
            return self.async_create_entry(title=NAME, data=self._data)

        has_solar = bool(self._data.get(CONF_PV_POWER_SENSOR))
        has_battery = bool(self._data.get(CONF_BATTERY_SOC_SENSOR))
        cap_val = self._data.get(CONF_BATTERY_CAPACITY_KWH)
        has_cap = has_battery and cap_val is not None and float(cap_val) > 0.0
        is_solar_only = has_solar and not has_battery

        adv_fields: dict[Any, Any] = {
            vol.Required(
                CONF_FREE_PERIOD_START,
                default=_time_default(
                    self._data, CONF_FREE_PERIOD_START, DEFAULT_FREE_PERIOD_START
                ),
            ): _time_selector(),
            vol.Required(
                CONF_FREE_PERIOD_END,
                default=_time_default(self._data, CONF_FREE_PERIOD_END, DEFAULT_FREE_PERIOD_END),
            ): _time_selector(),
            vol.Required(
                CONF_FREE_COOL_TARGET,
                default=float(self._data.get(CONF_FREE_COOL_TARGET, DEFAULT_FREE_COOL_TARGET)),
            ): _number_selector(16.0, 25.0, 0.5),
            vol.Required(
                CONF_FREE_HEAT_TARGET,
                default=float(self._data.get(CONF_FREE_HEAT_TARGET, DEFAULT_FREE_HEAT_TARGET)),
            ): _number_selector(18.0, 26.0, 0.5),
            vol.Required(
                CONF_OVERNIGHT_START,
                default=_time_default(self._data, CONF_OVERNIGHT_START, DEFAULT_OVERNIGHT_START),
            ): _time_selector(),
            vol.Required(
                CONF_OVERNIGHT_END,
                default=_time_default(self._data, CONF_OVERNIGHT_END, DEFAULT_OVERNIGHT_END),
            ): _time_selector(),
            vol.Required(
                CONF_ENABLE_CHEAP_OVERNIGHT,
                default=bool(
                    self._data.get(CONF_ENABLE_CHEAP_OVERNIGHT, DEFAULT_ENABLE_CHEAP_OVERNIGHT)
                ),
            ): selector.BooleanSelector(),
        }

        if has_solar:
            adv_fields[
                vol.Required(
                    CONF_PV_SURPLUS_KW,
                    default=float(self._data.get(CONF_PV_SURPLUS_KW, DEFAULT_PV_SURPLUS_KW)),
                )
            ] = _number_selector(0.5, 20.0, 0.5)
            adv_fields[
                vol.Required(
                    CONF_ENABLE_SOLAR_BANKING,
                    default=bool(self._data.get(CONF_ENABLE_SOLAR_BANKING, is_solar_only)),
                )
            ] = selector.BooleanSelector()

        if has_cap:
            adv_fields[
                vol.Required(
                    CONF_HVAC_POWER_KW,
                    default=float(self._data.get(CONF_HVAC_POWER_KW, _default_hvac_kw(self._data))),
                )
            ] = _number_selector(0.3, 15.0, 0.1)
            adv_fields[
                vol.Required(
                    CONF_PROJECTED_SOC_MIN,
                    default=float(self._data.get(CONF_PROJECTED_SOC_MIN, DEFAULT_PROJECTED_SOC_MIN)),
                )
            ] = _number_selector(10.0, 80.0, 1.0)
        elif has_battery:
            adv_fields[
                vol.Required(
                    CONF_PEAK_SOC_MIN,
                    default=float(self._data.get(CONF_PEAK_SOC_MIN, DEFAULT_PEAK_SOC_MIN)),
                )
            ] = _number_selector(10.0, 95.0, 1.0)
        else:
            adv_fields[
                vol.Required(
                    CONF_PEAK_ALLOW_GRID_COOLING,
                    default=bool(
                        self._data.get(CONF_PEAK_ALLOW_GRID_COOLING, DEFAULT_PEAK_ALLOW_GRID_COOLING)
                    ),
                )
            ] = selector.BooleanSelector()

        if self._data.get(CONF_CO2_SENSORS):
            adv_fields[
                vol.Required(
                    CONF_TARGET_CO2_PPM,
                    default=float(self._data.get(CONF_TARGET_CO2_PPM, DEFAULT_TARGET_CO2_PPM)),
                )
            ] = _number_selector(450.0, 1500.0, 25.0)

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_BASE_IDEAL_TEMP,
                    default=float(self._data.get(CONF_BASE_IDEAL_TEMP, DEFAULT_BASE_IDEAL_TEMP)),
                ): _number_selector(18.0, 28.0, 0.5),
                vol.Required(
                    CONF_PEAK_START,
                    default=_time_default(self._data, CONF_PEAK_START, DEFAULT_PEAK_START),
                ): _time_selector(),
                vol.Required(
                    CONF_PEAK_END,
                    default=_time_default(self._data, CONF_PEAK_END, DEFAULT_PEAK_END),
                ): _time_selector(),
                vol.Required(
                    CONF_ENABLE_FREE_PERIOD,
                    default=bool(
                        self._data.get(CONF_ENABLE_FREE_PERIOD, DEFAULT_ENABLE_FREE_PERIOD)
                    ),
                ): selector.BooleanSelector(),
                vol.Required(
                    CONF_ENABLE_OVERNIGHT_HEATING,
                    default=bool(
                        self._data.get(
                            CONF_ENABLE_OVERNIGHT_HEATING, DEFAULT_ENABLE_OVERNIGHT_HEATING
                        )
                    ),
                ): selector.BooleanSelector(),
                vol.Required("advanced_targets"): section(
                    vol.Schema(adv_fields),
                    {"collapsed": True},
                ),
            }
        )
        return self.async_show_form(step_id="schedule", data_schema=schema)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the menu-based options flow handler."""
        return SmartClimateOptionsFlow(config_entry)


class SmartClimateOptionsFlow(OptionsFlow):
    """Clean category-menu Options Flow so users only see 3-6 focused fields at a time."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        self._entry = config_entry

    def _current(self) -> dict[str, Any]:
        return {**self._entry.data, **self._entry.options}

    def _configured_multi_selector(self, entity_ids: list[str]) -> selector.SelectSelector:
        """Build a multi-select dropdown of already-configured entities with friendly names."""
        hass = getattr(self, "hass", None)
        options: list[selector.SelectOptionDict] = []
        seen: set[str] = set()
        for entity_id in entity_ids:
            if not entity_id or entity_id in seen:
                continue
            seen.add(entity_id)
            label = entity_id
            if hass is not None:
                state = hass.states.get(entity_id)
                friendly = state.attributes.get("friendly_name") if state else None
                if friendly:
                    label = f"{friendly} ({entity_id})"
            options.append(selector.SelectOptionDict(value=entity_id, label=label))
        return selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=options,
                multiple=True,
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        )

    def _save_partial(self, user_input: dict[str, Any]) -> FlowResult:
        """Merge one submenu's fields into existing entry.options without erasing other tabs."""
        updated = dict(self._entry.options)
        updated.update(flatten_section_input(user_input))
        return self.async_create_entry(title="", data=updated)

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Show a tidy category menu tailored to configured hardware."""
        current = self._current()
        menu: list[str] = ["tariff_comfort"]
        if current.get(CONF_PV_POWER_SENSOR) or current.get(CONF_BATTERY_SOC_SENSOR):
            menu.append("solar_battery")
        menu.append("ventilation")
        menu.append("heating_zones")
        menu.append("sensors")
        menu.append("advanced")
        return self.async_show_menu(step_id="init", menu_options=menu)

    async def async_step_tariff_comfort(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Category 1: Core tariff windows (Peak & Free Energy) and peak grid policy."""
        if user_input is not None:
            return self._save_partial(user_input)

        current = self._current()
        fields: dict[Any, Any] = {
            vol.Required(
                CONF_PEAK_START,
                default=_time_default(current, CONF_PEAK_START, DEFAULT_PEAK_START),
            ): _time_selector(),
            vol.Required(
                CONF_PEAK_END,
                default=_time_default(current, CONF_PEAK_END, DEFAULT_PEAK_END),
            ): _time_selector(),
            vol.Required(
                CONF_ENABLE_FREE_PERIOD,
                default=bool(current.get(CONF_ENABLE_FREE_PERIOD, DEFAULT_ENABLE_FREE_PERIOD)),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_FREE_PERIOD_START,
                default=_time_default(current, CONF_FREE_PERIOD_START, DEFAULT_FREE_PERIOD_START),
            ): _time_selector(),
            vol.Required(
                CONF_FREE_PERIOD_END,
                default=_time_default(current, CONF_FREE_PERIOD_END, DEFAULT_FREE_PERIOD_END),
            ): _time_selector(),
            vol.Required(
                CONF_ENABLE_CHEAP_OVERNIGHT,
                default=bool(
                    current.get(CONF_ENABLE_CHEAP_OVERNIGHT, DEFAULT_ENABLE_CHEAP_OVERNIGHT)
                ),
            ): selector.BooleanSelector(),
        }
        cheap_fields: dict[Any, Any] = {
            vol.Required(
                CONF_CHEAP_OVERNIGHT_START,
                default=_time_default(
                    current, CONF_CHEAP_OVERNIGHT_START, DEFAULT_CHEAP_OVERNIGHT_START
                ),
            ): _time_selector(),
            vol.Required(
                CONF_CHEAP_OVERNIGHT_END,
                default=_time_default(
                    current, CONF_CHEAP_OVERNIGHT_END, DEFAULT_CHEAP_OVERNIGHT_END
                ),
            ): _time_selector(),
            vol.Required(
                CONF_CHEAP_OVERNIGHT_COOL_TARGET,
                default=float(
                    current.get(
                        CONF_CHEAP_OVERNIGHT_COOL_TARGET, DEFAULT_CHEAP_OVERNIGHT_COOL_TARGET
                    )
                ),
            ): _number_selector(16.0, 26.0, 0.5),
            vol.Required(
                CONF_CHEAP_OVERNIGHT_HEAT_TARGET,
                default=float(
                    current.get(
                        CONF_CHEAP_OVERNIGHT_HEAT_TARGET, DEFAULT_CHEAP_OVERNIGHT_HEAT_TARGET
                    )
                ),
            ): _number_selector(17.0, 25.0, 0.5),
        }
        if current.get(CONF_LIVING_ZONES):
            cheap_fields[
                vol.Required(
                    CONF_CHEAP_OVERNIGHT_INCLUDE_LIVING,
                    default=bool(
                        current.get(
                            CONF_CHEAP_OVERNIGHT_INCLUDE_LIVING,
                            DEFAULT_CHEAP_OVERNIGHT_INCLUDE_LIVING,
                        )
                    ),
                )
            ] = selector.BooleanSelector()
        fields[vol.Required("cheap_overnight_settings")] = section(
            vol.Schema(cheap_fields),
            {"collapsed": True},
        )
        fields[
            vol.Required(
                CONF_PEAK_MAX_TEMP,
                default=float(current.get(CONF_PEAK_MAX_TEMP, DEFAULT_PEAK_MAX_TEMP)),
            )
        ] = _number_selector(0.0, 35.0, 0.5)
        if not current.get(CONF_BATTERY_SOC_SENSOR):
            fields[
                vol.Required(
                    CONF_PEAK_ALLOW_GRID_COOLING,
                    default=bool(
                        current.get(CONF_PEAK_ALLOW_GRID_COOLING, DEFAULT_PEAK_ALLOW_GRID_COOLING)
                    ),
                )
            ] = selector.BooleanSelector()

        return self.async_show_form(step_id="tariff_comfort", data_schema=vol.Schema(fields))

    async def async_step_solar_battery(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Category 2: Solar surplus, pre-peak banking, battery sizing, and early free start."""
        if user_input is not None:
            return self._save_partial(user_input)

        current = self._current()
        has_solar = bool(current.get(CONF_PV_POWER_SENSOR))
        has_battery = bool(current.get(CONF_BATTERY_SOC_SENSOR))
        is_solar_only = has_solar and not has_battery

        fields: dict[Any, Any] = {}
        if has_solar:
            fields[
                vol.Required(
                    CONF_PV_SURPLUS_KW,
                    default=float(current.get(CONF_PV_SURPLUS_KW, DEFAULT_PV_SURPLUS_KW)),
                )
            ] = _number_selector(0.5, 20.0, 0.5)
            fields[
                vol.Required(
                    CONF_ENABLE_SOLAR_BANKING,
                    default=bool(current.get(CONF_ENABLE_SOLAR_BANKING, is_solar_only)),
                )
            ] = selector.BooleanSelector()
            fields[vol.Required("solar_banking_advanced")] = section(
                vol.Schema(
                    {
                        vol.Required(
                            CONF_SOLAR_BANKING_LEAD_MINUTES,
                            default=int(
                                current.get(
                                    CONF_SOLAR_BANKING_LEAD_MINUTES,
                                    DEFAULT_SOLAR_BANKING_LEAD_MINUTES,
                                )
                            ),
                        ): _number_selector(30, 360, 30),
                    }
                ),
                {"collapsed": True},
            )

        if has_battery:
            existing_cap = current.get(CONF_BATTERY_CAPACITY_KWH)
            has_cap = existing_cap is not None and float(existing_cap) > 0.0
            fields[
                vol.Optional(
                    CONF_BATTERY_CAPACITY_KWH,
                    default=float(existing_cap) if existing_cap is not None else 0.0,
                )
            ] = _number_selector(0.0, 200.0, 0.5)
            fields[
                vol.Required(
                    CONF_FREE_EARLY_START_MINUTES,
                    default=int(
                        current.get(CONF_FREE_EARLY_START_MINUTES, DEFAULT_FREE_EARLY_START_MINUTES)
                    ),
                )
            ] = _number_selector(0, 180, 15)
            fields[
                vol.Required(
                    CONF_FREE_EARLY_MIN_SOC,
                    default=float(current.get(CONF_FREE_EARLY_MIN_SOC, DEFAULT_FREE_EARLY_MIN_SOC)),
                )
            ] = _number_selector(10.0, 95.0, 5.0)

            bat_adv: dict[Any, Any] = {
                vol.Required(
                    CONF_FREE_EARLY_MIN_USABLE_KWH,
                    default=float(
                        current.get(
                            CONF_FREE_EARLY_MIN_USABLE_KWH, DEFAULT_FREE_EARLY_MIN_USABLE_KWH
                        )
                    ),
                ): _number_selector(0.0, 50.0, 0.5),
            }
            if has_cap:
                bat_adv[
                    vol.Required(
                        CONF_BATTERY_RESERVE_SOC,
                        default=float(
                            current.get(CONF_BATTERY_RESERVE_SOC, DEFAULT_BATTERY_RESERVE_SOC)
                        ),
                    )
                ] = _number_selector(0.0, 50.0, 1.0)
                bat_adv[
                    vol.Required(
                        CONF_HVAC_POWER_KW,
                        default=float(current.get(CONF_HVAC_POWER_KW, _default_hvac_kw(current))),
                    )
                ] = _number_selector(0.3, 15.0, 0.1)
                bat_adv[
                    vol.Required(
                        CONF_PROJECTED_SOC_MIN,
                        default=float(
                            current.get(CONF_PROJECTED_SOC_MIN, DEFAULT_PROJECTED_SOC_MIN)
                        ),
                    )
                ] = _number_selector(10.0, 80.0, 1.0)
                bat_adv[
                    vol.Required(
                        CONF_PROJECTED_SOC_ABUNDANT,
                        default=float(
                            current.get(CONF_PROJECTED_SOC_ABUNDANT, DEFAULT_PROJECTED_SOC_ABUNDANT)
                        ),
                    )
                ] = _number_selector(20.0, 95.0, 1.0)
            else:
                bat_adv[
                    vol.Required(
                        CONF_PEAK_SOC_MIN,
                        default=float(current.get(CONF_PEAK_SOC_MIN, DEFAULT_PEAK_SOC_MIN)),
                    )
                ] = _number_selector(10.0, 95.0, 1.0)
                bat_adv[
                    vol.Required(
                        CONF_PEAK_SOC_ABUNDANT,
                        default=float(
                            current.get(CONF_PEAK_SOC_ABUNDANT, DEFAULT_PEAK_SOC_ABUNDANT)
                        ),
                    )
                ] = _number_selector(20.0, 100.0, 1.0)

            fields[vol.Required("battery_advanced")] = section(
                vol.Schema(bat_adv),
                {"collapsed": True},
            )

        return self.async_show_form(step_id="solar_battery", data_schema=vol.Schema(fields))

    async def async_step_ventilation(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Category 3: Comfort fan, adaptive CO2, duct safety, and damper/fan caps."""
        if user_input is not None:
            return self._save_partial(user_input)

        current = self._current()
        fields: dict[Any, Any] = {
            vol.Required(
                CONF_HAS_FRESH_AIR_INTAKE,
                default=bool(current.get(CONF_HAS_FRESH_AIR_INTAKE, DEFAULT_HAS_FRESH_AIR_INTAKE)),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_ENABLE_COMFORT_FAN,
                default=bool(current.get(CONF_ENABLE_COMFORT_FAN, DEFAULT_ENABLE_COMFORT_FAN)),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_ADAPTIVE_CO2_ENABLED,
                default=bool(current.get(CONF_ADAPTIVE_CO2_ENABLED, DEFAULT_ADAPTIVE_CO2_ENABLED)),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_VENT_MAX_FAN_MODE,
                default=str(current.get(CONF_VENT_MAX_FAN_MODE, DEFAULT_VENT_MAX_FAN_MODE)),
            ): _fan_cap_selector(),
        }

        vent_adv: dict[Any, Any] = {
            vol.Required(
                CONF_MAX_VENT_SUPPLY_TEMP,
                default=float(
                    current.get(CONF_MAX_VENT_SUPPLY_TEMP, DEFAULT_MAX_VENT_SUPPLY_TEMP)
                ),
            ): _number_selector(22.0, 32.0, 0.5),
        }
        if current.get(CONF_OUTDOOR_TEMP_SENSOR) or current.get(CONF_WEATHER_ENTITY):
            vent_adv[
                vol.Required(
                    CONF_ECONOMIZER_DELTA_C,
                    default=float(current.get(CONF_ECONOMIZER_DELTA_C, DEFAULT_ECONOMIZER_DELTA_C)),
                )
            ] = _number_selector(0.5, 6.0, 0.5)
        if current.get(CONF_DAMPER_MAX_ENTITIES) or current.get(CONF_DAMPER_COVER_ENTITIES):
            vent_adv[
                vol.Required(
                    CONF_VENT_DAMPER_MILD_PCT,
                    default=int(
                        current.get(CONF_VENT_DAMPER_MILD_PCT, DEFAULT_VENT_DAMPER_MILD_PCT)
                    ),
                )
            ] = _number_selector(20, 100, 5)
            vent_adv[
                vol.Required(
                    CONF_VENT_DAMPER_WARM_PCT,
                    default=int(
                        current.get(CONF_VENT_DAMPER_WARM_PCT, DEFAULT_VENT_DAMPER_WARM_PCT)
                    ),
                )
            ] = _number_selector(20, 100, 5)

        fields[vol.Required("vent_advanced")] = section(
            vol.Schema(vent_adv),
            {"collapsed": True},
        )
        return self.async_show_form(step_id="ventilation", data_schema=vol.Schema(fields))

    async def async_step_heating_zones(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Category 4: Overnight heating curve, 5 AM warm-up, and living-zone participation."""
        if user_input is not None:
            return self._save_partial(user_input)

        current = self._current()
        fields: dict[Any, Any] = {
            vol.Required(
                CONF_ENABLE_OVERNIGHT_HEATING,
                default=bool(
                    current.get(CONF_ENABLE_OVERNIGHT_HEATING, DEFAULT_ENABLE_OVERNIGHT_HEATING)
                ),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_OVERNIGHT_START,
                default=_time_default(current, CONF_OVERNIGHT_START, DEFAULT_OVERNIGHT_START),
            ): _time_selector(),
            vol.Required(
                CONF_OVERNIGHT_END,
                default=_time_default(current, CONF_OVERNIGHT_END, DEFAULT_OVERNIGHT_END),
            ): _time_selector(),
            vol.Required(
                CONF_OVERNIGHT_USE_STEPPED_CURVE,
                default=bool(
                    current.get(
                        CONF_OVERNIGHT_USE_STEPPED_CURVE, DEFAULT_OVERNIGHT_USE_STEPPED_CURVE
                    )
                ),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_OVERNIGHT_FLAT_TARGET,
                default=float(
                    current.get(CONF_OVERNIGHT_FLAT_TARGET, DEFAULT_OVERNIGHT_FLAT_TARGET)
                ),
            ): _number_selector(16.0, 24.0, 0.5),
        }
        if current.get(CONF_LIVING_ZONES) or current.get(CONF_LIVING_TEMP_SENSORS):
            fields[
                vol.Required(
                    CONF_ENABLE_MORNING_WARMUP,
                    default=bool(
                        current.get(CONF_ENABLE_MORNING_WARMUP, DEFAULT_ENABLE_MORNING_WARMUP)
                    ),
                )
            ] = selector.BooleanSelector()
        if current.get(CONF_LIVING_ZONES):
            fields[
                vol.Required(
                    CONF_LIVING_DAY_BEDROOMS_NIGHT,
                    default=bool(
                        current.get(
                            CONF_LIVING_DAY_BEDROOMS_NIGHT, DEFAULT_LIVING_DAY_BEDROOMS_NIGHT
                        )
                    ),
                )
            ] = selector.BooleanSelector()
            fields[vol.Required("day_night_zone_schedule")] = section(
                vol.Schema(
                    {
                        vol.Required(
                            CONF_DAY_ZONE_START,
                            default=_time_default(
                                current, CONF_DAY_ZONE_START, DEFAULT_DAY_ZONE_START
                            ),
                        ): _time_selector(),
                        vol.Required(
                            CONF_DAY_ZONE_END,
                            default=_time_default(
                                current, CONF_DAY_ZONE_END, DEFAULT_DAY_ZONE_END
                            ),
                        ): _time_selector(),
                    }
                ),
                {"collapsed": True},
            )
            fields[
                vol.Required(
                    CONF_PRECOOL_LIVING_IN_FREE,
                    default=bool(
                        current.get(CONF_PRECOOL_LIVING_IN_FREE, DEFAULT_PRECOOL_LIVING_IN_FREE)
                    ),
                )
            ] = selector.BooleanSelector()
            fields[
                vol.Required(
                    CONF_COOL_LIVING_IN_PEAK,
                    default=bool(current.get(CONF_COOL_LIVING_IN_PEAK, DEFAULT_COOL_LIVING_IN_PEAK)),
                )
            ] = selector.BooleanSelector()

        all_zones = list(current.get(CONF_BEDROOM_ZONES) or []) + list(
            current.get(CONF_LIVING_ZONES) or []
        )
        all_room_sensors = (
            list(current.get(CONF_BEDROOM_TEMP_SENSORS) or [])
            + list(current.get(CONF_LIVING_TEMP_SENSORS) or [])
            + list(current.get(CONF_CO2_SENSORS) or [])
            + list(current.get(CONF_HUMIDITY_SENSORS) or [])
        )
        seasonal_fields: dict[Any, Any] = {}
        if all_zones:
            zone_set = set(all_zones)
            saved_disabled_zones = [
                z for z in (current.get(CONF_DISABLED_ZONES) or []) if z in zone_set
            ]
            seasonal_fields[
                vol.Optional(CONF_DISABLED_ZONES, default=saved_disabled_zones)
            ] = self._configured_multi_selector(all_zones)
        if all_room_sensors:
            sensor_set = set(all_room_sensors)
            saved_disabled_sensors = [
                s for s in (current.get(CONF_DISABLED_SENSORS) or []) if s in sensor_set
            ]
            seasonal_fields[
                vol.Optional(CONF_DISABLED_SENSORS, default=saved_disabled_sensors)
            ] = self._configured_multi_selector(all_room_sensors)
        if seasonal_fields:
            fields[vol.Required("seasonal_exclusions")] = section(
                vol.Schema(seasonal_fields),
                {"collapsed": True},
            )

        return self.async_show_form(step_id="heating_zones", data_schema=vol.Schema(fields))

    async def async_step_sensors(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Category 5: Edit weather, solar, battery, grid, and room/air-quality sensors."""
        single_sensor_keys = (
            CONF_WEATHER_ENTITY,
            CONF_PV_POWER_SENSOR,
            CONF_BATTERY_SOC_SENSOR,
            CONF_GRID_IMPORT_SENSOR,
            CONF_CONSUMED_POWER_SENSOR,
            CONF_FORECAST_MAX_SENSOR,
            CONF_OUTDOOR_TEMP_SENSOR,
            CONF_DUCT_TEMP_SENSOR,
        )
        if user_input is not None:
            flat = flatten_section_input(user_input)
            updated = dict(self._entry.options)
            for key in single_sensor_keys:
                updated[key] = flat.get(key) or None
            for key in (
                CONF_BEDROOM_TEMP_SENSORS,
                CONF_LIVING_TEMP_SENSORS,
                CONF_CO2_SENSORS,
                CONF_HUMIDITY_SENSORS,
            ):
                updated[key] = list(flat.get(key) or [])
            if CONF_GRID_INVERT_SIGN in flat:
                updated[CONF_GRID_INVERT_SIGN] = bool(flat[CONF_GRID_INVERT_SIGN])
            return self.async_create_entry(title="", data=updated)

        current = self._current()
        schema = vol.Schema(
            {
                _opt_entity_key(current, CONF_WEATHER_ENTITY): _entity_selector("weather"),
                _opt_entity_key(current, CONF_PV_POWER_SENSOR): _entity_selector(
                    "sensor", device_class="power"
                ),
                _opt_entity_key(current, CONF_BATTERY_SOC_SENSOR): _entity_selector(
                    "sensor", device_class="battery"
                ),
                vol.Required("grid_meters"): section(
                    vol.Schema(
                        {
                            _opt_entity_key(current, CONF_GRID_IMPORT_SENSOR): _entity_selector(
                                "sensor", device_class="power"
                            ),
                            vol.Optional(
                                CONF_GRID_INVERT_SIGN,
                                default=bool(
                                    current.get(CONF_GRID_INVERT_SIGN, DEFAULT_GRID_INVERT_SIGN)
                                ),
                            ): selector.BooleanSelector(),
                            _opt_entity_key(current, CONF_CONSUMED_POWER_SENSOR): _entity_selector(
                                "sensor", device_class="power"
                            ),
                        }
                    ),
                    {"collapsed": True},
                ),
                vol.Required("room_sensors"): section(
                    vol.Schema(
                        {
                            _opt_entity_key(current, CONF_FORECAST_MAX_SENSOR): _entity_selector(
                                "sensor"
                            ),
                            _opt_entity_key(current, CONF_OUTDOOR_TEMP_SENSOR): _entity_selector(
                                "sensor", device_class="temperature"
                            ),
                            _opt_entity_key(current, CONF_DUCT_TEMP_SENSOR): _entity_selector(
                                "sensor", device_class="temperature"
                            ),
                            _opt_entity_key(
                                current, CONF_BEDROOM_TEMP_SENSORS, multiple=True
                            ): _entity_selector("sensor", multiple=True, device_class="temperature"),
                            _opt_entity_key(
                                current, CONF_LIVING_TEMP_SENSORS, multiple=True
                            ): _entity_selector("sensor", multiple=True, device_class="temperature"),
                            _opt_entity_key(
                                current, CONF_CO2_SENSORS, multiple=True
                            ): _entity_selector(
                                "sensor", multiple=True, device_class="carbon_dioxide"
                            ),
                            _opt_entity_key(
                                current, CONF_HUMIDITY_SENSORS, multiple=True
                            ): _entity_selector("sensor", multiple=True, device_class="humidity"),
                        }
                    ),
                    {"collapsed": True},
                ),
            }
        )
        return self.async_show_form(step_id="sensors", data_schema=schema)

    async def async_step_advanced(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Category 5: Anti-short-cycling timers and high-usage grid protection."""
        if user_input is not None:
            return self._save_partial(user_input)

        current = self._current()
        fields: dict[Any, Any] = {
            vol.Required(
                CONF_MIN_RUN_MINUTES,
                default=int(current.get(CONF_MIN_RUN_MINUTES, DEFAULT_MIN_RUN_MINUTES)),
            ): _number_selector(0, 120, 5),
            vol.Required(
                CONF_MIN_OFF_MINUTES,
                default=int(current.get(CONF_MIN_OFF_MINUTES, DEFAULT_MIN_OFF_MINUTES)),
            ): _number_selector(0, 60, 5),
        }
        if current.get(CONF_GRID_IMPORT_SENSOR) or current.get(CONF_CONSUMED_POWER_SENSOR):
            fields[
                vol.Required(
                    CONF_HIGH_USAGE_LIMIT_KW,
                    default=float(
                        current.get(CONF_HIGH_USAGE_LIMIT_KW, DEFAULT_HIGH_USAGE_LIMIT_KW)
                    ),
                )
            ] = _number_selector(1.0, 20.0, 0.5)

        return self.async_show_form(step_id="advanced", data_schema=vol.Schema(fields))
