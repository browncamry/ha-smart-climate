"""Constants for the Smart Climate Optimizer Home Assistant integration."""

from __future__ import annotations

from enum import StrEnum

DOMAIN = "smart_climate"
NAME = "Smart Climate Optimizer"
VERSION = "0.9.0"

PLATFORMS: list[str] = ["sensor", "binary_sensor", "switch", "number"]

# Coordinator defaults
DEFAULT_SCAN_INTERVAL_SECONDS = 60
WEATHER_FORECAST_CACHE_MINUTES = 30

# Config entry keys - Core HVAC & Topology
CONF_HVAC_TOPOLOGY = "hvac_topology"
CONF_MAIN_CLIMATE = "main_climate_entity"
CONF_BEDROOM_ZONES = "bedroom_zone_entities"
CONF_LIVING_ZONES = "living_zone_entities"
CONF_DAMPER_MAX_ENTITIES = "damper_max_entities"
CONF_DAMPER_MIN_ENTITIES = "damper_min_entities"
CONF_DAMPER_COVER_ENTITIES = "damper_cover_entities"
CONF_ZONE_ACTIVE_HVAC_MODE = "zone_active_hvac_mode"

# Config entry keys - Energy & Solar
CONF_PV_POWER_SENSOR = "pv_power_sensor"
CONF_BATTERY_SOC_SENSOR = "battery_soc_sensor"
CONF_BATTERY_CAPACITY_KWH = "battery_capacity_kwh"
CONF_BATTERY_RESERVE_SOC = "battery_reserve_soc"
CONF_HVAC_POWER_KW = "hvac_power_kw"
CONF_PROJECTED_SOC_MIN = "projected_soc_min"
CONF_PROJECTED_SOC_ABUNDANT = "projected_soc_abundant"
CONF_CONSUMED_POWER_SENSOR = "consumed_power_sensor"
CONF_GRID_IMPORT_SENSOR = "grid_import_sensor"
CONF_GRID_INVERT_SIGN = "grid_invert_sign"

# Config entry keys - Environment & Weather
CONF_WEATHER_ENTITY = "weather_entity"
CONF_OUTDOOR_TEMP_SENSOR = "outdoor_temp_sensor"
CONF_DUCT_TEMP_SENSOR = "duct_temp_sensor"
CONF_FORECAST_MAX_SENSOR = "forecast_max_sensor"
CONF_CO2_SENSORS = "co2_sensors"
CONF_HUMIDITY_SENSORS = "humidity_sensors"
CONF_BEDROOM_TEMP_SENSORS = "bedroom_temp_sensors"
CONF_LIVING_TEMP_SENSORS = "living_temp_sensors"
CONF_DISABLED_ZONES = "disabled_zones"
CONF_DISABLED_SENSORS = "disabled_sensors"

# Config entry keys - Control & Feature Toggles
CONF_DRY_RUN = "dry_run"
CONF_AUTOMATION_ENABLED = "automation_enabled"
CONF_HAS_FRESH_AIR_INTAKE = "has_fresh_air_intake"
CONF_ENABLE_COMFORT_FAN = "enable_comfort_fan"
CONF_ADAPTIVE_CO2_ENABLED = "adaptive_co2_enabled"
CONF_ENABLE_FREE_PERIOD = "enable_free_period"
CONF_ENABLE_CHEAP_OVERNIGHT = "enable_cheap_overnight"
CONF_CHEAP_OVERNIGHT_INCLUDE_LIVING = "cheap_overnight_include_living"
CONF_ENABLE_SOLAR_BANKING = "enable_solar_banking"
CONF_SOLAR_BANKING_LEAD_MINUTES = "solar_banking_lead_minutes"
CONF_ENABLE_OVERNIGHT_HEATING = "enable_overnight_heating"
CONF_ENABLE_MORNING_WARMUP = "enable_morning_warmup"
CONF_OVERNIGHT_USE_STEPPED_CURVE = "overnight_use_stepped_curve"
CONF_OVERNIGHT_FLAT_TARGET = "overnight_flat_target"
CONF_PEAK_ALLOW_GRID_COOLING = "peak_allow_grid_cooling"
CONF_PRECOOL_LIVING_IN_FREE = "precool_living_in_free"
CONF_COOL_LIVING_IN_PEAK = "cool_living_in_peak"
CONF_LIVING_DAY_BEDROOMS_NIGHT = "living_day_bedrooms_night"

