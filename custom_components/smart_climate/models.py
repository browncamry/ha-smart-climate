"""Data models for the Smart Climate Optimizer engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time

from .const import (
    DEFAULT_ADAPTIVE_CO2_ENABLED,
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
    DEFAULT_HAS_FRESH_AIR_INTAKE,
    DEFAULT_HIGH_USAGE_DURATION_MIN,
    DEFAULT_HIGH_USAGE_LIMIT_KW,
    DEFAULT_HOT_DUCT_BACKOFF_MINUTES,
    DEFAULT_HVAC_POWER_KW_DUCTED,
    DEFAULT_HVAC_TOPOLOGY,
    DEFAULT_LIVING_DAY_BEDROOMS_NIGHT,
    DEFAULT_MAX_VENT_SUPPLY_TEMP,
    DEFAULT_MIN_CYCLE_MINUTES,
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
    DEFAULT_SOLAR_BANKING_LEAD_MINUTES,
    DEFAULT_TARGET_CO2_PPM,
    DEFAULT_TARGET_HUMIDITY_HOT,
    DEFAULT_TARGET_HUMIDITY_MILD,
    DEFAULT_TEMP_HYSTERESIS,
    DEFAULT_VENT_DAMPER_MILD_PCT,
    DEFAULT_VENT_DAMPER_WARM_PCT,
    DEFAULT_VENT_MAX_FAN_MODE,
    DEFAULT_ZONE_ACTIVE_HVAC_MODE,
    EnergyTier,
    HvacTopology,
    StrategyMode,
)


def parse_hhmm(value: str | time) -> time:
    """Parse HH:MM or HH:MM:SS string into a datetime.time."""
    if isinstance(value, time):
        return value
    parts = [int(p) for p in str(value).strip().split(":")]
    if len(parts) == 2:
        return time(parts[0], parts[1])
    if len(parts) >= 3:
        return time(parts[0], parts[1], parts[2])
    raise ValueError(f"Invalid time string: {value!r}")


@dataclass(frozen=True)
class OvernightHeatStep:
    """One time slice of the stepped overnight heating schedule."""

    start: time
    end: time
    target_temp_c: float


DEFAULT_OVERNIGHT_STEPS: tuple[OvernightHeatStep, ...] = (
    OvernightHeatStep(time(22, 0), time(0, 0), 19.0),
    OvernightHeatStep(time(0, 0), time(2, 0), 20.0),
    OvernightHeatStep(time(2, 0), time(3, 30), 20.5),
    OvernightHeatStep(time(3, 30), time(5, 55), 21.0),
)


@dataclass
class ZoneReading:
    """Current telemetry for a single HVAC zone or independent split unit."""

    entity_id: str
    role: str  # "bedroom" or "living"
    current_temp_c: float | None = None
    target_temp_c: float | None = None
    hvac_mode: str | None = None
    supported_hvac_modes: tuple[str, ...] = ()
    supported_fan_modes: tuple[str, ...] = ()


@dataclass
class ClimateSnapshot:
    """All inputs observed from Home Assistant at a single evaluation instant (SI: °C, kW, %)."""

    now: datetime
    main_hvac_mode: str | None = None
    main_fan_mode: str | None = None
    main_current_temp_c: float | None = None
    main_supported_hvac_modes: tuple[str, ...] = ()
    main_supported_fan_modes: tuple[str, ...] = ()
    zones: list[ZoneReading] = field(default_factory=list)

    # Energy & Solar (normalized to kW / %)
    pv_power_kw: float | None = None
    battery_soc_pct: float | None = None
    consumed_power_kw: float | None = None
    grid_import_kw: float | None = None

    # Outdoor & Weather (normalized to °C)
    outdoor_temp_c: float | None = None
    duct_temp_c: float | None = None  # Supply / in-duct air temp (auto-read from iZone supply_temperature)
    forecast_max_temp_c: float | None = None

    # Room environmental sensors (optional; lists allow multiple rooms)
    bedroom_temps_c: list[float] = field(default_factory=list)
    living_temps_c: list[float] = field(default_factory=list)
    co2_readings_ppm: list[float] = field(default_factory=list)
    humidity_readings_pct: list[float] = field(default_factory=list)


@dataclass
class ClimateConfig:
    """Engine configuration and live-tunable parameters."""

    # Topology & hardware capabilities
    hvac_topology: HvacTopology = field(default_factory=lambda: HvacTopology(DEFAULT_HVAC_TOPOLOGY))
    zone_active_hvac_mode: str = DEFAULT_ZONE_ACTIVE_HVAC_MODE
    has_battery: bool = True
    has_solar: bool = True

    # Feature toggles
    has_fresh_air_intake: bool = DEFAULT_HAS_FRESH_AIR_INTAKE
    enable_comfort_fan: bool = DEFAULT_ENABLE_COMFORT_FAN
    adaptive_co2_enabled: bool = DEFAULT_ADAPTIVE_CO2_ENABLED
    enable_free_period: bool = DEFAULT_ENABLE_FREE_PERIOD
    enable_cheap_overnight: bool = DEFAULT_ENABLE_CHEAP_OVERNIGHT
    cheap_overnight_include_living: bool = DEFAULT_CHEAP_OVERNIGHT_INCLUDE_LIVING
    enable_solar_banking: bool = False  # Auto-enabled for solar-only homes in coordinator
    solar_banking_lead_minutes: int = DEFAULT_SOLAR_BANKING_LEAD_MINUTES
    enable_overnight_heating: bool = DEFAULT_ENABLE_OVERNIGHT_HEATING
    enable_morning_warmup: bool = DEFAULT_ENABLE_MORNING_WARMUP
    overnight_use_stepped_curve: bool = DEFAULT_OVERNIGHT_USE_STEPPED_CURVE
    overnight_flat_target_c: float = DEFAULT_OVERNIGHT_FLAT_TARGET
    peak_allow_grid_cooling: bool = DEFAULT_PEAK_ALLOW_GRID_COOLING
    precool_living_in_free: bool = DEFAULT_PRECOOL_LIVING_IN_FREE
    cool_living_in_peak: bool = DEFAULT_COOL_LIVING_IN_PEAK
    living_day_bedrooms_night: bool = DEFAULT_LIVING_DAY_BEDROOMS_NIGHT

    # Time windows
    free_period_start: time = field(default_factory=lambda: parse_hhmm(DEFAULT_FREE_PERIOD_START))
    free_period_end: time = field(default_factory=lambda: parse_hhmm(DEFAULT_FREE_PERIOD_END))
    cheap_overnight_start: time = field(
        default_factory=lambda: parse_hhmm(DEFAULT_CHEAP_OVERNIGHT_START)
    )
    cheap_overnight_end: time = field(
        default_factory=lambda: parse_hhmm(DEFAULT_CHEAP_OVERNIGHT_END)
    )
    peak_start: time = field(default_factory=lambda: parse_hhmm(DEFAULT_PEAK_START))
    peak_end: time = field(default_factory=lambda: parse_hhmm(DEFAULT_PEAK_END))
    overnight_start: time = field(default_factory=lambda: parse_hhmm(DEFAULT_OVERNIGHT_START))
    overnight_end: time = field(default_factory=lambda: parse_hhmm(DEFAULT_OVERNIGHT_END))
    morning_warmup_start: time = field(
        default_factory=lambda: parse_hhmm(DEFAULT_MORNING_WARMUP_START)
    )
    morning_warmup_end: time = field(default_factory=lambda: parse_hhmm(DEFAULT_MORNING_WARMUP_END))
    day_zone_start: time = field(default_factory=lambda: parse_hhmm(DEFAULT_DAY_ZONE_START))
    day_zone_end: time = field(default_factory=lambda: parse_hhmm(DEFAULT_DAY_ZONE_END))

    # Relative temperature & thermal banking
    base_ideal_temp_c: float = DEFAULT_BASE_IDEAL_TEMP
    free_cool_forecast_threshold_c: float = DEFAULT_FREE_COOL_FORECAST_THRESHOLD
    free_cool_target_c: float = DEFAULT_FREE_COOL_TARGET
    free_heat_forecast_threshold_c: float = DEFAULT_FREE_HEAT_FORECAST_THRESHOLD
    free_heat_target_c: float = DEFAULT_FREE_HEAT_TARGET
    cheap_overnight_cool_target_c: float = DEFAULT_CHEAP_OVERNIGHT_COOL_TARGET
    cheap_overnight_heat_target_c: float = DEFAULT_CHEAP_OVERNIGHT_HEAT_TARGET
    free_early_start_minutes: int = DEFAULT_FREE_EARLY_START_MINUTES
    free_early_min_soc_pct: float = DEFAULT_FREE_EARLY_MIN_SOC
    free_early_min_usable_kwh: float = DEFAULT_FREE_EARLY_MIN_USABLE_KWH

    # Solar & battery
    pv_surplus_kw: float = DEFAULT_PV_SURPLUS_KW
    pv_surplus_exit_kw: float = DEFAULT_PV_SURPLUS_EXIT_KW
    peak_soc_min_pct: float = DEFAULT_PEAK_SOC_MIN
    peak_soc_abundant_pct: float = DEFAULT_PEAK_SOC_ABUNDANT
    peak_max_temp_c: float = DEFAULT_PEAK_MAX_TEMP  # 0 = off; >0 overrides peak protect above ceiling
    battery_capacity_kwh: float | None = None  # Optional; enables kWh & projected-SOC budgeting
    battery_reserve_soc_pct: float = DEFAULT_BATTERY_RESERVE_SOC
    hvac_power_kw: float = DEFAULT_HVAC_POWER_KW_DUCTED
    projected_soc_min_pct: float = DEFAULT_PROJECTED_SOC_MIN
    projected_soc_abundant_pct: float = DEFAULT_PROJECTED_SOC_ABUNDANT
    high_usage_limit_kw: float = DEFAULT_HIGH_USAGE_LIMIT_KW
    high_usage_duration_min: int = DEFAULT_HIGH_USAGE_DURATION_MIN

    # Air quality & economizer
    target_co2_ppm: float = DEFAULT_TARGET_CO2_PPM
    co2_hysteresis_ppm: float = 80.0
    target_humidity_hot_pct: float = DEFAULT_TARGET_HUMIDITY_HOT
    target_humidity_mild_pct: float = DEFAULT_TARGET_HUMIDITY_MILD
    humidity_hysteresis_pct: float = 4.0
    min_vent_temp_day_c: float = DEFAULT_MIN_VENT_TEMP_DAY
    min_vent_temp_night_c: float = DEFAULT_MIN_VENT_TEMP_NIGHT
    vent_damper_mild_pct: int = DEFAULT_VENT_DAMPER_MILD_PCT
    vent_damper_warm_pct: int = DEFAULT_VENT_DAMPER_WARM_PCT
    vent_max_fan_mode: str = DEFAULT_VENT_MAX_FAN_MODE
    max_vent_supply_temp_c: float = DEFAULT_MAX_VENT_SUPPLY_TEMP
    hot_duct_backoff_minutes: int = DEFAULT_HOT_DUCT_BACKOFF_MINUTES
    economizer_trigger_temp_c: float = DEFAULT_ECONOMIZER_TRIGGER_TEMP
    economizer_delta_c: float = DEFAULT_ECONOMIZER_DELTA_C

    # Control dynamics
    temp_hysteresis_c: float = DEFAULT_TEMP_HYSTERESIS
    min_run_minutes: int = DEFAULT_MIN_RUN_MINUTES
    min_off_minutes: int = DEFAULT_MIN_OFF_MINUTES
    min_cycle_minutes: int | None = None  # Legacy override if explicitly passed

    # Overnight & alerts
    overnight_steps: tuple[OvernightHeatStep, ...] = DEFAULT_OVERNIGHT_STEPS
    morning_warmup_trigger_c: float = DEFAULT_MORNING_WARMUP_TRIGGER
    morning_warmup_target_c: float = DEFAULT_MORNING_WARMUP_TARGET
    cold_alert_temp_c: float = DEFAULT_COLD_ALERT_TEMP


@dataclass
class EngineState:
    """Mutable state carried across evaluations for hysteresis and protection timers."""

    last_strategy: StrategyMode = StrategyMode.IDLE
    last_commanded_hvac_mode: str | None = None
    last_mode_change_at: datetime | None = None
    last_compressor_off_at: datetime | None = None
    last_active_zone_ids: tuple[str, ...] = ()
    high_usage_since: datetime | None = None
    early_free_active: bool = False
    solar_surplus_active: bool = False
    peak_partial_solar_active: bool = False
    ventilation_active: bool = False
    comfort_fan_active: bool = False
    dry_active: bool = False
    economizer_active: bool = False
    fan_only_started_at: datetime | None = None
    hot_duct_backoff_until: datetime | None = None
    last_cool_ended_at: datetime | None = None
    cold_alert_latched: bool = False
    last_alert_reset_date: date | None = None
    override_until: datetime | None = None


@dataclass(frozen=True)
class ZoneCommand:
    """Desired command for a single HVAC zone or independent split unit."""

    entity_id: str
    hvac_mode: str  # e.g., "heat_cool", "cool", "heat", "dry", "fan_only", or "off"
    target_temp_c: float | None = None
    fan_mode: str | None = None


@dataclass(frozen=True)
class ClimateDecision:
    """Complete output of one intelligence evaluation cycle."""

    strategy: StrategyMode
    energy_tier: EnergyTier
    recommended_hvac_mode: str  # "off", "cool", "heat", "dry", "fan_only"
    recommended_fan_mode: str | None
    ideal_temp_c: float
    effective_target_temp_c: float | None
    zone_commands: tuple[ZoneCommand, ...] = ()
    damper_max_pct: int | None = None
    damper_min_pct: int | None = None

    # Diagnostic flags for HA binary sensors & UI
    free_period_active: bool = False
    solar_surplus_active: bool = False
    economizer_available: bool = False
    high_usage_guard_active: bool = False
    hot_duct_protection_active: bool = False
    cold_room_alert: bool = False
    cycle_guard_held: bool = False

    # Battery energy budgeting diagnostics (populated when battery_capacity_kwh is configured)
    usable_battery_kwh: float | None = None
    projected_end_of_peak_soc_pct: float | None = None
    estimated_battery_hvac_runtime_h: float | None = None

    # Human-readable explanation
    reason: str = ""
    diagnostics: dict[str, object] = field(default_factory=dict)
