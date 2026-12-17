"""DataUpdateCoordinator, unit normalization, weather forecast fetching, and safe HVAC dispatch."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
import math
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_ADAPTIVE_CO2_ENABLED,
    CONF_AUTOMATION_ENABLED,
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
    CONF_COLD_ALERT_TEMP,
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
    CONF_ECONOMIZER_TRIGGER_TEMP,
    CONF_ENABLE_CHEAP_OVERNIGHT,
    CONF_ENABLE_COMFORT_FAN,
    CONF_ENABLE_FREE_PERIOD,
    CONF_ENABLE_MORNING_WARMUP,
    CONF_ENABLE_OVERNIGHT_HEATING,
    CONF_ENABLE_SOLAR_BANKING,
    CONF_FORECAST_MAX_SENSOR,
    CONF_FREE_COOL_FORECAST_THRESHOLD,
    CONF_FREE_COOL_TARGET,
    CONF_FREE_EARLY_MIN_SOC,
    CONF_FREE_EARLY_MIN_USABLE_KWH,
    CONF_FREE_EARLY_START_MINUTES,
    CONF_FREE_HEAT_FORECAST_THRESHOLD,
    CONF_FREE_HEAT_TARGET,
    CONF_FREE_PERIOD_END,
    CONF_FREE_PERIOD_START,
    CONF_GRID_IMPORT_SENSOR,
    CONF_GRID_INVERT_SIGN,
    CONF_HAS_FRESH_AIR_INTAKE,
    CONF_HIGH_USAGE_DURATION_MIN,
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
    CONF_MIN_VENT_TEMP_DAY,
    CONF_MIN_VENT_TEMP_NIGHT,
    CONF_MORNING_WARMUP_END,
    CONF_MORNING_WARMUP_START,
    CONF_MORNING_WARMUP_TARGET,
    CONF_MORNING_WARMUP_TRIGGER,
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
    CONF_PV_SURPLUS_EXIT_KW,
    CONF_PV_SURPLUS_KW,
    CONF_SOLAR_BANKING_LEAD_MINUTES,
    CONF_TARGET_CO2_PPM,
    CONF_TARGET_HUMIDITY_HOT,
    CONF_TARGET_HUMIDITY_MILD,
    CONF_TEMP_HYSTERESIS,
    CONF_VENT_DAMPER_MILD_PCT,
    CONF_VENT_DAMPER_WARM_PCT,
    CONF_VENT_MAX_FAN_MODE,
    CONF_WEATHER_ENTITY,
    CONF_ZONE_ACTIVE_HVAC_MODE,
    DEFAULT_ADAPTIVE_CO2_ENABLED,
    DEFAULT_AUTOMATION_ENABLED,
    DEFAULT_BASE_IDEAL_TEMP,
    DEFAULT_BATTERY_RESERVE_SOC,
    DEFAULT_CHEAP_OVERNIGHT_COOL_TARGET,
    DEFAULT_CHEAP_OVERNIGHT_END,
    DEFAULT_CHEAP_OVERNIGHT_HEAT_TARGET,
    DEFAULT_CHEAP_OVERNIGHT_INCLUDE_LIVING,
    DEFAULT_CHEAP_OVERNIGHT_START,
    DEFAULT_COLD_ALERT_TEMP,
    DEFAULT_COOL_LIVING_IN_PEAK,
    DEFAULT_DAY_ZONE_END,
    DEFAULT_DAY_ZONE_START,
    DEFAULT_DRY_RUN,
    DEFAULT_ECONOMIZER_DELTA_C,
    DEFAULT_ECONOMIZER_TRIGGER_TEMP,
    DEFAULT_ENABLE_CHEAP_OVERNIGHT,
    DEFAULT_ENABLE_COMFORT_FAN,
    DEFAULT_ENABLE_FREE_PERIOD,
    DEFAULT_ENABLE_MORNING_WARMUP,
    DEFAULT_ENABLE_OVERNIGHT_HEATING,
    DEFAULT_FREE_COOL_FORECAST_THRESHOLD,
    DEFAULT_FREE_COOL_TARGET,
    DEFAULT_FREE_EARLY_MIN_SOC,
    DEFAULT_FREE_EARLY_MIN_USABLE_KWH,
    DEFAULT_FREE_EARLY_START_MINUTES,
    DEFAULT_FREE_HEAT_FORECAST_THRESHOLD,
    DEFAULT_FREE_HEAT_TARGET,
    DEFAULT_FREE_PERIOD_END,
    DEFAULT_FREE_PERIOD_START,
    DEFAULT_GRID_INVERT_SIGN,
    DEFAULT_HAS_FRESH_AIR_INTAKE,
    DEFAULT_HIGH_USAGE_DURATION_MIN,
    DEFAULT_HIGH_USAGE_LIMIT_KW,
    DEFAULT_HVAC_POWER_KW_DUCTED,
    DEFAULT_HVAC_POWER_KW_MULTI,
    DEFAULT_HVAC_POWER_KW_SINGLE,
    DEFAULT_HVAC_TOPOLOGY,
    DEFAULT_LIVING_DAY_BEDROOMS_NIGHT,
    DEFAULT_MAX_VENT_SUPPLY_TEMP,
    DEFAULT_MIN_OFF_MINUTES,
    DEFAULT_MIN_RUN_MINUTES,
    DEFAULT_MIN_VENT_TEMP_DAY,
    DEFAULT_MIN_VENT_TEMP_NIGHT,
    DEFAULT_MORNING_WARMUP_END,
    DEFAULT_MORNING_WARMUP_START,
    DEFAULT_MORNING_WARMUP_TARGET,
    DEFAULT_MORNING_WARMUP_TRIGGER,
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
    DEFAULT_PV_SURPLUS_EXIT_KW,
    DEFAULT_PV_SURPLUS_KW,
    DEFAULT_SCAN_INTERVAL_SECONDS,
    DEFAULT_SOLAR_BANKING_LEAD_MINUTES,
    DEFAULT_TARGET_CO2_PPM,
    DEFAULT_TARGET_HUMIDITY_HOT,
    DEFAULT_TARGET_HUMIDITY_MILD,
    DEFAULT_TEMP_HYSTERESIS,
    DEFAULT_VENT_DAMPER_MILD_PCT,
    DEFAULT_VENT_DAMPER_WARM_PCT,
    DEFAULT_VENT_MAX_FAN_MODE,
    DEFAULT_ZONE_ACTIVE_HVAC_MODE,
    DOMAIN,
    HvacTopology,
    StrategyMode,
    WEATHER_FORECAST_CACHE_MINUTES,
)
from .engine import SmartClimateEngine
from .models import ClimateConfig, ClimateDecision, ClimateSnapshot, ZoneReading, parse_hhmm

_LOGGER = logging.getLogger(__name__)
STORAGE_VERSION = 1

_FAN_ALIASES: dict[str, tuple[str, ...]] = {
    "low": ("low", "quiet", "silent", "1"),
    "medium": ("medium", "med", "mid", "middle", "2"),
    "high": ("high", "max", "strong", "3"),
    "auto": ("auto", "automatic"),
}


def _enum_str(value: Any) -> str:
    """Convert StrEnum, Enum, or string cleanly to its string value."""
    return str(value.value) if hasattr(value, "value") else str(value)


def _to_float(value: Any) -> float | None:
    """Safely parse a sensor state or attribute to float."""
    if value is None or value in (STATE_UNKNOWN, STATE_UNAVAILABLE, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _is_fahrenheit(unit: str | None) -> bool:
    return bool(unit and "f" in str(unit).lower())


def _to_celsius(value: float, unit: str | None) -> float:
    if _is_fahrenheit(unit):
        return round((value - 32.0) * 5.0 / 9.0, 2)
    return value


def _from_celsius(value_c: float, unit: str | None) -> float:
    if _is_fahrenheit(unit):
        return round(value_c * 9.0 / 5.0 + 32.0, 1)
    return round(value_c, 1)


def _snap_target_temp(
    value_c: float,
    unit: str | None,
    step: float | None = None,
    min_temp: float | None = None,
    max_temp: float | None = None,
) -> float:
    """Convert target °C to the entity's unit and snap to its target_temp_step & min/max bounds."""
    val = _from_celsius(value_c, unit)
    if step is not None and step > 0:
        val = math.floor(val / step + 0.5) * step
        val = round(val, 0 if step >= 1.0 and float(step).is_integer() else 1)
    if min_temp is not None:
        val = max(min_temp, val)
    if max_temp is not None:
        val = min(max_temp, val)
    return val