# Config entry keys - Time Windows (HH:MM)
CONF_FREE_PERIOD_START = "free_period_start"
CONF_FREE_PERIOD_END = "free_period_end"
CONF_CHEAP_OVERNIGHT_START = "cheap_overnight_start"
CONF_CHEAP_OVERNIGHT_END = "cheap_overnight_end"
CONF_PEAK_START = "peak_start"
CONF_PEAK_END = "peak_end"
CONF_OVERNIGHT_START = "overnight_start"
CONF_OVERNIGHT_END = "overnight_end"
CONF_MORNING_WARMUP_START = "morning_warmup_start"
CONF_MORNING_WARMUP_END = "morning_warmup_end"
CONF_DAY_ZONE_START = "day_zone_start"
CONF_DAY_ZONE_END = "day_zone_end"

# Config entry keys - Thresholds & Targets
CONF_BASE_IDEAL_TEMP = "base_ideal_temp"
CONF_FREE_COOL_FORECAST_THRESHOLD = "free_cool_forecast_threshold"
CONF_FREE_COOL_TARGET = "free_cool_target"
CONF_FREE_HEAT_FORECAST_THRESHOLD = "free_heat_forecast_threshold"
CONF_FREE_HEAT_TARGET = "free_heat_target"
CONF_CHEAP_OVERNIGHT_COOL_TARGET = "cheap_overnight_cool_target"
CONF_CHEAP_OVERNIGHT_HEAT_TARGET = "cheap_overnight_heat_target"
CONF_FREE_EARLY_START_MINUTES = "free_early_start_minutes"
CONF_FREE_EARLY_MIN_SOC = "free_early_min_soc"
CONF_FREE_EARLY_MIN_USABLE_KWH = "free_early_min_usable_kwh"
CONF_PV_SURPLUS_KW = "pv_surplus_kw"
CONF_PV_SURPLUS_EXIT_KW = "pv_surplus_exit_kw"
CONF_PEAK_SOC_MIN = "peak_soc_min"
CONF_PEAK_SOC_ABUNDANT = "peak_soc_abundant"
CONF_PEAK_MAX_TEMP = "peak_max_temp"
CONF_HIGH_USAGE_LIMIT_KW = "high_usage_limit_kw"
CONF_HIGH_USAGE_DURATION_MIN = "high_usage_duration_min"
CONF_TARGET_CO2_PPM = "target_co2_ppm"
CONF_TARGET_HUMIDITY_HOT = "target_humidity_hot"
CONF_TARGET_HUMIDITY_MILD = "target_humidity_mild"
CONF_MIN_VENT_TEMP_DAY = "min_vent_temp_day"
CONF_MIN_VENT_TEMP_NIGHT = "min_vent_temp_night"
CONF_VENT_DAMPER_MILD_PCT = "vent_damper_mild_pct"
CONF_VENT_DAMPER_WARM_PCT = "vent_damper_warm_pct"
CONF_VENT_MAX_FAN_MODE = "vent_max_fan_mode"
CONF_MAX_VENT_SUPPLY_TEMP = "max_vent_supply_temp"
CONF_ECONOMIZER_TRIGGER_TEMP = "economizer_trigger_temp"
CONF_ECONOMIZER_DELTA_C = "economizer_delta_c"
CONF_TEMP_HYSTERESIS = "temp_hysteresis"
CONF_MIN_RUN_MINUTES = "min_run_minutes"
CONF_MIN_OFF_MINUTES = "min_off_minutes"
CONF_MIN_CYCLE_MINUTES = "min_cycle_minutes"  # Legacy alias
CONF_COLD_ALERT_TEMP = "cold_alert_temp"
CONF_MORNING_WARMUP_TRIGGER = "morning_warmup_trigger"
CONF_MORNING_WARMUP_TARGET = "morning_warmup_target"


