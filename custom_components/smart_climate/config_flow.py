"""Multi-step Config flow, Reconfigure flow, and Options flow for Smart Climate Optimizer."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector

from .const import (
    CONF_ADAPTIVE_CO2_ENABLED,
    CONF_BASE_IDEAL_TEMP,
    CONF_BATTERY_CAPACITY_KWH,
    CONF_BATTERY_RESERVE_SOC,
    CONF_BATTERY_SOC_SENSOR,
    CONF_BEDROOM_TEMP_SENSORS,
    CONF_BEDROOM_ZONES,
    CONF_CO2_SENSORS,
    CONF_CONSUMED_POWER_SENSOR,
    CONF_COOL_LIVING_IN_PEAK,
    CONF_DAMPER_COVER_ENTITIES,
    CONF_DAMPER_MAX_ENTITIES,
    CONF_DAMPER_MIN_ENTITIES,
    CONF_DRY_RUN,
    CONF_DUCT_TEMP_SENSOR,
    CONF_ECONOMIZER_DELTA_C,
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
    DEFAULT_COOL_LIVING_IN_PEAK,
    DEFAULT_DRY_RUN,
    DEFAULT_ECONOMIZER_DELTA_C,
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
    DEFAULT_MAX_VENT_SUPPLY_TEMP,
    DEFAULT_MIN_OFF_MINUTES,
    DEFAULT_MIN_RUN_MINUTES,
    DEFAULT_OVERNIGHT_END,
    DEFAULT_OVERNIGHT_FLAT_TARGET,
    DEFAULT_OVERNIGHT_START,
    DEFAULT_OVERNIGHT_USE_STEPPED_CURVE,
    DEFAULT_PEAK_ALLOW_GRID_COOLING,
    DEFAULT_PEAK_END,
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
                selector.SelectOptionDict(value="low", label="Low (quietest / lowest static pressure)"),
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
    """Create a voluptuous Optional key that preserves previous defaults without breaking empty values."""
    existing = data.get(key)
    if multiple:
        return vol.Optional(key, default=existing if isinstance(existing, list) else [])
    if existing:
        return vol.Optional(key, description={"suggested_value": existing})
    return vol.Optional(key)


class SmartClimateConfigFlow(ConfigFlow, domain=DOMAIN):
    """Hardware-agnostic multi-step UI setup & reconfigure flow for Smart Climate Optimizer."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._reconfigure_entry: ConfigEntry | None = None

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Allow users to swap inverters, HVAC entities, or sensors without deleting the entry."""
        self._reconfigure_entry = self._get_reconfigure_entry()
        self._data = {**self._reconfigure_entry.data, **self._reconfigure_entry.options}
        return await self.async_step_user(user_input)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Step 1: Choose HVAC architecture and high-level features."""
        if user_input is not None:
            self._data.update(user_input)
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
                                label="Ducted HVAC with Zone Controllers (iZone, AirTouch, MyAir)",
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
                vol.Required(
                    CONF_HAS_FRESH_AIR_INTAKE,
                    default=bool(
                        self._data.get(CONF_HAS_FRESH_AIR_INTAKE, DEFAULT_HAS_FRESH_AIR_INTAKE)
                    ),
                ): selector.BooleanSelector(),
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
                vol.Required(
                    CONF_DRY_RUN,
                    default=bool(self._data.get(CONF_DRY_RUN, DEFAULT_DRY_RUN)),
                ): selector.BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_hvac(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Step 2: Pick HVAC entities tailored to the chosen architecture."""
        topology = self._data.get(CONF_HVAC_TOPOLOGY, DEFAULT_HVAC_TOPOLOGY)
        errors: dict[str, str] = {}

        if user_input is not None:
            if topology == HvacTopology.MULTI_SPLIT.value and not (
                user_input.get(CONF_BEDROOM_ZONES) or user_input.get(CONF_LIVING_ZONES)
            ):
                errors["base"] = "no_climate_units"
            else:
                # Clear fields not relevant to the selected topology on reconfigure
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
                self._data.update(user_input)
                return await self.async_step_energy()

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
            fields[_opt_entity_key(self._data, CONF_DAMPER_MAX_ENTITIES, multiple=True)] = (
                _entity_selector("number", multiple=True)
            )
            fields[_opt_entity_key(self._data, CONF_DAMPER_MIN_ENTITIES, multiple=True)] = (
                _entity_selector("number", multiple=True)
            )
            fields[_opt_entity_key(self._data, CONF_DAMPER_COVER_ENTITIES, multiple=True)] = (
                _entity_selector("cover", multiple=True)
            )

        return self.async_show_form(
            step_id="hvac",
            data_schema=vol.Schema(fields),
            errors=errors,
        )

    async def async_step_energy(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Step 3: Optional Solar PV, Battery SOC, Grid Import (W or kW), and Consumption sensors."""
        if user_input is not None:
            for key in (
                CONF_PV_POWER_SENSOR,
                CONF_BATTERY_SOC_SENSOR,
                CONF_BATTERY_CAPACITY_KWH,
                CONF_GRID_IMPORT_SENSOR,
                CONF_CONSUMED_POWER_SENSOR,
            ):
                self._data.pop(key, None)
            self._data.update(user_input)
            return await self.async_step_environment()

        cap_default = self._data.get(CONF_BATTERY_CAPACITY_KWH)
        cap_key = (
            vol.Optional(CONF_BATTERY_CAPACITY_KWH, description={"suggested_value": cap_default})
            if cap_default
            else vol.Optional(CONF_BATTERY_CAPACITY_KWH)
        )

        schema = vol.Schema(
            {
                _opt_entity_key(self._data, CONF_PV_POWER_SENSOR): _entity_selector(
                    "sensor", device_class="power"
                ),
                _opt_entity_key(self._data, CONF_BATTERY_SOC_SENSOR): _entity_selector(
                    "sensor", device_class="battery"
                ),
                cap_key: _number_selector(0.0, 200.0, 0.5),
                _opt_entity_key(self._data, CONF_GRID_IMPORT_SENSOR): _entity_selector(
                    "sensor", device_class="power"
                ),
                vol.Optional(
                    CONF_GRID_INVERT_SIGN,
                    default=bool(self._data.get(CONF_GRID_INVERT_SIGN, DEFAULT_GRID_INVERT_SIGN)),
                ): selector.BooleanSelector(),
                _opt_entity_key(self._data, CONF_CONSUMED_POWER_SENSOR): _entity_selector(
                    "sensor", device_class="power"
                ),
            }
        )
        return self.async_show_form(step_id="energy", data_schema=schema)

    async def async_step_environment(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 4: Optional Weather, Outdoor temp, Room temp, CO2, and Humidity sensors."""
        if user_input is not None:
            for key in (
                CONF_WEATHER_ENTITY,
                CONF_FORECAST_MAX_SENSOR,
                CONF_OUTDOOR_TEMP_SENSOR,
                CONF_DUCT_TEMP_SENSOR,
            ):
                self._data.pop(key, None)
            self._data.update(user_input)
            return await self.async_step_schedule()

        schema = vol.Schema(
            {
                _opt_entity_key(self._data, CONF_WEATHER_ENTITY): _entity_selector("weather"),
                _opt_entity_key(self._data, CONF_FORECAST_MAX_SENSOR): _entity_selector("sensor"),
                _opt_entity_key(self._data, CONF_OUTDOOR_TEMP_SENSOR): _entity_selector(
                    "sensor", device_class="temperature"
                ),
                _opt_entity_key(self._data, CONF_DUCT_TEMP_SENSOR): _entity_selector(
                    "sensor", device_class="temperature"
                ),
                _opt_entity_key(self._data, CONF_BEDROOM_TEMP_SENSORS, multiple=True): (
                    _entity_selector("sensor", multiple=True, device_class="temperature")
                ),
                _opt_entity_key(self._data, CONF_LIVING_TEMP_SENSORS, multiple=True): (
                    _entity_selector("sensor", multiple=True, device_class="temperature")
                ),
                _opt_entity_key(self._data, CONF_CO2_SENSORS, multiple=True): _entity_selector(
                    "sensor", multiple=True, device_class="carbon_dioxide"
                ),
                _opt_entity_key(self._data, CONF_HUMIDITY_SENSORS, multiple=True): (
                    _entity_selector("sensor", multiple=True, device_class="humidity")
                ),
            }
        )
        return self.async_show_form(step_id="environment", data_schema=schema)

    async def async_step_schedule(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Step 5: Dynamic windows and targets showing only options relevant to configured sensors."""
        if user_input is not None:
            self._data.update(user_input)
            if self._reconfigure_entry is not None:
                return self.async_update_reload_and_abort(
                    self._reconfigure_entry,
                    data=self._data,
                    options={},
                )
            return self.async_create_entry(title=NAME, data=self._data)

        fields: dict[Any, Any] = {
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
        }

        if self._data.get(CONF_ENABLE_FREE_PERIOD, DEFAULT_ENABLE_FREE_PERIOD):
            fields[
                vol.Required(
                    CONF_FREE_PERIOD_START,
                    default=_time_default(
                        self._data, CONF_FREE_PERIOD_START, DEFAULT_FREE_PERIOD_START
                    ),
                )
            ] = _time_selector()
            fields[
                vol.Required(
                    CONF_FREE_PERIOD_END,
                    default=_time_default(
                        self._data, CONF_FREE_PERIOD_END, DEFAULT_FREE_PERIOD_END
                    ),
                )
            ] = _time_selector()
            fields[
                vol.Required(
                    CONF_FREE_COOL_TARGET,
                    default=float(self._data.get(CONF_FREE_COOL_TARGET, DEFAULT_FREE_COOL_TARGET)),
                )
            ] = _number_selector(16.0, 25.0, 0.5)
            fields[
                vol.Required(
                    CONF_FREE_HEAT_TARGET,
                    default=float(self._data.get(CONF_FREE_HEAT_TARGET, DEFAULT_FREE_HEAT_TARGET)),
                )
            ] = _number_selector(18.0, 26.0, 0.5)
            if self._data.get(CONF_BATTERY_SOC_SENSOR):
                fields[
                    vol.Required(
                        CONF_FREE_EARLY_START_MINUTES,
                        default=int(
                            self._data.get(
                                CONF_FREE_EARLY_START_MINUTES, DEFAULT_FREE_EARLY_START_MINUTES
                            )
                        ),
                    )
                ] = _number_selector(0, 180, 15)
                fields[
                    vol.Required(
                        CONF_FREE_EARLY_MIN_SOC,
                        default=float(
                            self._data.get(CONF_FREE_EARLY_MIN_SOC, DEFAULT_FREE_EARLY_MIN_SOC)
                        ),
                    )
                ] = _number_selector(10.0, 95.0, 5.0)
                fields[
                    vol.Required(
                        CONF_FREE_EARLY_MIN_USABLE_KWH,
                        default=float(
                            self._data.get(
                                CONF_FREE_EARLY_MIN_USABLE_KWH, DEFAULT_FREE_EARLY_MIN_USABLE_KWH
                            )
                        ),
                    )
                ] = _number_selector(0.0, 50.0, 0.5)

        if self._data.get(CONF_ENABLE_OVERNIGHT_HEATING, DEFAULT_ENABLE_OVERNIGHT_HEATING):
            fields[
                vol.Required(
                    CONF_OVERNIGHT_START,
                    default=_time_default(
                        self._data, CONF_OVERNIGHT_START, DEFAULT_OVERNIGHT_START
                    ),
                )
            ] = _time_selector()
            fields[
                vol.Required(
                    CONF_OVERNIGHT_END,
                    default=_time_default(self._data, CONF_OVERNIGHT_END, DEFAULT_OVERNIGHT_END),
                )
            ] = _time_selector()
            fields[
                vol.Required(
                    CONF_OVERNIGHT_USE_STEPPED_CURVE,
                    default=bool(
                        self._data.get(
                            CONF_OVERNIGHT_USE_STEPPED_CURVE, DEFAULT_OVERNIGHT_USE_STEPPED_CURVE
                        )
                    ),
                )
            ] = selector.BooleanSelector()
            fields[
                vol.Required(
                    CONF_OVERNIGHT_FLAT_TARGET,
                    default=float(
                        self._data.get(CONF_OVERNIGHT_FLAT_TARGET, DEFAULT_OVERNIGHT_FLAT_TARGET)
                    ),
                )
            ] = _number_selector(16.0, 24.0, 0.5)
            if self._data.get(CONF_LIVING_ZONES) or self._data.get(CONF_LIVING_TEMP_SENSORS):
                fields[
                    vol.Required(
                        CONF_ENABLE_MORNING_WARMUP,
                        default=bool(
                            self._data.get(
                                CONF_ENABLE_MORNING_WARMUP, DEFAULT_ENABLE_MORNING_WARMUP
                            )
                        ),
                    )
                ] = selector.BooleanSelector()

        if self._data.get(CONF_PV_POWER_SENSOR):
            is_solar_only = not bool(self._data.get(CONF_BATTERY_SOC_SENSOR))
            fields[
                vol.Required(
                    CONF_PV_SURPLUS_KW,
                    default=float(self._data.get(CONF_PV_SURPLUS_KW, DEFAULT_PV_SURPLUS_KW)),
                )
            ] = _number_selector(0.5, 20.0, 0.5)
            fields[
                vol.Required(
                    CONF_ENABLE_SOLAR_BANKING,
                    default=bool(self._data.get(CONF_ENABLE_SOLAR_BANKING, is_solar_only)),
                )
            ] = selector.BooleanSelector()
            fields[
                vol.Required(
                    CONF_SOLAR_BANKING_LEAD_MINUTES,
                    default=int(
                        self._data.get(
                            CONF_SOLAR_BANKING_LEAD_MINUTES, DEFAULT_SOLAR_BANKING_LEAD_MINUTES
                        )
                    ),
                )
            ] = _number_selector(30, 360, 30)
            if not self._data.get(CONF_ENABLE_FREE_PERIOD, DEFAULT_ENABLE_FREE_PERIOD):
                fields[
                    vol.Required(
                        CONF_FREE_COOL_TARGET,
                        default=float(
                            self._data.get(CONF_FREE_COOL_TARGET, DEFAULT_FREE_COOL_TARGET)
                        ),
                    )
                ] = _number_selector(16.0, 25.0, 0.5)
                fields[
                    vol.Required(
                        CONF_FREE_HEAT_TARGET,
                        default=float(
                            self._data.get(CONF_FREE_HEAT_TARGET, DEFAULT_FREE_HEAT_TARGET)
                        ),
                    )
                ] = _number_selector(18.0, 26.0, 0.5)

        if self._data.get(CONF_BATTERY_SOC_SENSOR):
            cap_val = self._data.get(CONF_BATTERY_CAPACITY_KWH)
            has_cap = cap_val is not None and float(cap_val) > 0.0
            if has_cap:
                topology = self._data.get(CONF_HVAC_TOPOLOGY, DEFAULT_HVAC_TOPOLOGY)
                default_hvac_kw = {
                    HvacTopology.DUCTED_ZONES.value: DEFAULT_HVAC_POWER_KW_DUCTED,
                    HvacTopology.SINGLE_ZONE.value: DEFAULT_HVAC_POWER_KW_SINGLE,
                    HvacTopology.MULTI_SPLIT.value: DEFAULT_HVAC_POWER_KW_MULTI,
                }.get(topology, DEFAULT_HVAC_POWER_KW_DUCTED)
                fields[
                    vol.Required(
                        CONF_BATTERY_RESERVE_SOC,
                        default=float(
                            self._data.get(CONF_BATTERY_RESERVE_SOC, DEFAULT_BATTERY_RESERVE_SOC)
                        ),
                    )
                ] = _number_selector(0.0, 50.0, 1.0)
                fields[
                    vol.Required(
                        CONF_HVAC_POWER_KW,
                        default=float(self._data.get(CONF_HVAC_POWER_KW, default_hvac_kw)),
                    )
                ] = _number_selector(0.3, 15.0, 0.1)
                fields[
                    vol.Required(
                        CONF_PROJECTED_SOC_MIN,
                        default=float(
                            self._data.get(CONF_PROJECTED_SOC_MIN, DEFAULT_PROJECTED_SOC_MIN)
                        ),
                    )
                ] = _number_selector(10.0, 80.0, 1.0)
                fields[
                    vol.Required(
                        CONF_PROJECTED_SOC_ABUNDANT,
                        default=float(
                            self._data.get(
                                CONF_PROJECTED_SOC_ABUNDANT, DEFAULT_PROJECTED_SOC_ABUNDANT
                            )
                        ),
                    )
                ] = _number_selector(20.0, 95.0, 1.0)
            else:
                fields[
                    vol.Required(
                        CONF_PEAK_SOC_MIN,
                        default=float(self._data.get(CONF_PEAK_SOC_MIN, DEFAULT_PEAK_SOC_MIN)),
                    )
                ] = _number_selector(10.0, 95.0, 1.0)
                fields[
                    vol.Required(
                        CONF_PEAK_SOC_ABUNDANT,
                        default=float(
                            self._data.get(CONF_PEAK_SOC_ABUNDANT, DEFAULT_PEAK_SOC_ABUNDANT)
                        ),
                    )
                ] = _number_selector(20.0, 100.0, 1.0)
        else:
            fields[
                vol.Required(
                    CONF_PEAK_ALLOW_GRID_COOLING,
                    default=bool(
                        self._data.get(
                            CONF_PEAK_ALLOW_GRID_COOLING, DEFAULT_PEAK_ALLOW_GRID_COOLING
                        )
                    ),
                )
            ] = selector.BooleanSelector()

        if self._data.get(CONF_CO2_SENSORS):
            fields[
                vol.Required(
                    CONF_TARGET_CO2_PPM,
                    default=float(self._data.get(CONF_TARGET_CO2_PPM, DEFAULT_TARGET_CO2_PPM)),
                )
            ] = _number_selector(450.0, 1500.0, 25.0)

        if self._data.get(CONF_OUTDOOR_TEMP_SENSOR) or self._data.get(CONF_WEATHER_ENTITY):
            fields[
                vol.Required(
                    CONF_ECONOMIZER_DELTA_C,
                    default=float(
                        self._data.get(CONF_ECONOMIZER_DELTA_C, DEFAULT_ECONOMIZER_DELTA_C)
                    ),
                )
            ] = _number_selector(0.5, 6.0, 0.5)

        if self._data.get(CONF_DAMPER_MAX_ENTITIES) or self._data.get(CONF_DAMPER_COVER_ENTITIES):
            fields[
                vol.Required(
                    CONF_VENT_DAMPER_MILD_PCT,
                    default=int(
                        self._data.get(CONF_VENT_DAMPER_MILD_PCT, DEFAULT_VENT_DAMPER_MILD_PCT)
                    ),
                )
            ] = _number_selector(20, 100, 5)
            fields[
                vol.Required(
                    CONF_VENT_DAMPER_WARM_PCT,
                    default=int(
                        self._data.get(CONF_VENT_DAMPER_WARM_PCT, DEFAULT_VENT_DAMPER_WARM_PCT)
                    ),
                )
            ] = _number_selector(20, 100, 5)

        fields[
            vol.Required(
                CONF_VENT_MAX_FAN_MODE,
                default=str(self._data.get(CONF_VENT_MAX_FAN_MODE, DEFAULT_VENT_MAX_FAN_MODE)),
            )
        ] = _fan_cap_selector()
        fields[
            vol.Required(
                CONF_MIN_RUN_MINUTES,
                default=int(self._data.get(CONF_MIN_RUN_MINUTES, DEFAULT_MIN_RUN_MINUTES)),
            )
        ] = _number_selector(0, 120, 5)
        fields[
            vol.Required(
                CONF_MIN_OFF_MINUTES,
                default=int(self._data.get(CONF_MIN_OFF_MINUTES, DEFAULT_MIN_OFF_MINUTES)),
            )
        ] = _number_selector(0, 60, 5)

        return self.async_show_form(step_id="schedule", data_schema=vol.Schema(fields))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow handler."""
        return SmartClimateOptionsFlow(config_entry)


class SmartClimateOptionsFlow(OptionsFlow):
    """Allow reconfiguring schedules, feature toggles, and thresholds from HA UI."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        self._entry = config_entry

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        current = {**self._entry.data, **self._entry.options}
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
                CONF_MAX_VENT_SUPPLY_TEMP,
                default=float(
                    current.get(CONF_MAX_VENT_SUPPLY_TEMP, DEFAULT_MAX_VENT_SUPPLY_TEMP)
                ),
            ): _number_selector(22.0, 32.0, 0.5),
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
            **(
                {
                    vol.Required(
                        CONF_FREE_EARLY_START_MINUTES,
                        default=int(
                            current.get(
                                CONF_FREE_EARLY_START_MINUTES, DEFAULT_FREE_EARLY_START_MINUTES
                            )
                        ),
                    ): _number_selector(0, 180, 15),
                    vol.Required(
                        CONF_FREE_EARLY_MIN_SOC,
                        default=float(
                            current.get(CONF_FREE_EARLY_MIN_SOC, DEFAULT_FREE_EARLY_MIN_SOC)
                        ),
                    ): _number_selector(10.0, 95.0, 5.0),
                    vol.Required(
                        CONF_FREE_EARLY_MIN_USABLE_KWH,
                        default=float(
                            current.get(
                                CONF_FREE_EARLY_MIN_USABLE_KWH, DEFAULT_FREE_EARLY_MIN_USABLE_KWH
                            )
                        ),
                    ): _number_selector(0.0, 50.0, 0.5),
                }
                if current.get(CONF_BATTERY_SOC_SENSOR)
                else {}
            ),
            vol.Required(
                CONF_PEAK_START,
                default=_time_default(current, CONF_PEAK_START, DEFAULT_PEAK_START),
            ): _time_selector(),
            vol.Required(
                CONF_PEAK_END,
                default=_time_default(current, CONF_PEAK_END, DEFAULT_PEAK_END),
            ): _time_selector(),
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

        if current.get(CONF_GRID_IMPORT_SENSOR) or current.get(CONF_CONSUMED_POWER_SENSOR):
            fields[
                vol.Required(
                    CONF_HIGH_USAGE_LIMIT_KW,
                    default=float(
                        current.get(CONF_HIGH_USAGE_LIMIT_KW, DEFAULT_HIGH_USAGE_LIMIT_KW)
                    ),
                )
            ] = _number_selector(1.0, 20.0, 0.5)

        if current.get(CONF_PV_POWER_SENSOR):
            is_solar_only = not bool(current.get(CONF_BATTERY_SOC_SENSOR))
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
            fields[
                vol.Required(
                    CONF_SOLAR_BANKING_LEAD_MINUTES,
                    default=int(
                        current.get(
                            CONF_SOLAR_BANKING_LEAD_MINUTES, DEFAULT_SOLAR_BANKING_LEAD_MINUTES
                        )
                    ),
                )
            ] = _number_selector(30, 360, 30)

        if current.get(CONF_BATTERY_SOC_SENSOR):
            existing_cap = current.get(CONF_BATTERY_CAPACITY_KWH)
            fields[
                vol.Optional(
                    CONF_BATTERY_CAPACITY_KWH,
                    default=float(existing_cap) if existing_cap is not None else 0.0,
                )
            ] = _number_selector(0.0, 200.0, 0.5)
            if existing_cap is not None and float(existing_cap) > 0.0:
                topology = current.get(CONF_HVAC_TOPOLOGY, DEFAULT_HVAC_TOPOLOGY)
                default_hvac_kw = {
                    HvacTopology.DUCTED_ZONES.value: DEFAULT_HVAC_POWER_KW_DUCTED,
                    HvacTopology.SINGLE_ZONE.value: DEFAULT_HVAC_POWER_KW_SINGLE,
                    HvacTopology.MULTI_SPLIT.value: DEFAULT_HVAC_POWER_KW_MULTI,
                }.get(topology, DEFAULT_HVAC_POWER_KW_DUCTED)
                fields[
                    vol.Required(
                        CONF_BATTERY_RESERVE_SOC,
                        default=float(
                            current.get(CONF_BATTERY_RESERVE_SOC, DEFAULT_BATTERY_RESERVE_SOC)
                        ),
                    )
                ] = _number_selector(0.0, 50.0, 1.0)
                fields[
                    vol.Required(
                        CONF_HVAC_POWER_KW,
                        default=float(current.get(CONF_HVAC_POWER_KW, default_hvac_kw)),
                    )
                ] = _number_selector(0.3, 15.0, 0.1)
                fields[
                    vol.Required(
                        CONF_PROJECTED_SOC_MIN,
                        default=float(
                            current.get(CONF_PROJECTED_SOC_MIN, DEFAULT_PROJECTED_SOC_MIN)
                        ),
                    )
                ] = _number_selector(10.0, 80.0, 1.0)
                fields[
                    vol.Required(
                        CONF_PROJECTED_SOC_ABUNDANT,
                        default=float(
                            current.get(CONF_PROJECTED_SOC_ABUNDANT, DEFAULT_PROJECTED_SOC_ABUNDANT)
                        ),
                    )
                ] = _number_selector(20.0, 95.0, 1.0)
            else:
                fields[
                    vol.Required(
                        CONF_PEAK_SOC_MIN,
                        default=float(current.get(CONF_PEAK_SOC_MIN, DEFAULT_PEAK_SOC_MIN)),
                    )
                ] = _number_selector(10.0, 95.0, 1.0)
                fields[
                    vol.Required(
                        CONF_PEAK_SOC_ABUNDANT,
                        default=float(
                            current.get(CONF_PEAK_SOC_ABUNDANT, DEFAULT_PEAK_SOC_ABUNDANT)
                        ),
                    )
                ] = _number_selector(20.0, 100.0, 1.0)
        else:
            fields[
                vol.Required(
                    CONF_PEAK_ALLOW_GRID_COOLING,
                    default=bool(
                        current.get(CONF_PEAK_ALLOW_GRID_COOLING, DEFAULT_PEAK_ALLOW_GRID_COOLING)
                    ),
                )
            ] = selector.BooleanSelector()

        if current.get(CONF_OUTDOOR_TEMP_SENSOR) or current.get(CONF_WEATHER_ENTITY):
            fields[
                vol.Required(
                    CONF_ECONOMIZER_DELTA_C,
                    default=float(current.get(CONF_ECONOMIZER_DELTA_C, DEFAULT_ECONOMIZER_DELTA_C)),
                )
            ] = _number_selector(0.5, 6.0, 0.5)

        if current.get(CONF_DAMPER_MAX_ENTITIES) or current.get(CONF_DAMPER_COVER_ENTITIES):
            fields[
                vol.Required(
                    CONF_VENT_DAMPER_MILD_PCT,
                    default=int(
                        current.get(CONF_VENT_DAMPER_MILD_PCT, DEFAULT_VENT_DAMPER_MILD_PCT)
                    ),
                )
            ] = _number_selector(20, 100, 5)
            fields[
                vol.Required(
                    CONF_VENT_DAMPER_WARM_PCT,
                    default=int(
                        current.get(CONF_VENT_DAMPER_WARM_PCT, DEFAULT_VENT_DAMPER_WARM_PCT)
                    ),
                )
            ] = _number_selector(20, 100, 5)

        fields[
            vol.Required(
                CONF_VENT_MAX_FAN_MODE,
                default=str(current.get(CONF_VENT_MAX_FAN_MODE, DEFAULT_VENT_MAX_FAN_MODE)),
            )
        ] = _fan_cap_selector()
        fields[
            vol.Required(
                CONF_MIN_RUN_MINUTES,
                default=int(current.get(CONF_MIN_RUN_MINUTES, DEFAULT_MIN_RUN_MINUTES)),
            )
        ] = _number_selector(0, 120, 5)
        fields[
            vol.Required(
                CONF_MIN_OFF_MINUTES,
                default=int(current.get(CONF_MIN_OFF_MINUTES, DEFAULT_MIN_OFF_MINUTES)),
            )
        ] = _number_selector(0, 60, 5)

        return self.async_show_form(step_id="init", data_schema=vol.Schema(fields))