def _normalize_power_kw(value: float, unit: str | None) -> float:
    """Normalize W / kW / MW power readings into kW."""
    if not unit:
        return value
    u = str(unit).strip().lower()
    if u == "w":
        return value / 1000.0
    if u == "mw":
        return value * 1000.0
    return value


def _map_hvac_mode(desired: str, supported: tuple[str, ...]) -> str | None:
    """Map desired HVAC mode to a mode supported by the target climate entity."""
    if not supported or desired in supported:
        return desired
    if desired == "dry":
        if "fan_only" in supported:
            return "fan_only"
        if "cool" in supported:
            return "cool"
    if desired == "heat_cool" and "auto" in supported:
        return "auto"
    if desired == "fan_only":
        return None
    return None


def _map_fan_mode(desired: str | None, supported: tuple[str, ...]) -> str | None:
    """Map desired fan speed to the target entity's supported fan_modes (case-insensitive)."""
    if not desired:
        return None
    if not supported:
        return desired
    lower_map = {m.lower(): m for m in supported}
    if desired.lower() in lower_map:
        return lower_map[desired.lower()]
    for alias in _FAN_ALIASES.get(desired.lower(), ()):
        if alias in lower_map:
            return lower_map[alias]
    return None


class SmartClimateCoordinator(DataUpdateCoordinator[ClimateDecision]):
    """Coordinator collecting normalized HA states, running SmartClimateEngine, and dispatching commands."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL_SECONDS),
        )
        self.entry = entry
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self.runtime_overrides: dict[str, float] = {}
        self._override_baselines: dict[str, Any] = {}
        self.last_actions: list[str] = []
        self._cached_forecast_max_c: float | None = None
        self._forecast_fetched_at: datetime | None = None

        merged = self._merged_config()
        self.automation_enabled: bool = bool(
            merged.get(CONF_AUTOMATION_ENABLED, DEFAULT_AUTOMATION_ENABLED)
        )
        self.dry_run: bool = bool(merged.get(CONF_DRY_RUN, DEFAULT_DRY_RUN))
        self.engine = SmartClimateEngine(self._build_engine_config())

    async def async_load_persisted_state(self) -> None:
        """Restore switch states and live slider overrides across restarts & reloads."""
        stored = await self._store.async_load()
        if not isinstance(stored, dict):
            return
        if "dry_run" in stored:
            self.dry_run = bool(stored["dry_run"])
        if "automation_enabled" in stored:
            self.automation_enabled = bool(stored["automation_enabled"])
        overrides = stored.get("runtime_overrides")
        baselines = stored.get("override_baselines")
        if not isinstance(baselines, dict):
            baselines = {}
        if isinstance(overrides, dict):
            base_cfg = {**self.entry.data, **self.entry.options}
            restored: dict[str, float] = {}
            restored_baselines: dict[str, Any] = {}
            for k, v in overrides.items():
                key_s = str(k)
                parsed = _to_float(v)
                if parsed is None:
                    continue
                # If the user updated this key via Configure/Reconfigure, let the new config win
                if key_s in baselines and base_cfg.get(key_s) != baselines.get(key_s):
                    continue
                restored[key_s] = parsed
                restored_baselines[key_s] = base_cfg.get(key_s)
            self.runtime_overrides = restored
            self._override_baselines = restored_baselines
            self.engine.update_config(self._build_engine_config())

    async def _async_save_persisted_state(self) -> None:
        """Persist switch states and live slider overrides to HA storage."""
        await self._store.async_save(
            {
                "dry_run": self.dry_run,
                "automation_enabled": self.automation_enabled,
                "runtime_overrides": self.runtime_overrides,
                "override_baselines": self._override_baselines,
            }
        )

    # ------------------------------------------------------------------
    # Feature capability helpers (used by conditional platforms & UI)
    # ------------------------------------------------------------------

    @property
    def has_battery(self) -> bool:
        return bool(self._merged_config().get(CONF_BATTERY_SOC_SENSOR))

    @property
    def has_battery_capacity(self) -> bool:
        cap = _to_float(self._merged_config().get(CONF_BATTERY_CAPACITY_KWH))
        return self.has_battery and cap is not None and cap > 0.0

    @property
    def has_solar(self) -> bool:
        return bool(self._merged_config().get(CONF_PV_POWER_SENSOR))

    @property
    def has_co2(self) -> bool:
        return bool(self._merged_config().get(CONF_CO2_SENSORS))

    @property
    def has_humidity(self) -> bool:
        return bool(self._merged_config().get(CONF_HUMIDITY_SENSORS))

    @property
    def has_outdoor_source(self) -> bool:
        cfg = self._merged_config()
        return bool(cfg.get(CONF_OUTDOOR_TEMP_SENSOR) or cfg.get(CONF_WEATHER_ENTITY))

    @property
    def has_duct_temp_source(self) -> bool:
        cfg = self._merged_config()
        if cfg.get(CONF_DUCT_TEMP_SENSOR):
            return True
        return str(cfg.get(CONF_HVAC_TOPOLOGY, DEFAULT_HVAC_TOPOLOGY)) == HvacTopology.DUCTED_ZONES.value

    @property
    def has_usage_sensor(self) -> bool:
        cfg = self._merged_config()
        return bool(cfg.get(CONF_GRID_IMPORT_SENSOR) or cfg.get(CONF_CONSUMED_POWER_SENSOR))

    @property
    def enable_free_period(self) -> bool:
        return bool(self._merged_config().get(CONF_ENABLE_FREE_PERIOD, DEFAULT_ENABLE_FREE_PERIOD))

    @property
    def is_solar_only(self) -> bool:
        """True when a PV sensor is configured without a battery SOC sensor."""
        return self.has_solar and not self.has_battery

    @property
    def enable_solar_banking(self) -> bool:
        cfg = self._merged_config()
        if CONF_ENABLE_SOLAR_BANKING in cfg:
            return bool(cfg[CONF_ENABLE_SOLAR_BANKING])
        return self.is_solar_only

    # ------------------------------------------------------------------
    # Config assembly
    # ------------------------------------------------------------------

    def _merged_config(self) -> dict[str, Any]:
        merged = dict(self.entry.data)
        merged.update(self.entry.options)
        merged.update(self.runtime_overrides)
        return merged

    def _ha_temp_unit(self) -> str | None:
        config = getattr(self.hass, "config", None)
        units = getattr(config, "units", None)
        return getattr(units, "temperature_unit", None)

    def _build_engine_config(self) -> ClimateConfig:
        cfg = self._merged_config()
        pv_enter = float(cfg.get(CONF_PV_SURPLUS_KW, DEFAULT_PV_SURPLUS_KW))
        pv_exit = float(
            cfg.get(CONF_PV_SURPLUS_EXIT_KW, min(DEFAULT_PV_SURPLUS_EXIT_KW, pv_enter * 0.7))
        )
        topology_raw = str(cfg.get(CONF_HVAC_TOPOLOGY, DEFAULT_HVAC_TOPOLOGY))
        try:
            topology = HvacTopology(topology_raw)
        except ValueError:
            topology = HvacTopology.DUCTED_ZONES

        raw_cap = _to_float(cfg.get(CONF_BATTERY_CAPACITY_KWH))
        battery_cap_kwh = raw_cap if raw_cap is not None and raw_cap > 0.0 else None

        default_hvac_kw = {
            HvacTopology.DUCTED_ZONES: DEFAULT_HVAC_POWER_KW_DUCTED,
            HvacTopology.SINGLE_ZONE: DEFAULT_HVAC_POWER_KW_SINGLE,
            HvacTopology.MULTI_SPLIT: DEFAULT_HVAC_POWER_KW_MULTI,
        }[topology]

        return ClimateConfig(
            hvac_topology=topology,
            zone_active_hvac_mode=str(
                cfg.get(CONF_ZONE_ACTIVE_HVAC_MODE, DEFAULT_ZONE_ACTIVE_HVAC_MODE)
            ),
            has_battery=bool(cfg.get(CONF_BATTERY_SOC_SENSOR)),
            has_solar=bool(cfg.get(CONF_PV_POWER_SENSOR)),
            has_fresh_air_intake=bool(
                cfg.get(CONF_HAS_FRESH_AIR_INTAKE, DEFAULT_HAS_FRESH_AIR_INTAKE)
            ),
            enable_comfort_fan=bool(cfg.get(CONF_ENABLE_COMFORT_FAN, DEFAULT_ENABLE_COMFORT_FAN)),
            adaptive_co2_enabled=bool(
                cfg.get(CONF_ADAPTIVE_CO2_ENABLED, DEFAULT_ADAPTIVE_CO2_ENABLED)
            ),
            enable_free_period=bool(cfg.get(CONF_ENABLE_FREE_PERIOD, DEFAULT_ENABLE_FREE_PERIOD)),
            enable_cheap_overnight=bool(
                cfg.get(CONF_ENABLE_CHEAP_OVERNIGHT, DEFAULT_ENABLE_CHEAP_OVERNIGHT)
            ),
            cheap_overnight_include_living=bool(
                cfg.get(
                    CONF_CHEAP_OVERNIGHT_INCLUDE_LIVING, DEFAULT_CHEAP_OVERNIGHT_INCLUDE_LIVING
                )
            ),
            enable_solar_banking=bool(
                cfg.get(CONF_ENABLE_SOLAR_BANKING, self.is_solar_only)
            ),
            solar_banking_lead_minutes=int(
                cfg.get(CONF_SOLAR_BANKING_LEAD_MINUTES, DEFAULT_SOLAR_BANKING_LEAD_MINUTES)
            ),
            enable_overnight_heating=bool(
                cfg.get(CONF_ENABLE_OVERNIGHT_HEATING, DEFAULT_ENABLE_OVERNIGHT_HEATING)
            ),
            enable_morning_warmup=bool(
                cfg.get(CONF_ENABLE_MORNING_WARMUP, DEFAULT_ENABLE_MORNING_WARMUP)
            ),
            overnight_use_stepped_curve=bool(
                cfg.get(CONF_OVERNIGHT_USE_STEPPED_CURVE, DEFAULT_OVERNIGHT_USE_STEPPED_CURVE)
            ),
            overnight_flat_target_c=float(
                cfg.get(CONF_OVERNIGHT_FLAT_TARGET, DEFAULT_OVERNIGHT_FLAT_TARGET)
            ),
            peak_allow_grid_cooling=bool(
                cfg.get(CONF_PEAK_ALLOW_GRID_COOLING, DEFAULT_PEAK_ALLOW_GRID_COOLING)
            ),
            precool_living_in_free=bool(
                cfg.get(CONF_PRECOOL_LIVING_IN_FREE, DEFAULT_PRECOOL_LIVING_IN_FREE)
            ),
            cool_living_in_peak=bool(
                cfg.get(CONF_COOL_LIVING_IN_PEAK, DEFAULT_COOL_LIVING_IN_PEAK)
            ),
            living_day_bedrooms_night=bool(
                cfg.get(CONF_LIVING_DAY_BEDROOMS_NIGHT, DEFAULT_LIVING_DAY_BEDROOMS_NIGHT)
            ),
            free_period_start=parse_hhmm(cfg.get(CONF_FREE_PERIOD_START, DEFAULT_FREE_PERIOD_START)),
            free_period_end=parse_hhmm(cfg.get(CONF_FREE_PERIOD_END, DEFAULT_FREE_PERIOD_END)),
            cheap_overnight_start=parse_hhmm(
                cfg.get(CONF_CHEAP_OVERNIGHT_START, DEFAULT_CHEAP_OVERNIGHT_START)
            ),
            cheap_overnight_end=parse_hhmm(
                cfg.get(CONF_CHEAP_OVERNIGHT_END, DEFAULT_CHEAP_OVERNIGHT_END)
            ),
            peak_start=parse_hhmm(cfg.get(CONF_PEAK_START, DEFAULT_PEAK_START)),
            peak_end=parse_hhmm(cfg.get(CONF_PEAK_END, DEFAULT_PEAK_END)),
            overnight_start=parse_hhmm(cfg.get(CONF_OVERNIGHT_START, DEFAULT_OVERNIGHT_START)),
            overnight_end=parse_hhmm(cfg.get(CONF_OVERNIGHT_END, DEFAULT_OVERNIGHT_END)),
            morning_warmup_start=parse_hhmm(
                cfg.get(CONF_MORNING_WARMUP_START, DEFAULT_MORNING_WARMUP_START)
            ),
            morning_warmup_end=parse_hhmm(
                cfg.get(CONF_MORNING_WARMUP_END, DEFAULT_MORNING_WARMUP_END)
            ),
            day_zone_start=parse_hhmm(cfg.get(CONF_DAY_ZONE_START, DEFAULT_DAY_ZONE_START)),
            day_zone_end=parse_hhmm(cfg.get(CONF_DAY_ZONE_END, DEFAULT_DAY_ZONE_END)),
            base_ideal_temp_c=float(cfg.get(CONF_BASE_IDEAL_TEMP, DEFAULT_BASE_IDEAL_TEMP)),
            free_cool_forecast_threshold_c=float(
                cfg.get(CONF_FREE_COOL_FORECAST_THRESHOLD, DEFAULT_FREE_COOL_FORECAST_THRESHOLD)
            ),
            free_cool_target_c=float(cfg.get(CONF_FREE_COOL_TARGET, DEFAULT_FREE_COOL_TARGET)),
            free_heat_forecast_threshold_c=float(
                cfg.get(CONF_FREE_HEAT_FORECAST_THRESHOLD, DEFAULT_FREE_HEAT_FORECAST_THRESHOLD)
            ),
            free_heat_target_c=float(cfg.get(CONF_FREE_HEAT_TARGET, DEFAULT_FREE_HEAT_TARGET)),
            cheap_overnight_cool_target_c=float(
                cfg.get(CONF_CHEAP_OVERNIGHT_COOL_TARGET, DEFAULT_CHEAP_OVERNIGHT_COOL_TARGET)
            ),
            cheap_overnight_heat_target_c=float(
                cfg.get(CONF_CHEAP_OVERNIGHT_HEAT_TARGET, DEFAULT_CHEAP_OVERNIGHT_HEAT_TARGET)
            ),
            free_early_start_minutes=int(
                cfg.get(CONF_FREE_EARLY_START_MINUTES, DEFAULT_FREE_EARLY_START_MINUTES)
            ),
            free_early_min_soc_pct=float(
                cfg.get(CONF_FREE_EARLY_MIN_SOC, DEFAULT_FREE_EARLY_MIN_SOC)
            ),
            free_early_min_usable_kwh=float(
                cfg.get(CONF_FREE_EARLY_MIN_USABLE_KWH, DEFAULT_FREE_EARLY_MIN_USABLE_KWH)
            ),
            pv_surplus_kw=pv_enter,
            pv_surplus_exit_kw=pv_exit,
            peak_soc_min_pct=float(cfg.get(CONF_PEAK_SOC_MIN, DEFAULT_PEAK_SOC_MIN)),
            peak_soc_abundant_pct=float(
                cfg.get(CONF_PEAK_SOC_ABUNDANT, DEFAULT_PEAK_SOC_ABUNDANT)
            ),
            peak_max_temp_c=float(cfg.get(CONF_PEAK_MAX_TEMP, DEFAULT_PEAK_MAX_TEMP)),
            battery_capacity_kwh=battery_cap_kwh,
            battery_reserve_soc_pct=float(
                cfg.get(CONF_BATTERY_RESERVE_SOC, DEFAULT_BATTERY_RESERVE_SOC)
            ),
            hvac_power_kw=float(cfg.get(CONF_HVAC_POWER_KW, default_hvac_kw)),
            projected_soc_min_pct=float(
                cfg.get(CONF_PROJECTED_SOC_MIN, DEFAULT_PROJECTED_SOC_MIN)
            ),
            projected_soc_abundant_pct=float(
                cfg.get(CONF_PROJECTED_SOC_ABUNDANT, DEFAULT_PROJECTED_SOC_ABUNDANT)
            ),
            high_usage_limit_kw=float(cfg.get(CONF_HIGH_USAGE_LIMIT_KW, DEFAULT_HIGH_USAGE_LIMIT_KW)),
            high_usage_duration_min=int(
                cfg.get(CONF_HIGH_USAGE_DURATION_MIN, DEFAULT_HIGH_USAGE_DURATION_MIN)
            ),
            target_co2_ppm=float(cfg.get(CONF_TARGET_CO2_PPM, DEFAULT_TARGET_CO2_PPM)),
            target_humidity_hot_pct=float(
                cfg.get(CONF_TARGET_HUMIDITY_HOT, DEFAULT_TARGET_HUMIDITY_HOT)
            ),
            target_humidity_mild_pct=float(
                cfg.get(CONF_TARGET_HUMIDITY_MILD, DEFAULT_TARGET_HUMIDITY_MILD)
            ),
            min_vent_temp_day_c=float(cfg.get(CONF_MIN_VENT_TEMP_DAY, DEFAULT_MIN_VENT_TEMP_DAY)),
            min_vent_temp_night_c=float(
                cfg.get(CONF_MIN_VENT_TEMP_NIGHT, DEFAULT_MIN_VENT_TEMP_NIGHT)
            ),
            vent_damper_mild_pct=int(
                cfg.get(CONF_VENT_DAMPER_MILD_PCT, DEFAULT_VENT_DAMPER_MILD_PCT)
            ),
            vent_damper_warm_pct=int(
                cfg.get(CONF_VENT_DAMPER_WARM_PCT, DEFAULT_VENT_DAMPER_WARM_PCT)
            ),
            vent_max_fan_mode=str(cfg.get(CONF_VENT_MAX_FAN_MODE, DEFAULT_VENT_MAX_FAN_MODE)),
            max_vent_supply_temp_c=float(
                cfg.get(CONF_MAX_VENT_SUPPLY_TEMP, DEFAULT_MAX_VENT_SUPPLY_TEMP)
            ),
            economizer_trigger_temp_c=float(
                cfg.get(CONF_ECONOMIZER_TRIGGER_TEMP, DEFAULT_ECONOMIZER_TRIGGER_TEMP)
            ),
            economizer_delta_c=float(cfg.get(CONF_ECONOMIZER_DELTA_C, DEFAULT_ECONOMIZER_DELTA_C)),
            temp_hysteresis_c=float(cfg.get(CONF_TEMP_HYSTERESIS, DEFAULT_TEMP_HYSTERESIS)),
            min_run_minutes=int(cfg.get(CONF_MIN_RUN_MINUTES, DEFAULT_MIN_RUN_MINUTES)),
            min_off_minutes=int(cfg.get(CONF_MIN_OFF_MINUTES, DEFAULT_MIN_OFF_MINUTES)),
            cold_alert_temp_c=float(cfg.get(CONF_COLD_ALERT_TEMP, DEFAULT_COLD_ALERT_TEMP)),
            morning_warmup_trigger_c=float(
                cfg.get(CONF_MORNING_WARMUP_TRIGGER, DEFAULT_MORNING_WARMUP_TRIGGER)
            ),
            morning_warmup_target_c=float(
                cfg.get(CONF_MORNING_WARMUP_TARGET, DEFAULT_MORNING_WARMUP_TARGET)
            ),
        )

    def get_live_value(self, key: str, default: float) -> float:
        cfg = self._merged_config()
        return float(cfg.get(key, default))

    async def async_set_live_value(self, key: str, value: float) -> None:
        base_cfg = {**self.entry.data, **self.entry.options}
        self._override_baselines[key] = base_cfg.get(key)
        self.runtime_overrides[key] = value
        self.engine.update_config(self._build_engine_config())
        await self._async_save_persisted_state()
        await self.async_request_refresh()

    async def async_set_dry_run(self, enabled: bool) -> None:
        self.dry_run = enabled
        await self._async_save_persisted_state()
        await self.async_request_refresh()

    async def async_set_automation_enabled(self, enabled: bool) -> None:
        self.automation_enabled = enabled
        await self._async_save_persisted_state()
        await self.async_request_refresh()

    async def async_set_temporary_override(self, minutes: int) -> None:
        if minutes <= 0:
            self.engine.set_override(None)
        else:
            self.engine.set_override(dt_util.now() + timedelta(minutes=minutes))
        await self.async_request_refresh()

    # ------------------------------------------------------------------
    # State reading & unit normalization
    # ------------------------------------------------------------------

    async def _async_refresh_weather_forecast(self, now: datetime) -> float | None:
        """Fetch today's forecast high from a native weather.* entity (cached 30 min)."""
        weather_entity = self._merged_config().get(CONF_WEATHER_ENTITY)
        if not weather_entity:
            return None

        if (
            self._forecast_fetched_at is not None
            and (now - self._forecast_fetched_at) < timedelta(minutes=WEATHER_FORECAST_CACHE_MINUTES)
        ):
            return self._cached_forecast_max_c

        wstate = self.hass.states.get(weather_entity)
        temp_unit = (
            wstate.attributes.get("temperature_unit") if wstate else None
        ) or self._ha_temp_unit()

        try:
            response = await self.hass.services.async_call(
                "weather",
                "get_forecasts",
                {"entity_id": weather_entity, "type": "daily"},
                blocking=True,
                return_response=True,
            )
            if isinstance(response, dict):
                entry = response.get(weather_entity, {})
                forecasts = entry.get("forecast", []) if isinstance(entry, dict) else []
                if forecasts:
                    raw_high = _to_float(forecasts[0].get("temperature"))
                    if raw_high is not None:
                        self._cached_forecast_max_c = _to_celsius(raw_high, temp_unit)
                        self._forecast_fetched_at = now
                        return self._cached_forecast_max_c
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Could not fetch daily forecast from %s: %s", weather_entity, err)

        return self._cached_forecast_max_c

    def build_snapshot(
        self, now: datetime | None = None, weather_forecast_max_c: float | None = None
    ) -> ClimateSnapshot:
        """Collect and normalize all configured HA states into SI units (°C, kW, %)."""
        cfg = self._merged_config()
        now_dt = now if now is not None else dt_util.now()
        ha_temp_unit = self._ha_temp_unit()

        main_entity = cfg.get(CONF_MAIN_CLIMATE)
        main_state = self.hass.states.get(main_entity) if main_entity else None
        main_hvac_mode = (
            main_state.state
            if main_state and main_state.state not in (STATE_UNKNOWN, STATE_UNAVAILABLE)
            else None
        )
        main_fan_mode = main_state.attributes.get("fan_mode") if main_state else None
        main_temp_unit = (
            main_state.attributes.get("temperature_unit") if main_state else None
        ) or ha_temp_unit
        main_curr_raw = (
            _to_float(main_state.attributes.get("current_temperature")) if main_state else None
        )
        main_current_temp_c = (
            _to_celsius(main_curr_raw, main_temp_unit) if main_curr_raw is not None else None
        )
        main_supported_hvac = (
            tuple(_enum_str(m) for m in (main_state.attributes.get("hvac_modes") or []))
            if main_state
            else ()
        )
        main_supported_fan = (
            tuple(_enum_str(m) for m in (main_state.attributes.get("fan_modes") or []))
            if main_state
            else ()
        )

        disabled_zones = set(cfg.get(CONF_DISABLED_ZONES, []) or [])
        disabled_sensors = set(cfg.get(CONF_DISABLED_SENSORS, []) or [])

        zones: list[ZoneReading] = []
        for entity_id in cfg.get(CONF_BEDROOM_ZONES, []) or []:
            if entity_id not in disabled_zones:
                zones.append(self._read_zone(entity_id, role="bedroom", default_unit=ha_temp_unit))
        for entity_id in cfg.get(CONF_LIVING_ZONES, []) or []:
            if entity_id not in disabled_zones:
                zones.append(self._read_zone(entity_id, role="living", default_unit=ha_temp_unit))

        # Outdoor temperature: prefer dedicated sensor, fall back to weather entity current temp
        outdoor_temp_c = self._read_temp_c(cfg.get(CONF_OUTDOOR_TEMP_SENSOR), ha_temp_unit)
        if outdoor_temp_c is None and cfg.get(CONF_WEATHER_ENTITY):
            wstate = self.hass.states.get(cfg[CONF_WEATHER_ENTITY])
            if wstate is not None:
                raw_wtemp = _to_float(wstate.attributes.get("temperature"))
                wunit = wstate.attributes.get("temperature_unit") or ha_temp_unit
                if raw_wtemp is not None:
                    outdoor_temp_c = _to_celsius(raw_wtemp, wunit)

        # In-duct / supply air temperature: prefer dedicated sensor, else auto-read from
        # main climate attributes (e.g. iZone exposes 'supply_temperature')
        duct_temp_c = self._read_temp_c(cfg.get(CONF_DUCT_TEMP_SENSOR), ha_temp_unit)
        if duct_temp_c is None and main_state is not None:
            for attr_key in ("supply_temperature", "duct_temperature", "supply_air_temperature"):
                raw_duct = _to_float(main_state.attributes.get(attr_key))
                if raw_duct is not None:
                    duct_temp_c = _to_celsius(raw_duct, main_temp_unit)
                    break

        # Forecast max: prefer dedicated sensor, fall back to native weather.* daily forecast
        forecast_max_c = self._read_temp_c(cfg.get(CONF_FORECAST_MAX_SENSOR), ha_temp_unit)
        if forecast_max_c is None:
            forecast_max_c = weather_forecast_max_c

        invert_grid = bool(cfg.get(CONF_GRID_INVERT_SIGN, DEFAULT_GRID_INVERT_SIGN))

        return ClimateSnapshot(
            now=now_dt,
            main_hvac_mode=main_hvac_mode,
            main_fan_mode=main_fan_mode,
            main_current_temp_c=main_current_temp_c,
            main_supported_hvac_modes=main_supported_hvac,
            main_supported_fan_modes=main_supported_fan,
            zones=zones,
            pv_power_kw=self._read_power_kw(cfg.get(CONF_PV_POWER_SENSOR), clamp_negative=True),
            battery_soc_pct=self._read_sensor_float(cfg.get(CONF_BATTERY_SOC_SENSOR)),
            consumed_power_kw=self._read_power_kw(
                cfg.get(CONF_CONSUMED_POWER_SENSOR), clamp_negative=True
            ),
            grid_import_kw=self._read_power_kw(
                cfg.get(CONF_GRID_IMPORT_SENSOR),
                invert=invert_grid,
                clamp_negative=True,
            ),
            outdoor_temp_c=outdoor_temp_c,
            duct_temp_c=duct_temp_c,
            forecast_max_temp_c=forecast_max_c,
            bedroom_temps_c=self._read_temp_list_c(
                [s for s in (cfg.get(CONF_BEDROOM_TEMP_SENSORS) or []) if s not in disabled_sensors],
                ha_temp_unit,
            ),
            living_temps_c=self._read_temp_list_c(
                [s for s in (cfg.get(CONF_LIVING_TEMP_SENSORS) or []) if s not in disabled_sensors],
                ha_temp_unit,
            ),
            co2_readings_ppm=self._read_sensor_list(
                [s for s in (cfg.get(CONF_CO2_SENSORS) or []) if s not in disabled_sensors]
            ),
            humidity_readings_pct=self._read_sensor_list(
                [s for s in (cfg.get(CONF_HUMIDITY_SENSORS) or []) if s not in disabled_sensors]
            ),
        )

    def _read_zone(self, entity_id: str, role: str, default_unit: str | None) -> ZoneReading:
        state = self.hass.states.get(entity_id)
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return ZoneReading(entity_id=entity_id, role=role)
        unit = state.attributes.get("temperature_unit") or default_unit
        curr_raw = _to_float(state.attributes.get("current_temperature"))
        tgt_raw = _to_float(state.attributes.get("temperature"))
        return ZoneReading(
            entity_id=entity_id,
            role=role,
            current_temp_c=_to_celsius(curr_raw, unit) if curr_raw is not None else None,
            target_temp_c=_to_celsius(tgt_raw, unit) if tgt_raw is not None else None,
            hvac_mode=state.state,
            supported_hvac_modes=tuple(
                _enum_str(m) for m in (state.attributes.get("hvac_modes") or [])
            ),
            supported_fan_modes=tuple(
                _enum_str(m) for m in (state.attributes.get("fan_modes") or [])
            ),
        )

    def _read_sensor_float(self, entity_id: str | None) -> float | None:
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None:
            return None
        return _to_float(state.state)

    def _read_power_kw(
        self,
        entity_id: str | None,
        invert: bool = False,
        clamp_negative: bool = False,
    ) -> float | None:
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None:
            return None
        raw = _to_float(state.state)
        if raw is None:
            return None
        unit = state.attributes.get("unit_of_measurement")
        kw = _normalize_power_kw(raw, unit)
        if invert:
            kw = -kw
        if clamp_negative and kw < 0.0:
            kw = 0.0
        return round(kw, 3)

    def _read_temp_c(self, entity_id: str | None, default_unit: str | None) -> float | None:
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None:
            return None
        raw = _to_float(state.state)
        if raw is None:
            return None
        unit = state.attributes.get("unit_of_measurement") or default_unit
        return _to_celsius(raw, unit)

    def _read_temp_list_c(
        self, entity_ids: list[str] | None, default_unit: str | None
    ) -> list[float]:
        values: list[float] = []
        for entity_id in entity_ids or []:
            val = self._read_temp_c(entity_id, default_unit)
            if val is not None:
                values.append(val)
        return values

    def _read_sensor_list(self, entity_ids: list[str] | None) -> list[float]:
        values: list[float] = []
        for entity_id in entity_ids or []:
            val = self._read_sensor_float(entity_id)
            if val is not None:
                values.append(val)
        return values

    # ------------------------------------------------------------------
    # Update loop & safe capability-aware command dispatch
    # ------------------------------------------------------------------

    async def _async_update_data(self) -> ClimateDecision:
        """Run one evaluation cycle and apply commands unless disabled or dry-run."""
        engine_cfg = self._build_engine_config()
        self.engine.update_config(engine_cfg)
        now = dt_util.now()

        weather_high_c: float | None = None
        if not self._merged_config().get(CONF_FORECAST_MAX_SENSOR):
            weather_high_c = await self._async_refresh_weather_forecast(now)

        snapshot = self.build_snapshot(now=now, weather_forecast_max_c=weather_high_c)
        decision = self.engine.evaluate(snapshot)

        if not self.automation_enabled:
            self.last_actions = ["Automation disabled; no commands dispatched"]
            return ClimateDecision(
                strategy=StrategyMode.DISABLED,
                energy_tier=decision.energy_tier,
                recommended_hvac_mode=decision.recommended_hvac_mode,
                recommended_fan_mode=decision.recommended_fan_mode,
                ideal_temp_c=decision.ideal_temp_c,
                effective_target_temp_c=decision.effective_target_temp_c,
                zone_commands=decision.zone_commands,
                damper_max_pct=decision.damper_max_pct,
                damper_min_pct=decision.damper_min_pct,
                free_period_active=decision.free_period_active,
                solar_surplus_active=decision.solar_surplus_active,
                economizer_available=decision.economizer_available,
                high_usage_guard_active=decision.high_usage_guard_active,
                hot_duct_protection_active=decision.hot_duct_protection_active,
                cold_room_alert=decision.cold_room_alert,
                usable_battery_kwh=decision.usable_battery_kwh,
                projected_end_of_peak_soc_pct=decision.projected_end_of_peak_soc_pct,
                estimated_battery_hvac_runtime_h=decision.estimated_battery_hvac_runtime_h,
                reason=f"Automation paused (would run: {decision.strategy.value})",
                diagnostics=decision.diagnostics,
            )

        if decision.strategy != StrategyMode.MANUAL_OVERRIDE:
            await self._async_apply_decision(decision, engine_cfg.hvac_topology)
        else:
            self.last_actions = [decision.reason]

        return decision

    async def _async_apply_decision(
        self, decision: ClimateDecision, topology: HvacTopology
    ) -> None:
        """Translate a ClimateDecision into minimal, capability-checked HA service calls."""
        cfg = self._merged_config()
        ha_temp_unit = self._ha_temp_unit()
        main_entity: str | None = cfg.get(CONF_MAIN_CLIMATE)
        planned_calls: list[tuple[str, str, dict[str, Any]]] = []

        # 1. Ducted damper controls (number.* limits and optional cover.* dampers)
        if topology == HvacTopology.DUCTED_ZONES:
            if decision.damper_max_pct is not None:
                for damper_id in cfg.get(CONF_DAMPER_MAX_ENTITIES, []) or []:
                    current = self._read_sensor_float(damper_id)
                    if current is None or abs(current - decision.damper_max_pct) >= 1.0:
                        planned_calls.append(
                            (
                                "number",
                                "set_value",
                                {"entity_id": damper_id, "value": decision.damper_max_pct},
                            )
                        )
                for cover_id in cfg.get(CONF_DAMPER_COVER_ENTITIES, []) or []:
                    cstate = self.hass.states.get(cover_id)
                    cur_pos = (
                        _to_float(cstate.attributes.get("current_position")) if cstate else None
                    )
                    if cur_pos is None or abs(cur_pos - decision.damper_max_pct) >= 5.0:
                        planned_calls.append(
                            (
                                "cover",
                                "set_cover_position",
                                {"entity_id": cover_id, "position": decision.damper_max_pct},
                            )
                        )

            if decision.damper_min_pct is not None:
                for damper_id in cfg.get(CONF_DAMPER_MIN_ENTITIES, []) or []:
                    current = self._read_sensor_float(damper_id)
                    if current is None or abs(current - decision.damper_min_pct) >= 1.0:
                        planned_calls.append(
                            (
                                "number",
                                "set_value",
                                {"entity_id": damper_id, "value": decision.damper_min_pct},
                            )
                        )

        # 2. Zone or Multi-Split unit commands
        for zcmd in decision.zone_commands:
            zstate = self.hass.states.get(zcmd.entity_id)
            cur_mode = zstate.state if zstate else None
            zunit = (zstate.attributes.get("temperature_unit") if zstate else None) or ha_temp_unit
            cur_temp_raw = _to_float(zstate.attributes.get("temperature")) if zstate else None
            cur_temp_c = _to_celsius(cur_temp_raw, zunit) if cur_temp_raw is not None else None
            supported_modes = (
                tuple(_enum_str(m) for m in (zstate.attributes.get("hvac_modes") or []))
                if zstate
                else ()
            )
            supported_fans = (
                tuple(_enum_str(m) for m in (zstate.attributes.get("fan_modes") or []))
                if zstate
                else ()
            )

            target_mode = _map_hvac_mode(zcmd.hvac_mode, supported_modes)
            if target_mode is None:
                continue

            if cur_mode != target_mode:
                planned_calls.append(
                    (
                        "climate",
                        "set_hvac_mode",
                        {"entity_id": zcmd.entity_id, "hvac_mode": target_mode},
                    )
                )

            if zcmd.target_temp_c is not None and target_mode != "off":
                zstep = _to_float(zstate.attributes.get("target_temp_step")) if zstate else None
                zmin = _to_float(zstate.attributes.get("min_temp")) if zstate else None
                zmax = _to_float(zstate.attributes.get("max_temp")) if zstate else None
                desired_temp = _snap_target_temp(zcmd.target_temp_c, zunit, zstep, zmin, zmax)
                if cur_temp_raw is None or abs(cur_temp_raw - desired_temp) >= 0.2:
                    planned_calls.append(
                        (
                            "climate",
                            "set_temperature",
                            {
                                "entity_id": zcmd.entity_id,
                                "temperature": desired_temp,
                            },
                        )
                    )

            if zcmd.fan_mode and target_mode != "off":
                mapped_fan = _map_fan_mode(zcmd.fan_mode, supported_fans)
                cur_fan = zstate.attributes.get("fan_mode") if zstate else None
                if mapped_fan and cur_fan != mapped_fan:
                    planned_calls.append(
                        (
                            "climate",
                            "set_fan_mode",
                            {"entity_id": zcmd.entity_id, "fan_mode": mapped_fan},
                        )
                    )

        # 2b. Seasonally disabled zones are always kept OFF (idempotent)
        disabled_zones = set(cfg.get(CONF_DISABLED_ZONES, []) or [])
        configured_zones = set(cfg.get(CONF_BEDROOM_ZONES, []) or []) | set(
            cfg.get(CONF_LIVING_ZONES, []) or []
        )
        for disabled_id in sorted(disabled_zones & configured_zones):
            dstate = self.hass.states.get(disabled_id)
            if dstate is not None and dstate.state not in ("off", STATE_UNKNOWN, STATE_UNAVAILABLE):
                planned_calls.append(
                    (
                        "climate",
                        "set_hvac_mode",
                        {"entity_id": disabled_id, "hvac_mode": "off"},
                    )
                )

        # 3. Main HVAC controller (Ducted master or Single-Zone thermostat/split)
        if main_entity and topology != HvacTopology.MULTI_SPLIT:
            mstate = self.hass.states.get(main_entity)
            cur_main_mode = mstate.state if mstate else None
            cur_fan = mstate.attributes.get("fan_mode") if mstate else None
            munit = (mstate.attributes.get("temperature_unit") if mstate else None) or ha_temp_unit
            cur_main_temp_raw = _to_float(mstate.attributes.get("temperature")) if mstate else None
            cur_main_temp_c = (
                _to_celsius(cur_main_temp_raw, munit) if cur_main_temp_raw is not None else None
            )
            supported_modes = (
                tuple(_enum_str(m) for m in (mstate.attributes.get("hvac_modes") or []))
                if mstate
                else ()
            )
            supported_fans = (
                tuple(_enum_str(m) for m in (mstate.attributes.get("fan_modes") or []))
                if mstate
                else ()
            )

            target_main_mode = _map_hvac_mode(decision.recommended_hvac_mode, supported_modes)
            if target_main_mode is not None:
                mapped_fan = _map_fan_mode(decision.recommended_fan_mode, supported_fans)
                if mapped_fan and target_main_mode != "off" and cur_fan != mapped_fan:
                    planned_calls.append(
                        (
                            "climate",
                            "set_fan_mode",
                            {"entity_id": main_entity, "fan_mode": mapped_fan},
                        )
                    )

                if cur_main_mode != target_main_mode:
                    planned_calls.append(
                        (
                            "climate",
                            "set_hvac_mode",
                            {"entity_id": main_entity, "hvac_mode": target_main_mode},
                        )
                    )

                # Single-zone (or ducted with no configured child zones) sets temperature directly on main entity
                has_configured_zones = bool(
                    (cfg.get(CONF_BEDROOM_ZONES) or []) or (cfg.get(CONF_LIVING_ZONES) or [])
                )
                if (
                    (topology == HvacTopology.SINGLE_ZONE or not has_configured_zones)
                    and decision.effective_target_temp_c is not None
                    and target_main_mode in ("cool", "heat", "heat_cool", "auto")
                ):
                    mstep = _to_float(mstate.attributes.get("target_temp_step")) if mstate else None
                    mmin = _to_float(mstate.attributes.get("min_temp")) if mstate else None
                    mmax = _to_float(mstate.attributes.get("max_temp")) if mstate else None
                    desired_main_temp = _snap_target_temp(
                        decision.effective_target_temp_c, munit, mstep, mmin, mmax
                    )
                    if cur_main_temp_raw is None or abs(cur_main_temp_raw - desired_main_temp) >= 0.2:
                        planned_calls.append(
                            (
                                "climate",
                                "set_temperature",
                                {
                                    "entity_id": main_entity,
                                    "temperature": desired_main_temp,
                                },
                            )
                        )

        if not planned_calls:
            self.last_actions = ["No changes required (HVAC already matches target state)"]
            return

        action_log: list[str] = []
        for domain, service, data in planned_calls:
            summary = f"{domain}.{service}({data})"
            if self.dry_run:
                action_log.append(f"[DRY-RUN] {summary}")
                _LOGGER.info("Smart Climate [DRY-RUN]: would call %s", summary)
            else:
                try:
                    await self.hass.services.async_call(domain, service, data, blocking=True)
                    action_log.append(summary)
                    _LOGGER.debug("Smart Climate executed: %s", summary)
                except Exception as err:  # noqa: BLE001
                    _LOGGER.error("Smart Climate failed executing %s: %s", summary, err)
                    action_log.append(f"[ERROR] {summary}: {err}")

        self.last_actions = action_log