class HvacTopology(StrEnum):
    """Supported HVAC hardware architectures."""

    DUCTED_ZONES = "ducted_zones"  # Master ducted controller + zone climates (iZone, AirTouch, MyAir)
    SINGLE_ZONE = "single_zone"  # Single thermostat / split system (Daikin, Sensibo, Ecobee, Nest)
    MULTI_SPLIT = "multi_split"  # Independent room split-system climate entities, no master


# Defaults
DEFAULT_HVAC_TOPOLOGY = HvacTopology.DUCTED_ZONES.value
DEFAULT_ZONE_ACTIVE_HVAC_MODE = "auto_detect"  # Picks heat_cool if zone supports it, else master mode
DEFAULT_DRY_RUN = True  # Safe default: observe/advise before active control
DEFAULT_AUTOMATION_ENABLED = True
DEFAULT_HAS_FRESH_AIR_INTAKE = False  # Most residential ducted/split HVACs are recirculating
DEFAULT_ENABLE_COMFORT_FAN = True
DEFAULT_ADAPTIVE_CO2_ENABLED = True
DEFAULT_ENABLE_FREE_PERIOD = True
DEFAULT_ENABLE_CHEAP_OVERNIGHT = False
DEFAULT_CHEAP_OVERNIGHT_INCLUDE_LIVING = False
DEFAULT_SOLAR_BANKING_LEAD_MINUTES = 180  # 3 hours before peak_start
DEFAULT_ENABLE_OVERNIGHT_HEATING = True
DEFAULT_ENABLE_MORNING_WARMUP = True
DEFAULT_OVERNIGHT_USE_STEPPED_CURVE = True
DEFAULT_OVERNIGHT_FLAT_TARGET = 20.0
DEFAULT_PEAK_ALLOW_GRID_COOLING = False
DEFAULT_GRID_INVERT_SIGN = False
DEFAULT_PRECOOL_LIVING_IN_FREE = False
DEFAULT_COOL_LIVING_IN_PEAK = False
DEFAULT_LIVING_DAY_BEDROOMS_NIGHT = False

DEFAULT_FREE_PERIOD_START = "12:00"
DEFAULT_FREE_PERIOD_END = "14:55"
DEFAULT_CHEAP_OVERNIGHT_START = "00:00"
DEFAULT_CHEAP_OVERNIGHT_END = "06:00"
DEFAULT_PEAK_START = "16:30"
DEFAULT_PEAK_END = "21:00"
DEFAULT_OVERNIGHT_START = "22:00"
DEFAULT_OVERNIGHT_END = "05:55"
DEFAULT_MORNING_WARMUP_START = "05:00"
DEFAULT_MORNING_WARMUP_END = "05:55"
DEFAULT_DAY_ZONE_START = "07:00"
DEFAULT_DAY_ZONE_END = "22:00"

DEFAULT_BASE_IDEAL_TEMP = 24.0
DEFAULT_FREE_COOL_FORECAST_THRESHOLD = 24.0
DEFAULT_FREE_COOL_TARGET = 20.0
DEFAULT_FREE_HEAT_FORECAST_THRESHOLD = 16.0
DEFAULT_FREE_HEAT_TARGET = 23.0
DEFAULT_CHEAP_OVERNIGHT_COOL_TARGET = 22.0
DEFAULT_CHEAP_OVERNIGHT_HEAT_TARGET = 21.0
DEFAULT_FREE_EARLY_START_MINUTES = 60
DEFAULT_FREE_EARLY_MIN_SOC = 50.0
DEFAULT_FREE_EARLY_MIN_USABLE_KWH = 0.0  # 0 = use free_early_min_soc (%)
DEFAULT_PV_SURPLUS_KW = 5.0
DEFAULT_PV_SURPLUS_EXIT_KW = 3.5
DEFAULT_PEAK_SOC_MIN = 57.0
DEFAULT_PEAK_SOC_ABUNDANT = 75.0
DEFAULT_PEAK_MAX_TEMP = 0.0  # 0 = disabled (strict peak protection); >0 sets emergency comfort ceiling °C
DEFAULT_BATTERY_RESERVE_SOC = 15.0
DEFAULT_HVAC_POWER_KW_DUCTED = 2.5
DEFAULT_HVAC_POWER_KW_SINGLE = 1.2
DEFAULT_HVAC_POWER_KW_MULTI = 1.8
DEFAULT_PROJECTED_SOC_MIN = 20.0
DEFAULT_PROJECTED_SOC_ABUNDANT = 45.0
DEFAULT_HIGH_USAGE_LIMIT_KW = 4.0
DEFAULT_HIGH_USAGE_DURATION_MIN = 30
DEFAULT_TARGET_CO2_PPM = 750.0
DEFAULT_TARGET_HUMIDITY_HOT = 55.0
DEFAULT_TARGET_HUMIDITY_MILD = 60.0
DEFAULT_MIN_VENT_TEMP_DAY = 18.0
DEFAULT_MIN_VENT_TEMP_NIGHT = 20.0
DEFAULT_VENT_DAMPER_MILD_PCT = 80
DEFAULT_VENT_DAMPER_WARM_PCT = 100
DEFAULT_VENT_MAX_FAN_MODE = "high"
DEFAULT_MAX_VENT_SUPPLY_TEMP = 27.5
DEFAULT_HOT_DUCT_BACKOFF_MINUTES = 30
DEFAULT_ECONOMIZER_TRIGGER_TEMP = 24.5
DEFAULT_ECONOMIZER_DELTA_C = 2.0
DEFAULT_TEMP_HYSTERESIS = 0.5
DEFAULT_MIN_RUN_MINUTES = 30
DEFAULT_MIN_OFF_MINUTES = 15
DEFAULT_MIN_CYCLE_MINUTES = 15
DEFAULT_COLD_ALERT_TEMP = 22.0
DEFAULT_MORNING_WARMUP_TRIGGER = 18.0
DEFAULT_MORNING_WARMUP_TARGET = 20.0

# Service names
SERVICE_FORCE_EVALUATE = "force_evaluate"
SERVICE_SET_OVERRIDE = "set_temporary_override"


class StrategyMode(StrEnum):
    """High-level active optimization strategy."""

    DISABLED = "disabled"
    MANUAL_OVERRIDE = "manual_override"
    HIGH_USAGE_SHUTOFF = "high_usage_shutoff"
    FREE_PERIOD_PRECOOL = "free_period_precool"
    FREE_PERIOD_PREHEAT = "free_period_preheat"
    CHEAP_OVERNIGHT_COOL = "cheap_overnight_cool"
    CHEAP_OVERNIGHT_HEAT = "cheap_overnight_heat"
    SOLAR_SURPLUS_COOL = "solar_surplus_cool"
    SOLAR_SURPLUS_HEAT = "solar_surplus_heat"
    SOLAR_THERMAL_BANK_COOL = "solar_thermal_bank_cool"
    SOLAR_THERMAL_BANK_HEAT = "solar_thermal_bank_heat"
    STANDARD_COMFORT_COOL = "standard_comfort_cool"
    STANDARD_COMFORT_HEAT = "standard_comfort_heat"
    PEAK_BATTERY_COOL = "peak_battery_cool"
    PEAK_BATTERY_PROTECT = "peak_battery_protect"
    PEAK_GRID_PROTECT = "peak_grid_protect"
    OVERNIGHT_HEAT = "overnight_heat"
    MORNING_WARMUP = "morning_warmup"
    ECONOMIZER_FREE_COOL = "economizer_free_cool"
    RESIDUAL_COLD_FLUSH = "residual_cold_flush"
    COMFORT_FAN_BREEZE = "comfort_fan_breeze"
    AIR_QUALITY_DRY = "air_quality_dry"
    AIR_QUALITY_VENT = "air_quality_vent"
    IDLE = "idle"


class EnergyTier(StrEnum):
    """Current electricity / energy abundance tier."""

    FREE_WINDOW = "free_window"
    CHEAP_OVERNIGHT = "cheap_overnight"
    SOLAR_SURPLUS = "solar_surplus"
    PEAK_ABUNDANT_BATTERY = "peak_abundant_battery"
    PEAK_MODERATE_BATTERY = "peak_moderate_battery"
    PEAK_LOW_BATTERY = "peak_low_battery"
    PEAK_GRID_ONLY = "peak_grid_only"
    OFF_PEAK_OVERNIGHT = "off_peak_overnight"
    STANDARD = "standard"
