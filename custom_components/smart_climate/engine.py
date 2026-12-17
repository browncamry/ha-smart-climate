"""Pure, Home-Assistant-independent climate optimization engine.

Implements a deterministic priority state machine with hysteresis and
anti-short-cycling protection across ducted/zoned, single-zone, and
multi-split HVAC architectures.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, time, timedelta

from .const import EnergyTier, HvacTopology, StrategyMode
from .models import (
    ClimateConfig,
    ClimateDecision,
    ClimateSnapshot,
    EngineState,
    ZoneCommand,
    ZoneReading,
)

COMPRESSOR_MODES: frozenset[str] = frozenset({"cool", "heat", "dry", "heat_cool"})
TIMED_WINDOW_STRATEGIES: frozenset[StrategyMode] = frozenset(
    {
        StrategyMode.FREE_PERIOD_PRECOOL,
        StrategyMode.FREE_PERIOD_PREHEAT,
        StrategyMode.CHEAP_OVERNIGHT_COOL,
        StrategyMode.CHEAP_OVERNIGHT_HEAT,
        StrategyMode.SOLAR_THERMAL_BANK_COOL,
        StrategyMode.SOLAR_THERMAL_BANK_HEAT,
        StrategyMode.OVERNIGHT_HEAT,
        StrategyMode.MORNING_WARMUP,
    }
)


def in_time_window(current: time, start: time, end: time) -> bool:
    """Return True if current time falls within [start, end), supporting midnight wrap."""
    if start == end:
        return True
    if start < end:
        return start <= current < end
    if end == time(0, 0):
        return current >= start
    return current >= start or current < end


def _hours_between(start: time, end: time) -> float:
    """Return positive fractional hours from start to end, wrapping across midnight if needed."""
    start_sec = start.hour * 3600 + start.minute * 60 + start.second
    end_sec = end.hour * 3600 + end.minute * 60 + end.second
    diff = end_sec - start_sec
    if diff < 0:
        diff += 86400
    return diff / 3600.0


def _subtract_minutes(target: time, minutes: int) -> time:
    """Subtract minutes from a time-of-day, wrapping cleanly across midnight."""
    total_min = (target.hour * 60 + target.minute - minutes) % 1440
    return time(total_min // 60, total_min % 60, target.second)


class SmartClimateEngine:
    """Stateful decision engine for energy-efficient HVAC control."""

    def __init__(self, config: ClimateConfig, state: EngineState | None = None) -> None:
        self.config = config
        self.state = state if state is not None else EngineState()

    def update_config(self, config: ClimateConfig) -> None:
        """Replace runtime configuration without losing hysteresis state."""
        self.config = config

    def set_override(self, until: datetime | None) -> None:
        """Pause automated decisions until the given timestamp (or clear if None)."""
        self.state.override_until = until

    def evaluate(self, snapshot: ClimateSnapshot) -> ClimateDecision:
        """Evaluate current telemetry and return the optimal HVAC decision."""
        now = snapshot.now
        now_t = now.time()
        cfg = self.config
        st = self.state

        # 1. Daily alert latch reset (07:00) & overnight cold-room check (00:00-06:00)
        self._update_cold_alert(snapshot)
        cold_alert_active = st.cold_alert_latched and in_time_window(now_t, time(0, 0), time(6, 0))

        # 2. Time windows & energy state
        free_active = cfg.enable_free_period and in_time_window(
            now_t, cfg.free_period_start, cfg.free_period_end
        )
        cheap_overnight_active = cfg.enable_cheap_overnight and in_time_window(
            now_t, cfg.cheap_overnight_start, cfg.cheap_overnight_end
        )
        peak_active = in_time_window(now_t, cfg.peak_start, cfg.peak_end)
        overnight_active = in_time_window(now_t, cfg.overnight_start, cfg.overnight_end)
        night_quiet = in_time_window(now_t, time(0, 0), time(6, 0))
        day_zone_active = in_time_window(now_t, cfg.day_zone_start, cfg.day_zone_end)
        post_peak_evening_solar_only = (
            cfg.has_solar
            and not cfg.has_battery
            and not peak_active
            and cfg.peak_end != time(0, 0)
            and in_time_window(now_t, cfg.peak_end, time(0, 0))
        )

        solar_surplus = self._update_solar_surplus(snapshot.pv_power_kw) if cfg.has_solar else False
        usable_kwh, projected_soc_pct, est_runtime_h = self._compute_battery_budget(
            snapshot=snapshot,
            peak_active=peak_active,
        )
        early_free_active, early_free_note = self._check_early_free_period(
            snapshot=snapshot,
            free_active=free_active,
            usable_kwh=usable_kwh,
        )
        energy_tier = self._classify_energy_tier(
            free_active=free_active,
            cheap_overnight_active=cheap_overnight_active,
            solar_surplus=solar_surplus,
            peak_active=peak_active,
            overnight_active=overnight_active,
            battery_soc=snapshot.battery_soc_pct,
            usable_kwh=usable_kwh,
            projected_soc=projected_soc_pct,
        )
        ideal_temp = self._calculate_ideal_temp(
            free_active=free_active or early_free_active,
            cheap_overnight_active=cheap_overnight_active,
            solar_surplus=solar_surplus,
            peak_active=peak_active,
            post_peak_evening_solar_only=post_peak_evening_solar_only,
            forecast_max=snapshot.forecast_max_temp_c,
        )

        # Aggregate room temperatures across zones, room sensors, and single-zone main thermostat
        bedroom_temps = self._collect_temps(snapshot, role="bedroom")
        living_temps = self._collect_temps(snapshot, role="living")
        all_indoor_temps = list(bedroom_temps) + list(living_temps)
        if snapshot.main_current_temp_c is not None:
            all_indoor_temps.append(snapshot.main_current_temp_c)

        max_indoor = max(all_indoor_temps) if all_indoor_temps else None
        min_indoor = min(all_indoor_temps) if all_indoor_temps else None
        max_bedroom = max(bedroom_temps) if bedroom_temps else max_indoor
        min_bedroom = min(bedroom_temps) if bedroom_temps else (
            min(all_indoor_temps) if all_indoor_temps else None
        )
        min_living = min(living_temps) if living_temps else None
        max_living = max(living_temps) if living_temps else None

        # Check economizer availability & supply/in-duct temperature safety
        min_vent_temp = cfg.min_vent_temp_night_c if night_quiet else cfg.min_vent_temp_day_c
        economizer_available = self._is_economizer_available(
            max_indoor=max_indoor,
            outdoor_temp=snapshot.outdoor_temp_c,
            min_vent_temp=min_vent_temp,
        )
        ref_temp_for_duct = max_bedroom if max_bedroom is not None else max_indoor
        hot_duct_blocked, hot_duct_reason = self._check_duct_safety(
            snapshot=snapshot,
            ref_temp=ref_temp_for_duct,
        )

        # Track sustained high grid import / consumption during peak hours
        high_usage_tripped, effective_import_kw = self._update_high_usage_guard(
            snapshot=snapshot,
            peak_active=peak_active,
        )

        base_flags: dict[str, object] = {
            "energy_tier": energy_tier,
            "ideal_temp_c": ideal_temp,
            "free_period_active": free_active,
            "solar_surplus_active": solar_surplus,
            "economizer_available": economizer_available,
            "high_usage_guard_active": high_usage_tripped,
            "hot_duct_protection_active": hot_duct_blocked,
            "cold_room_alert": cold_alert_active,
            "usable_battery_kwh": usable_kwh,
            "projected_end_of_peak_soc_pct": projected_soc_pct,
            "estimated_battery_hvac_runtime_h": est_runtime_h,
        }
        diag = {
            "hvac_topology": cfg.hvac_topology.value,
            "pv_power_kw": snapshot.pv_power_kw,
            "battery_soc_pct": snapshot.battery_soc_pct,
            "battery_capacity_kwh": cfg.battery_capacity_kwh,
            "usable_battery_kwh": usable_kwh,
            "projected_end_of_peak_soc_pct": projected_soc_pct,
            "estimated_battery_hvac_runtime_h": est_runtime_h,
            "effective_import_kw": effective_import_kw,
            "outdoor_temp_c": snapshot.outdoor_temp_c,
            "duct_temp_c": snapshot.duct_temp_c,
            "hot_duct_reason": hot_duct_reason,
            "early_free_active": early_free_active,
            "cheap_overnight_active": cheap_overnight_active,
            "day_zone_active": day_zone_active,
            "forecast_max_temp_c": snapshot.forecast_max_temp_c,
            "max_indoor_temp_c": max_indoor,
            "max_bedroom_temp_c": max_bedroom,
            "min_bedroom_temp_c": min_bedroom,
            "min_living_temp_c": min_living,
            "max_co2_ppm": max(snapshot.co2_readings_ppm) if snapshot.co2_readings_ppm else None,
            "max_humidity_pct": (
                max(snapshot.humidity_readings_pct) if snapshot.humidity_readings_pct else None
            ),
        }

        # 3. Respect temporary manual override
        if st.override_until is not None:
            if now < st.override_until:
                return ClimateDecision(
                    strategy=StrategyMode.MANUAL_OVERRIDE,
                    recommended_hvac_mode=snapshot.main_hvac_mode or "off",
                    recommended_fan_mode=snapshot.main_fan_mode,
                    effective_target_temp_c=None,
                    reason=f"Manual override active until {st.override_until.strftime('%H:%M')}",
                    diagnostics=diag,
                    **base_flags,
                )
            st.override_until = None

        # 4. Priority 1: High Grid Import / Consumption Shutoff during Peak
        if high_usage_tripped:
            decision = ClimateDecision(
                strategy=StrategyMode.HIGH_USAGE_SHUTOFF,
                recommended_hvac_mode="off",
                recommended_fan_mode=None,
                effective_target_temp_c=None,
                zone_commands=self._all_zones_off(snapshot.zones),
                damper_min_pct=0,
                reason=(
                    f"Sustained high peak usage ({effective_import_kw:.1f} kW > "
                    f"{cfg.high_usage_limit_kw:.1f} kW for {cfg.high_usage_duration_min} min); "
                    "shutting HVAC off"
                ),
                diagnostics=diag,
                **base_flags,
            )
            return self._finalize(decision, snapshot, bypass_cycle_guard=True)

        # 5. Priority 2: Free Energy Period Thermal Banking (or battery-backed early start)
        if free_active or early_free_active:
            free_decision = self._evaluate_free_period(
                snapshot=snapshot,
                base_flags=base_flags,
                diag=diag,
                early_note=early_free_note if early_free_active else None,
            )
            if free_decision is not None:
                return self._finalize(free_decision, snapshot, bypass_cycle_guard=True)

        # 5b. Priority 2b: Cheap Overnight / EV Night-Saver Comfort (maximum comfort, ignore PV/SOC)
        if cheap_overnight_active:
            cheap_decision = self._evaluate_cheap_overnight(
                snapshot=snapshot,
                max_indoor=max_indoor,
                min_indoor=min_indoor,
                max_bedroom=max_bedroom,
                min_bedroom=min_bedroom,
                base_flags=base_flags,
                diag=diag,
            )
            if cheap_decision is not None:
                return self._finalize(cheap_decision, snapshot)

        # 6. Priority 3: Pre-Peak Solar Thermal Banking, Solar Surplus, or Standard Off-Peak Comfort
        if not peak_active and (not overnight_active or post_peak_evening_solar_only):
            if solar_surplus and not overnight_active:
                bank_decision = self._evaluate_pre_peak_solar_banking(
                    snapshot=snapshot,
                    base_flags=base_flags,
                    diag=diag,
                )
                if bank_decision is not None:
                    return self._finalize(bank_decision, snapshot, bypass_cycle_guard=True)

                solar_decision = self._evaluate_solar_surplus(
                    snapshot=snapshot,
                    ideal_temp=ideal_temp,
                    max_indoor=max_indoor,
                    day_zone_active=day_zone_active,
                    base_flags=base_flags,
                    diag=diag,
                )
                if solar_decision is not None:
                    return self._finalize(solar_decision, snapshot)
            elif not cfg.has_solar or post_peak_evening_solar_only:
                offpeak_decision = self._evaluate_standard_offpeak(
                    snapshot=snapshot,
                    ideal_temp=ideal_temp,
                    max_indoor=max_indoor,
                    min_indoor=min_indoor,
                    day_zone_active=day_zone_active,
                    base_flags=base_flags,
                    diag=diag,
                    allow_heating=not overnight_active,
                    include_living=not overnight_active,
                )
                if offpeak_decision is not None:
                    return self._finalize(offpeak_decision, snapshot)

        # 7. Priority 4: Peak-Hour Battery/Grid-Aware Cooling
        peak_blocked_reason: str | None = None
        if peak_active:
            peak_decision, peak_blocked_reason = self._evaluate_peak_cooling(
                snapshot=snapshot,
                ideal_temp=ideal_temp,
                max_indoor=max_indoor,
                solar_surplus=solar_surplus,
                usable_kwh=usable_kwh,
                projected_soc=projected_soc_pct,
                day_zone_active=day_zone_active,
                base_flags=base_flags,
                diag=diag,
            )
            if peak_decision is not None:
                return self._finalize(peak_decision, snapshot)
        else:
            st.peak_partial_solar_active = False

        # 8. Priority 5: Overnight Stepped/Flat Heating & 5 AM Living Warm-Up
        if overnight_active and cfg.enable_overnight_heating:
            heat_decision = self._evaluate_overnight_heating(
                snapshot=snapshot,
                min_bedroom=min_bedroom,
                min_living=min_living,
                base_flags=base_flags,
                diag=diag,
            )
            if heat_decision is not None:
                return self._finalize(heat_decision, snapshot)

        # 9. Priority 6: Residual Cold Flush, Economizer, Dehumidification, CO2 & Comfort Fan
        aq_decision = self._evaluate_economizer_and_air_quality(
            snapshot=snapshot,
            max_indoor=max_indoor,
            min_indoor=min_indoor,
            max_bedroom=max_bedroom,
            min_vent_temp=min_vent_temp,
            night_quiet=night_quiet,
            peak_active=peak_active,
            economizer_available=economizer_available,
            hot_duct_blocked=hot_duct_blocked,
            usable_kwh=usable_kwh,
            projected_soc=projected_soc_pct,
            base_flags=base_flags,
            diag=diag,
        )
        if aq_decision is not None:
            bypass_for_flush = (
                aq_decision.strategy == StrategyMode.RESIDUAL_COLD_FLUSH
                and st.last_strategy in TIMED_WINDOW_STRATEGIES
            )
            return self._finalize(aq_decision, snapshot, bypass_cycle_guard=bypass_for_flush)

        # 10. Default Idle / Peak Protection
        peak_ref_temp = (
            max_living
            if (cfg.living_day_bedrooms_night and day_zone_active and max_living is not None)
            else max_bedroom
        )
        if peak_blocked_reason is not None and peak_ref_temp is not None and peak_ref_temp > ideal_temp:
            strategy = (
                StrategyMode.PEAK_BATTERY_PROTECT
                if cfg.has_battery
                else StrategyMode.PEAK_GRID_PROTECT
            )
            decision = ClimateDecision(
                strategy=strategy,
                recommended_hvac_mode="off",
                recommended_fan_mode=None,
                effective_target_temp_c=ideal_temp,
                zone_commands=self._all_zones_off(snapshot.zones),
                damper_min_pct=0,
                reason=peak_blocked_reason,
                diagnostics=diag,
                **base_flags,
            )
        else:
            idle_reason = "Indoor comfort and air quality within targets; HVAC idle"
            if hot_duct_blocked and hot_duct_reason:
                idle_reason += f" ({hot_duct_reason})"
            elif (
                economizer_available
                and not cfg.has_fresh_air_intake
                and snapshot.outdoor_temp_c is not None
                and max_indoor is not None
            ):
                delta = max_indoor - snapshot.outdoor_temp_c
                idle_reason += (
                    f" (Tip: outdoor {snapshot.outdoor_temp_c:.1f}°C is {delta:.1f}°C cooler "
                    "— open windows for free cooling)"
                )
            decision = ClimateDecision(
                strategy=StrategyMode.IDLE,
                recommended_hvac_mode="off",
                recommended_fan_mode=None,
                effective_target_temp_c=None,
                zone_commands=(
                    self._all_zones_off(snapshot.zones)
                    if cfg.hvac_topology == HvacTopology.MULTI_SPLIT
                    else ()
                ),
                damper_min_pct=0,
                reason=idle_reason,
                diagnostics=diag,
                **base_flags,
            )

        exiting_timed_window = st.last_strategy in TIMED_WINDOW_STRATEGIES
        return self._finalize(decision, snapshot, bypass_cycle_guard=exiting_timed_window)

    # ------------------------------------------------------------------
    # Sub-evaluators
    # ------------------------------------------------------------------

    def _evaluate_free_period(
        self,
        snapshot: ClimateSnapshot,
        base_flags: dict[str, object],
        diag: dict[str, object],
        early_note: str | None = None,
    ) -> ClimateDecision | None:
        cfg = self.config
        forecast = snapshot.forecast_max_temp_c
        if forecast is None:
            return None

        prefix = f"Early free-period thermal banking ({early_note})" if early_note else "Free energy thermal banking"

        if forecast > cfg.free_cool_forecast_threshold_c:
            zone_cmds: list[ZoneCommand] = []
            for z in snapshot.zones:
                if z.role == "bedroom" or cfg.precool_living_in_free:
                    zone_cmds.append(
                        ZoneCommand(
                            z.entity_id,
                            self._resolve_zone_mode(z, "cool"),
                            cfg.free_cool_target_c,
                            fan_mode="auto" if cfg.hvac_topology == HvacTopology.MULTI_SPLIT else None,
                        )
                    )
                else:
                    zone_cmds.append(ZoneCommand(z.entity_id, "off", None))
            return ClimateDecision(
                strategy=StrategyMode.FREE_PERIOD_PRECOOL,
                recommended_hvac_mode="cool",
                recommended_fan_mode="auto",
                effective_target_temp_c=cfg.free_cool_target_c,
                zone_commands=tuple(zone_cmds),
                reason=(
                    f"{prefix}: forecast max {forecast:.1f}°C > "
                    f"{cfg.free_cool_forecast_threshold_c:.1f}°C; pre-cooling to "
                    f"{cfg.free_cool_target_c:.1f}°C"
                ),
                diagnostics=diag,
                **base_flags,
            )

        if forecast < cfg.free_heat_forecast_threshold_c:
            zone_cmds = [
                ZoneCommand(
                    z.entity_id,
                    self._resolve_zone_mode(z, "heat"),
                    cfg.free_heat_target_c,
                    fan_mode="auto" if cfg.hvac_topology == HvacTopology.MULTI_SPLIT else None,
                )
                for z in snapshot.zones
            ]
            return ClimateDecision(
                strategy=StrategyMode.FREE_PERIOD_PREHEAT,
                recommended_hvac_mode="heat",
                recommended_fan_mode="auto",
                effective_target_temp_c=cfg.free_heat_target_c,
                zone_commands=tuple(zone_cmds),
                reason=(
                    f"{prefix}: forecast max {forecast:.1f}°C < "
                    f"{cfg.free_heat_forecast_threshold_c:.1f}°C; pre-heating house to "
                    f"{cfg.free_heat_target_c:.1f}°C"
                ),
                diagnostics=diag,
                **base_flags,
            )

        return None

    def _evaluate_cheap_overnight(
        self,
        snapshot: ClimateSnapshot,
        max_indoor: float | None,
        min_indoor: float | None,
        max_bedroom: float | None,
        min_bedroom: float | None,
        base_flags: dict[str, object],
        diag: dict[str, object],
    ) -> ClimateDecision | None:
        """Run full-comfort cooling or heating during cheap overnight / EV night-saver hours."""
        cfg = self.config
        st = self.state
        cool_target = cfg.cheap_overnight_cool_target_c
        heat_target = cfg.cheap_overnight_heat_target_c

        if cool_target > heat_target:
            hyst = min(cfg.temp_hysteresis_c, (cool_target - heat_target) / 2.0)
            cool_enter, cool_exit = cool_target, cool_target - hyst
            heat_enter, heat_exit = heat_target, heat_target + hyst
        else:
            cool_enter, cool_exit = cool_target + 0.5, cool_target
            heat_enter, heat_exit = heat_target - 0.5, heat_target

        was_cooling = st.last_strategy == StrategyMode.CHEAP_OVERNIGHT_COOL
        was_heating = st.last_strategy == StrategyMode.CHEAP_OVERNIGHT_HEAT
        cool_thresh = cool_exit if was_cooling else cool_enter
        heat_thresh = heat_exit if was_heating else heat_enter
        window_str = (
            f"{cfg.cheap_overnight_start.strftime('%H:%M')}-"
            f"{cfg.cheap_overnight_end.strftime('%H:%M')}"
        )

        # Single-zone or no explicit zone entities
        if cfg.hvac_topology == HvacTopology.SINGLE_ZONE or not snapshot.zones:
            if (
                max_indoor is not None
                and max_indoor > cool_thresh
                and (not was_heating or max_indoor > cool_enter)
            ):
                return ClimateDecision(
                    strategy=StrategyMode.CHEAP_OVERNIGHT_COOL,
                    recommended_hvac_mode="cool",
                    recommended_fan_mode="auto",
                    effective_target_temp_c=cool_target,
                    reason=(
                        f"Overnight sleep comfort priority ({window_str}): cooling indoor "
                        f"{max_indoor:.1f}°C -> {cool_target:.1f}°C"
                    ),
                    diagnostics=diag,
                    **base_flags,
                )
            if min_indoor is not None and min_indoor < heat_thresh:
                return ClimateDecision(
                    strategy=StrategyMode.CHEAP_OVERNIGHT_HEAT,
                    recommended_hvac_mode="heat",
                    recommended_fan_mode="auto",
                    effective_target_temp_c=heat_target,
                    reason=(
                        f"Overnight sleep comfort priority ({window_str}): heating indoor "
                        f"{min_indoor:.1f}°C -> {heat_target:.1f}°C"
                    ),
                    diagnostics=diag,
                    **base_flags,
                )
            return None

        # Multi-zone ducted or multi-split
        def _zone_temp(z: ZoneReading, for_cool: bool) -> float | None:
            if z.current_temp_c is not None:
                return z.current_temp_c
            if z.role == "bedroom":
                return max_bedroom if for_cool else min_bedroom
            return max_indoor if for_cool else min_indoor

        # If currently heating, finish warming cold zones before considering cooling
        if was_heating:
            active_heat: list[str] = []
            heat_cmds: list[ZoneCommand] = []
            for z in snapshot.zones:
                eligible = z.role == "bedroom" or cfg.cheap_overnight_include_living
                z_temp = _zone_temp(z, for_cool=False)
                if eligible and z_temp is not None and z_temp < heat_thresh:
                    active_heat.append(z.entity_id)
                    heat_cmds.append(
                        ZoneCommand(
                            z.entity_id,
                            self._resolve_zone_mode(z, "heat"),
                            heat_target,
                            fan_mode="auto" if cfg.hvac_topology == HvacTopology.MULTI_SPLIT else None,
                        )
                    )
                else:
                    heat_cmds.append(ZoneCommand(z.entity_id, "off", None))
            if active_heat:
                return ClimateDecision(
                    strategy=StrategyMode.CHEAP_OVERNIGHT_HEAT,
                    recommended_hvac_mode="heat",
                    recommended_fan_mode="auto",
                    effective_target_temp_c=heat_target,
                    zone_commands=tuple(heat_cmds),
                    reason=(
                        f"Overnight sleep comfort priority ({window_str}): heating "
                        f"{len(active_heat)} zone(s) to {heat_target:.1f}°C"
                    ),
                    diagnostics=diag,
                    **base_flags,
                )

        # Cooling check across eligible zones
        active_cool: list[str] = []
        cool_cmds: list[ZoneCommand] = []
        for z in snapshot.zones:
            eligible = z.role == "bedroom" or cfg.cheap_overnight_include_living
            z_temp = _zone_temp(z, for_cool=True)
            if eligible and z_temp is not None and z_temp > cool_thresh:
                active_cool.append(z.entity_id)
                cool_cmds.append(
                    ZoneCommand(
                        z.entity_id,
                        self._resolve_zone_mode(z, "cool"),
                        cool_target,
                        fan_mode="auto" if cfg.hvac_topology == HvacTopology.MULTI_SPLIT else None,
                    )
                )
            else:
                cool_cmds.append(ZoneCommand(z.entity_id, "off", None))
        if active_cool:
            return ClimateDecision(
                strategy=StrategyMode.CHEAP_OVERNIGHT_COOL,
                recommended_hvac_mode="cool",
                recommended_fan_mode="auto",
                effective_target_temp_c=cool_target,
                zone_commands=tuple(cool_cmds),
                reason=(
                    f"Overnight sleep comfort priority ({window_str}): cooling "
                    f"{len(active_cool)} zone(s) to {cool_target:.1f}°C"
                ),
                diagnostics=diag,
                **base_flags,
            )

        # Heating check across eligible zones
        active_heat = []
        heat_cmds = []
        for z in snapshot.zones:
            eligible = z.role == "bedroom" or cfg.cheap_overnight_include_living
            z_temp = _zone_temp(z, for_cool=False)
            if eligible and z_temp is not None and z_temp < heat_thresh:
                active_heat.append(z.entity_id)
                heat_cmds.append(
                    ZoneCommand(
                        z.entity_id,
                        self._resolve_zone_mode(z, "heat"),
                        heat_target,
                        fan_mode="auto" if cfg.hvac_topology == HvacTopology.MULTI_SPLIT else None,
                    )
                )
            else:
                heat_cmds.append(ZoneCommand(z.entity_id, "off", None))
        if active_heat:
            return ClimateDecision(
                strategy=StrategyMode.CHEAP_OVERNIGHT_HEAT,
                recommended_hvac_mode="heat",
                recommended_fan_mode="auto",
                effective_target_temp_c=heat_target,
                zone_commands=tuple(heat_cmds),
                reason=(
                    f"Overnight sleep comfort priority ({window_str}): heating "
                    f"{len(active_heat)} zone(s) to {heat_target:.1f}°C"
                ),
                diagnostics=diag,
                **base_flags,
            )

        return None

    def _evaluate_pre_peak_solar_banking(
        self,
        snapshot: ClimateSnapshot,
        base_flags: dict[str, object],
        diag: dict[str, object],
    ) -> ClimateDecision | None:
        """Use excess rooftop PV before peak hours to bank cooling/heating (house as thermal battery)."""
        cfg = self.config
        if not cfg.enable_solar_banking or cfg.solar_banking_lead_minutes <= 0:
            return None

        # Never pull paid grid power when banking on solar
        if snapshot.grid_import_kw is not None and snapshot.grid_import_kw > 0.5:
            return None

        # If a solar+battery home opts in, fill the home battery first (>= 90% SOC)
        if (
            cfg.has_battery
            and snapshot.battery_soc_pct is not None
            and snapshot.battery_soc_pct < 90.0
        ):
            return None

        bank_start = _subtract_minutes(cfg.peak_start, cfg.solar_banking_lead_minutes)
        if not in_time_window(snapshot.now.time(), bank_start, cfg.peak_start):
            return None

        forecast = snapshot.forecast_max_temp_c
        if forecast is None:
            return None

        peak_str = cfg.peak_start.strftime("%H:%M")
        pv_str = f"{snapshot.pv_power_kw:.1f} kW PV" if snapshot.pv_power_kw is not None else "solar surplus"

        if forecast > cfg.free_cool_forecast_threshold_c:
            zone_cmds = [
                ZoneCommand(
                    z.entity_id,
                    self._resolve_zone_mode(z, "cool"),
                    cfg.free_cool_target_c,
                    fan_mode="auto" if cfg.hvac_topology == HvacTopology.MULTI_SPLIT else None,
                )
                for z in snapshot.zones
            ]
            return ClimateDecision(
                strategy=StrategyMode.SOLAR_THERMAL_BANK_COOL,
                recommended_hvac_mode="cool",
                recommended_fan_mode="auto",
                effective_target_temp_c=cfg.free_cool_target_c,
                zone_commands=tuple(zone_cmds),
                reason=(
                    f"Pre-peak solar thermal banking ({pv_str} before {peak_str} peak): "
                    f"forecast {forecast:.1f}°C > {cfg.free_cool_forecast_threshold_c:.1f}°C; "
                    f"pre-cooling house to {cfg.free_cool_target_c:.1f}°C"
                ),
                diagnostics=diag,
                **base_flags,
            )

        if forecast < cfg.free_heat_forecast_threshold_c:
            zone_cmds = [
                ZoneCommand(
                    z.entity_id,
                    self._resolve_zone_mode(z, "heat"),
                    cfg.free_heat_target_c,
                    fan_mode="auto" if cfg.hvac_topology == HvacTopology.MULTI_SPLIT else None,
                )
                for z in snapshot.zones
            ]
            return ClimateDecision(
                strategy=StrategyMode.SOLAR_THERMAL_BANK_HEAT,
                recommended_hvac_mode="heat",
                recommended_fan_mode="auto",
                effective_target_temp_c=cfg.free_heat_target_c,
                zone_commands=tuple(zone_cmds),
                reason=(
                    f"Pre-peak solar thermal banking ({pv_str} before {peak_str} peak): "
                    f"forecast {forecast:.1f}°C < {cfg.free_heat_forecast_threshold_c:.1f}°C; "
                    f"pre-heating house to {cfg.free_heat_target_c:.1f}°C"
                ),
                diagnostics=diag,
                **base_flags,
            )

        return None

    def _evaluate_solar_surplus(
        self,
        snapshot: ClimateSnapshot,
        ideal_temp: float,
        max_indoor: float | None,
        day_zone_active: bool,
        base_flags: dict[str, object],
        diag: dict[str, object],
    ) -> ClimateDecision | None:
        cfg = self.config
        st = self.state
        hyst = cfg.temp_hysteresis_c

        # Solar Cooling
        was_solar_cooling = st.last_strategy == StrategyMode.SOLAR_SURPLUS_COOL
        cool_threshold = ideal_temp - hyst if was_solar_cooling else ideal_temp

        if cfg.hvac_topology == HvacTopology.SINGLE_ZONE or not snapshot.zones:
            if max_indoor is not None and max_indoor > cool_threshold:
                return ClimateDecision(
                    strategy=StrategyMode.SOLAR_SURPLUS_COOL,
                    recommended_hvac_mode="cool",
                    recommended_fan_mode="auto",
                    effective_target_temp_c=ideal_temp,
                    reason=(
                        f"Solar surplus ({snapshot.pv_power_kw:.1f} kW): cooling indoor "
                        f"{max_indoor:.1f}°C -> {ideal_temp:.1f}°C"
                    ),
                    diagnostics=diag,
                    **base_flags,
                )
        else:
            active_cool_zones: list[str] = []
            zone_cmds: list[ZoneCommand] = []
            for z in snapshot.zones:
                eligible = self._is_zone_eligible(z, snapshot.zones, day_zone_active, True)
                if eligible and z.current_temp_c is not None and z.current_temp_c > cool_threshold:
                    active_cool_zones.append(z.entity_id)
                    zone_cmds.append(
                        ZoneCommand(
                            z.entity_id,
                            self._resolve_zone_mode(z, "cool"),
                            ideal_temp,
                            fan_mode="auto" if cfg.hvac_topology == HvacTopology.MULTI_SPLIT else None,
                        )
                    )
                else:
                    zone_cmds.append(ZoneCommand(z.entity_id, "off", None))

            if active_cool_zones:
                return ClimateDecision(
                    strategy=StrategyMode.SOLAR_SURPLUS_COOL,
                    recommended_hvac_mode="cool",
                    recommended_fan_mode="auto",
                    effective_target_temp_c=ideal_temp,
                    zone_commands=tuple(zone_cmds),
                    reason=(
                        f"Solar surplus ({snapshot.pv_power_kw:.1f} kW): cooling "
                        f"{len(active_cool_zones)} zone(s) to {ideal_temp:.1f}°C"
                    ),
                    diagnostics=diag,
                    **base_flags,
                )

        # Solar Pre-Heating on cold sunny days
        forecast = snapshot.forecast_max_temp_c
        if forecast is not None and forecast < cfg.free_heat_forecast_threshold_c:
            solar_heat_target = min(cfg.free_heat_target_c, 21.5)
            was_solar_heating = st.last_strategy == StrategyMode.SOLAR_SURPLUS_HEAT
            heat_threshold = (
                solar_heat_target + hyst if was_solar_heating else solar_heat_target - hyst
            )

            if cfg.hvac_topology == HvacTopology.SINGLE_ZONE or not snapshot.zones:
                if max_indoor is not None and max_indoor < heat_threshold:
                    return ClimateDecision(
                        strategy=StrategyMode.SOLAR_SURPLUS_HEAT,
                        recommended_hvac_mode="heat",
                        recommended_fan_mode="auto",
                        effective_target_temp_c=solar_heat_target,
                        reason=(
                            f"Solar surplus ({snapshot.pv_power_kw:.1f} kW) on cold day "
                            f"({forecast:.1f}°C max): pre-heating to {solar_heat_target:.1f}°C"
                        ),
                        diagnostics=diag,
                        **base_flags,
                    )
            else:
                active_heat_zones: list[str] = []
                heat_cmds: list[ZoneCommand] = []
                for z in snapshot.zones:
                    eligible = self._is_zone_eligible(z, snapshot.zones, day_zone_active, True)
                    if eligible and z.current_temp_c is not None and z.current_temp_c < heat_threshold:
                        active_heat_zones.append(z.entity_id)
                        heat_cmds.append(
                            ZoneCommand(
                                z.entity_id,
                                self._resolve_zone_mode(z, "heat"),
                                solar_heat_target,
                                fan_mode=(
                                    "auto" if cfg.hvac_topology == HvacTopology.MULTI_SPLIT else None
                                ),
                            )
                        )
                    else:
                        heat_cmds.append(ZoneCommand(z.entity_id, "off", None))

                if active_heat_zones:
                    return ClimateDecision(
                        strategy=StrategyMode.SOLAR_SURPLUS_HEAT,
                        recommended_hvac_mode="heat",
                        recommended_fan_mode="auto",
                        effective_target_temp_c=solar_heat_target,
                        zone_commands=tuple(heat_cmds),
                        reason=(
                            f"Solar surplus ({snapshot.pv_power_kw:.1f} kW) on cold day "
                            f"({forecast:.1f}°C max): pre-heating {len(active_heat_zones)} zone(s) "
                            f"to {solar_heat_target:.1f}°C"
                        ),
                        diagnostics=diag,
                        **base_flags,
                    )

        return None

    def _evaluate_standard_offpeak(
        self,
        snapshot: ClimateSnapshot,
        ideal_temp: float,
        max_indoor: float | None,
        min_indoor: float | None,
        day_zone_active: bool,
        base_flags: dict[str, object],
        diag: dict[str, object],
        allow_heating: bool = True,
        include_living: bool = True,
    ) -> ClimateDecision | None:
        """Off-peak comfort cooling/heating for no-solar homes and post-peak solar-only evenings."""
        cfg = self.config
        st = self.state
        hyst = cfg.temp_hysteresis_c

        # Off-Peak Cooling to base_ideal_temp_c
        was_cooling = st.last_strategy == StrategyMode.STANDARD_COMFORT_COOL
        cool_threshold = ideal_temp - hyst if was_cooling else ideal_temp

        if cfg.hvac_topology == HvacTopology.SINGLE_ZONE or not snapshot.zones:
            if max_indoor is not None and max_indoor > cool_threshold:
                return ClimateDecision(
                    strategy=StrategyMode.STANDARD_COMFORT_COOL,
                    recommended_hvac_mode="cool",
                    recommended_fan_mode="auto",
                    effective_target_temp_c=ideal_temp,
                    reason=(
                        f"Off-peak comfort cooling: indoor {max_indoor:.1f}°C -> "
                        f"{ideal_temp:.1f}°C"
                    ),
                    diagnostics=diag,
                    **base_flags,
                )
        else:
            active_cool: list[str] = []
            zone_cmds: list[ZoneCommand] = []
            for z in snapshot.zones:
                eligible = self._is_zone_eligible(
                    z, snapshot.zones, day_zone_active, z.role == "bedroom" or include_living
                )
                if eligible and z.current_temp_c is not None and z.current_temp_c > cool_threshold:
                    active_cool.append(z.entity_id)
                    zone_cmds.append(
                        ZoneCommand(
                            z.entity_id,
                            self._resolve_zone_mode(z, "cool"),
                            ideal_temp,
                            fan_mode="auto" if cfg.hvac_topology == HvacTopology.MULTI_SPLIT else None,
                        )
                    )
                else:
                    zone_cmds.append(ZoneCommand(z.entity_id, "off", None))
            if active_cool:
                return ClimateDecision(
                    strategy=StrategyMode.STANDARD_COMFORT_COOL,
                    recommended_hvac_mode="cool",
                    recommended_fan_mode="auto",
                    effective_target_temp_c=ideal_temp,
                    zone_commands=tuple(zone_cmds),
                    reason=(
                        f"Off-peak comfort cooling: cooling {len(active_cool)} zone(s) "
                        f"to {ideal_temp:.1f}°C"
                    ),
                    diagnostics=diag,
                    **base_flags,
                )

        # Off-Peak Heating on cold days (forecast < 16°C or indoor cold)
        if not allow_heating:
            return None
        forecast = snapshot.forecast_max_temp_c
        cold_day = forecast is not None and forecast < cfg.free_heat_forecast_threshold_c
        if cold_day:
            heat_target = min(cfg.free_heat_target_c, 21.0)
            was_heating = st.last_strategy == StrategyMode.STANDARD_COMFORT_HEAT
            heat_threshold = heat_target + hyst if was_heating else heat_target - 1.0

            if cfg.hvac_topology == HvacTopology.SINGLE_ZONE or not snapshot.zones:
                if min_indoor is not None and min_indoor < heat_threshold:
                    return ClimateDecision(
                        strategy=StrategyMode.STANDARD_COMFORT_HEAT,
                        recommended_hvac_mode="heat",
                        recommended_fan_mode="auto",
                        effective_target_temp_c=heat_target,
                        reason=(
                            f"Off-peak comfort heating ({forecast:.1f}°C max): "
                            f"indoor {min_indoor:.1f}°C -> {heat_target:.1f}°C"
                        ),
                        diagnostics=diag,
                        **base_flags,
                    )
            else:
                active_heat: list[str] = []
                heat_cmds: list[ZoneCommand] = []
                for z in snapshot.zones:
                    eligible = self._is_zone_eligible(z, snapshot.zones, day_zone_active, True)
                    if eligible and z.current_temp_c is not None and z.current_temp_c < heat_threshold:
                        active_heat.append(z.entity_id)
                        heat_cmds.append(
                            ZoneCommand(
                                z.entity_id,
                                self._resolve_zone_mode(z, "heat"),
                                heat_target,
                                fan_mode=(
                                    "auto" if cfg.hvac_topology == HvacTopology.MULTI_SPLIT else None
                                ),
                            )
                        )
                    else:
                        heat_cmds.append(ZoneCommand(z.entity_id, "off", None))
                if active_heat:
                    return ClimateDecision(
                        strategy=StrategyMode.STANDARD_COMFORT_HEAT,
                        recommended_hvac_mode="heat",
                        recommended_fan_mode="auto",
                        effective_target_temp_c=heat_target,
                        zone_commands=tuple(heat_cmds),
                        reason=(
                            f"Off-peak comfort heating ({forecast:.1f}°C max): "
                            f"heating {len(active_heat)} zone(s) to {heat_target:.1f}°C"
                        ),
                        diagnostics=diag,
                        **base_flags,
                    )

        return None

    def _compute_peak_partial_solar_target(
        self,
        snapshot: ClimateSnapshot,
        solar_surplus: bool,
        active_max_temp: float | None,
    ) -> float | None:
        """Scale peak target temp smoothly with partial afternoon PV and indoor heat."""
        cfg = self.config
        st = self.state
        pv = snapshot.pv_power_kw
        if not cfg.has_solar or solar_surplus or pv is None:
            st.peak_partial_solar_active = False
            return None

        partial_enter = min(cfg.pv_surplus_kw * 0.4, max(1.5, cfg.hvac_power_kw * 0.6))
        partial_exit = max(0.5, partial_enter - 0.3)
        grid_ok = snapshot.grid_import_kw is None or snapshot.grid_import_kw <= 1.5
        threshold = partial_exit if st.peak_partial_solar_active else partial_enter

        if pv < threshold or not grid_ok:
            st.peak_partial_solar_active = False
            return None

        st.peak_partial_solar_active = True
        span = max(0.5, cfg.pv_surplus_kw - partial_enter)
        pv_ratio = max(0.0, min(1.0, (pv - partial_enter) / span))
        extreme = snapshot.forecast_max_temp_c is not None and snapshot.forecast_max_temp_c > 35.0
        low_offset = 3.5 if extreme else 3.0
        high_offset = 1.0 if extreme else 0.5
        offset = low_offset - pv_ratio * (low_offset - high_offset)

        # Tighten by 0.5°C if the occupied zone is already getting hot while sun is still available
        if active_max_temp is not None and active_max_temp >= cfg.base_ideal_temp_c + 3.0:
            offset = max(high_offset, offset - 0.5)

        return self._round_half_c(cfg.base_ideal_temp_c + offset)

    def _evaluate_peak_cooling(
        self,
        snapshot: ClimateSnapshot,
        ideal_temp: float,
        max_indoor: float | None,
        solar_surplus: bool,
        usable_kwh: float | None,
        projected_soc: float | None,
        day_zone_active: bool,
        base_flags: dict[str, object],
        diag: dict[str, object],
    ) -> tuple[ClimateDecision | None, str | None]:
        cfg = self.config
        st = self.state
        soc = snapshot.battery_soc_pct
        was_peak_cooling = st.last_strategy == StrategyMode.PEAK_BATTERY_COOL

        if cfg.hvac_topology == HvacTopology.SINGLE_ZONE or not snapshot.zones:
            active_max_temp = max_indoor
        else:
            eligible_temps = [
                z.current_temp_c
                for z in snapshot.zones
                if self._is_zone_eligible(
                    z, snapshot.zones, day_zone_active, z.role == "bedroom" or cfg.cool_living_in_peak
                )
                and z.current_temp_c is not None
            ]
            active_max_temp = max(eligible_temps) if eligible_temps else None

        partial_target = self._compute_peak_partial_solar_target(
            snapshot=snapshot,
            solar_surplus=solar_surplus,
            active_max_temp=active_max_temp,
        )

        # Determine whether peak cooling is permitted under battery / solar / grid policy
        effective_target: float | None = None
        source_desc = ""
        blocked_reason: str | None = None

        if cfg.has_battery:
            tier_status, source_desc = self._peak_battery_status(
                soc=soc,
                usable_kwh=usable_kwh,
                projected_soc=projected_soc,
            )
            if tier_status == "low":
                blocked_reason = source_desc
            else:
                if tier_status == "abundant" and ideal_temp > cfg.base_ideal_temp_c:
                    effective_target = max(cfg.base_ideal_temp_c, ideal_temp - 1.0)
                else:
                    effective_target = ideal_temp
                if partial_target is not None and partial_target < effective_target:
                    effective_target = partial_target
                    source_desc = (
                        f"Peak partial-solar + battery cooling "
                        f"({snapshot.pv_power_kw:.1f} kW PV -> dynamic {partial_target:.1f}°C)"
                    )
        else:
            if solar_surplus:
                effective_target = ideal_temp
                source_desc = f"Peak solar-backed cooling ({snapshot.pv_power_kw:.1f} kW PV)"
            elif partial_target is not None:
                effective_target = partial_target
                source_desc = (
                    f"Peak partial-solar cooling "
                    f"({snapshot.pv_power_kw:.1f} kW PV -> dynamic {partial_target:.1f}°C)"
                )
            elif cfg.peak_allow_grid_cooling:
                effective_target = ideal_temp
                source_desc = "Peak grid-permitted cooling"
            else:
                blocked_reason = (
                    "Peak tariff protection (no battery): deferring grid cooling until off-peak"
                )

        # Optional Peak Max Indoor Temp Ceiling (overrides peak protection if rooms get too hot)
        if cfg.peak_max_temp_c > 0.0:
            ceil_target = cfg.peak_max_temp_c
            if blocked_reason is not None:
                ceil_thresh = ceil_target - cfg.temp_hysteresis_c if was_peak_cooling else ceil_target
                if active_max_temp is not None and active_max_temp > ceil_thresh:
                    effective_target = ceil_target
                    source_desc = (
                        f"Peak max-temp ceiling ({active_max_temp:.1f}°C > {ceil_target:.1f}°C max)"
                    )
                    blocked_reason = None
            elif effective_target is not None and effective_target > ceil_target:
                effective_target = ceil_target

        if blocked_reason is not None or effective_target is None:
            return None, blocked_reason

        threshold = effective_target - cfg.temp_hysteresis_c if was_peak_cooling else effective_target

        if cfg.hvac_topology == HvacTopology.SINGLE_ZONE or not snapshot.zones:
            if max_indoor is not None and max_indoor > threshold:
                return (
                    ClimateDecision(
                        strategy=StrategyMode.PEAK_BATTERY_COOL,
                        recommended_hvac_mode="cool",
                        recommended_fan_mode="auto",
                        effective_target_temp_c=effective_target,
                        reason=f"{source_desc}: cooling indoor {max_indoor:.1f}°C -> {effective_target:.1f}°C",
                        diagnostics=diag,
                        **base_flags,
                    ),
                    None,
                )
            return None, None

        active_zones: list[str] = []
        zone_cmds: list[ZoneCommand] = []
        for z in snapshot.zones:
            eligible = self._is_zone_eligible(
                z, snapshot.zones, day_zone_active, z.role == "bedroom" or cfg.cool_living_in_peak
            )
            if eligible and z.current_temp_c is not None and z.current_temp_c > threshold:
                active_zones.append(z.entity_id)
                zone_cmds.append(
                    ZoneCommand(
                        z.entity_id,
                        self._resolve_zone_mode(z, "cool"),
                        effective_target,
                        fan_mode="auto" if cfg.hvac_topology == HvacTopology.MULTI_SPLIT else None,
                    )
                )
            else:
                zone_cmds.append(ZoneCommand(z.entity_id, "off", None))

        if active_zones:
            return (
                ClimateDecision(
                    strategy=StrategyMode.PEAK_BATTERY_COOL,
                    recommended_hvac_mode="cool",
                    recommended_fan_mode="auto",
                    effective_target_temp_c=effective_target,
                    zone_commands=tuple(zone_cmds),
                    reason=f"{source_desc}: cooling {len(active_zones)} zone(s) to {effective_target:.1f}°C",
                    diagnostics=diag,
                    **base_flags,
                ),
                None,
            )

        return None, None

    def _evaluate_overnight_heating(
        self,
        snapshot: ClimateSnapshot,
        min_bedroom: float | None,
        min_living: float | None,
        base_flags: dict[str, object],
        diag: dict[str, object],
    ) -> ClimateDecision | None:
        cfg = self.config
        st = self.state
        now_t = snapshot.now.time()
        hyst = cfg.temp_hysteresis_c

        step_target = (
            self._current_overnight_target(now_t)
            if cfg.overnight_use_stepped_curve
            else cfg.overnight_flat_target_c
        )
        was_heating_bedrooms = st.last_strategy == StrategyMode.OVERNIGHT_HEAT
        bedroom_needs_heat = False
        if step_target is not None and min_bedroom is not None:
            bed_threshold = step_target + hyst if was_heating_bedrooms else step_target
            bedroom_needs_heat = min_bedroom < bed_threshold

        in_warmup = cfg.enable_morning_warmup and in_time_window(
            now_t, cfg.morning_warmup_start, cfg.morning_warmup_end
        )
        was_warmup = st.last_strategy == StrategyMode.MORNING_WARMUP
        living_needs_heat = False
        if in_warmup and min_living is not None:
            if was_warmup or was_heating_bedrooms:
                living_needs_heat = min_living < cfg.morning_warmup_target_c
            else:
                living_needs_heat = min_living < cfg.morning_warmup_trigger_c

        if not bedroom_needs_heat and not living_needs_heat:
            return None

        zone_cmds: list[ZoneCommand] = []
        if cfg.hvac_topology != HvacTopology.SINGLE_ZONE and snapshot.zones:
            for z in snapshot.zones:
                if z.role == "bedroom" and bedroom_needs_heat and step_target is not None:
                    zone_cmds.append(
                        ZoneCommand(
                            z.entity_id,
                            self._resolve_zone_mode(z, "heat"),
                            step_target,
                            fan_mode="low" if cfg.hvac_topology == HvacTopology.MULTI_SPLIT else None,
                        )
                    )
                elif z.role == "living" and living_needs_heat:
                    zone_cmds.append(
                        ZoneCommand(
                            z.entity_id,
                            self._resolve_zone_mode(z, "heat"),
                            cfg.morning_warmup_target_c,
                            fan_mode="low" if cfg.hvac_topology == HvacTopology.MULTI_SPLIT else None,
                        )
                    )
                else:
                    zone_cmds.append(ZoneCommand(z.entity_id, "off", None))

        if bedroom_needs_heat and living_needs_heat:
            strategy = StrategyMode.OVERNIGHT_HEAT
            target = step_target
            reason = (
                f"Overnight heating (bedrooms {min_bedroom:.1f}°C -> {step_target:.1f}°C) "
                f"+ morning living warm-up ({min_living:.1f}°C -> {cfg.morning_warmup_target_c:.1f}°C)"
            )
        elif bedroom_needs_heat:
            strategy = StrategyMode.OVERNIGHT_HEAT
            target = step_target
            reason = (
                f"Overnight heating: indoor temp {min_bedroom:.1f}°C < "
                f"{step_target:.1f}°C target"
            )
        else:
            strategy = StrategyMode.MORNING_WARMUP
            target = cfg.morning_warmup_target_c
            reason = (
                f"Morning living warm-up: living temp {min_living:.1f}°C < "
                f"{cfg.morning_warmup_trigger_c:.1f}°C; heating to {cfg.morning_warmup_target_c:.1f}°C"
            )

        return ClimateDecision(
            strategy=strategy,
            recommended_hvac_mode="heat",
            recommended_fan_mode="low",
            effective_target_temp_c=target,
            zone_commands=tuple(zone_cmds),
            reason=reason,
            diagnostics=diag,
            **base_flags,
        )

    def _evaluate_economizer_and_air_quality(
        self,
        snapshot: ClimateSnapshot,
        max_indoor: float | None,
        min_indoor: float | None,
        max_bedroom: float | None,
        min_vent_temp: float,
        night_quiet: bool,
        peak_active: bool,
        economizer_available: bool,
        hot_duct_blocked: bool,
        usable_kwh: float | None,
        projected_soc: float | None,
        base_flags: dict[str, object],
        diag: dict[str, object],
    ) -> ClimateDecision | None:
        cfg = self.config
        st = self.state
        now = snapshot.now
        ref_temp = max_bedroom if max_bedroom is not None else max_indoor
        fan_mode = self._select_vent_fan_mode(
            ref_temp,
            night_quiet=night_quiet,
            max_fan_mode=cfg.vent_max_fan_mode,
        )
        damper_max = (
            cfg.vent_damper_warm_pct
            if (ref_temp is not None and ref_temp > 23.0)
            else cfg.vent_damper_mild_pct
        )

        def _multi_split_cmds(mode: str, fan: str | None = None) -> tuple[ZoneCommand, ...]:
            if cfg.hvac_topology != HvacTopology.MULTI_SPLIT:
                return ()
            return tuple(
                ZoneCommand(z.entity_id, mode, None, fan_mode=fan or fan_mode)
                for z in snapshot.zones
            )

        # 6a. Post-Cooling Residual Cold Flush (harvest leftover cold coil/duct air on low fan)
        duct = snapshot.duct_temp_c
        was_cooling_recently = (
            st.last_strategy
            in (
                StrategyMode.FREE_PERIOD_PRECOOL,
                StrategyMode.SOLAR_SURPLUS_COOL,
                StrategyMode.SOLAR_THERMAL_BANK_COOL,
                StrategyMode.PEAK_BATTERY_COOL,
                StrategyMode.STANDARD_COMFORT_COOL,
                StrategyMode.RESIDUAL_COLD_FLUSH,
            )
            or (
                st.last_cool_ended_at is not None
                and (now - st.last_cool_ended_at) <= timedelta(minutes=15)
            )
        )
        flush_elapsed_ok = (
            st.last_strategy != StrategyMode.RESIDUAL_COLD_FLUSH
            or st.fan_only_started_at is None
            or (now - st.fan_only_started_at) <= timedelta(minutes=15)
        )
        if (
            duct is not None
            and min_indoor is not None
            and not hot_duct_blocked
            and was_cooling_recently
            and flush_elapsed_ok
            and duct < cfg.base_ideal_temp_c
        ):
            flush_exit = (
                min_indoor - 0.8
                if st.last_strategy == StrategyMode.RESIDUAL_COLD_FLUSH
                else min_indoor - 2.0
            )
            if duct <= flush_exit:
                st.ventilation_active = True
                st.dry_active = False
                return ClimateDecision(
                    strategy=StrategyMode.RESIDUAL_COLD_FLUSH,
                    recommended_hvac_mode="fan_only",
                    recommended_fan_mode="low",
                    effective_target_temp_c=None,
                    zone_commands=_multi_split_cmds("fan_only", fan="low"),
                    damper_max_pct=cfg.vent_damper_warm_pct,
                    reason=(
                        f"Post-cooling residual cold flush: supply air {duct:.1f}°C is "
                        f"{min_indoor - duct:.1f}°C cooler than rooms ({min_indoor:.1f}°C)"
                    ),
                    diagnostics=diag,
                    **base_flags,
                )

        # 6b. Free-Cooling Economizer (only drives HVAC fan if fresh-air intake damper is installed)
        if economizer_available and cfg.has_fresh_air_intake and not hot_duct_blocked:
            st.economizer_active = True
            st.ventilation_active = True
            st.dry_active = False
            delta = (max_indoor or 0.0) - (snapshot.outdoor_temp_c or 0.0)
            return ClimateDecision(
                strategy=StrategyMode.ECONOMIZER_FREE_COOL,
                recommended_hvac_mode="fan_only",
                recommended_fan_mode=fan_mode,
                effective_target_temp_c=None,
                zone_commands=_multi_split_cmds("fan_only"),
                damper_max_pct=cfg.vent_damper_warm_pct,
                reason=(
                    f"Free-cooling economizer: outdoor {snapshot.outdoor_temp_c:.1f}°C is "
                    f"{delta:.1f}°C cooler than indoor {max_indoor:.1f}°C"
                ),
                diagnostics=diag,
                **base_flags,
            )
        st.economizer_active = False

        # 6c. CO2 (adaptive when warm), Room Mixing & Humidity Ventilation / Dry Mode
        temp_safe_for_vent = (
            (ref_temp is not None and ref_temp > min_vent_temp)
            or (snapshot.outdoor_temp_c is not None and snapshot.outdoor_temp_c > min_vent_temp)
        )
        if not temp_safe_for_vent:
            st.ventilation_active = False
            st.comfort_fan_active = False
            st.dry_active = False
            return None

        outdoor_not_hotter = (
            snapshot.outdoor_temp_c is None
            or ref_temp is None
            or snapshot.outdoor_temp_c <= ref_temp
        )

        # Dynamically tighten CO2 target when slightly warm & supply/outdoor air is safe
        effective_co2_target = cfg.target_co2_ppm
        if (
            cfg.adaptive_co2_enabled
            and not hot_duct_blocked
            and ref_temp is not None
            and (duct is not None or outdoor_not_hotter)
        ):
            if cfg.base_ideal_temp_c + 2.0 <= ref_temp <= cfg.max_vent_supply_temp_c:
                effective_co2_target = max(550.0, cfg.target_co2_ppm - 150.0)
            elif cfg.base_ideal_temp_c + 1.0 <= ref_temp <= cfg.max_vent_supply_temp_c:
                effective_co2_target = max(550.0, cfg.target_co2_ppm - 100.0)
        diag["effective_co2_target_ppm"] = effective_co2_target

        max_co2 = max(snapshot.co2_readings_ppm) if snapshot.co2_readings_ppm else None
        co2_threshold = (
            effective_co2_target - cfg.co2_hysteresis_ppm
            if st.ventilation_active
            else effective_co2_target
        )
        if hot_duct_blocked:
            # Never blow hot attic air for normal/adaptive CO2; only allow severe emergency CO2
            co2_high = max_co2 is not None and max_co2 > (cfg.target_co2_ppm + 200.0)
        else:
            co2_high = max_co2 is not None and max_co2 > co2_threshold

        warm_threshold = 25.5 if st.ventilation_active else 26.0
        indoor_spread = (
            (max_indoor - min_indoor)
            if (max_indoor is not None and min_indoor is not None)
            else 0.0
        )
        if hot_duct_blocked:
            room_warm = False
        elif cfg.has_fresh_air_intake:
            room_warm = ref_temp is not None and ref_temp > warm_threshold and outdoor_not_hotter
        else:
            # Recirculating systems mix warm rooms when another zone is cooler
            # and outdoor/ducts aren't hotter than indoors
            spread_threshold = 1.5 if st.ventilation_active else 2.5
            room_warm = (
                ref_temp is not None
                and ref_temp > warm_threshold
                and indoor_spread >= spread_threshold
                and (duct is not None or outdoor_not_hotter)
            )

        max_hum = max(snapshot.humidity_readings_pct) if snapshot.humidity_readings_pct else None
        hum_target = (
            cfg.target_humidity_hot_pct
            if (ref_temp is not None and ref_temp > 24.0)
            else cfg.target_humidity_mild_pct
        )
        hum_threshold = hum_target - cfg.humidity_hysteresis_pct if st.dry_active else hum_target
        hum_high = max_hum is not None and max_hum > hum_threshold

        soc = snapshot.battery_soc_pct
        if not peak_active:
            can_run_dry = True
        elif cfg.has_battery:
            if soc is None:
                can_run_dry = True
            else:
                tier_status, _ = self._peak_battery_status(
                    soc=soc, usable_kwh=usable_kwh, projected_soc=projected_soc
                )
                can_run_dry = tier_status != "low"
        else:
            can_run_dry = cfg.peak_allow_grid_cooling

        if hum_high and can_run_dry:
            st.dry_active = True
            st.ventilation_active = True
            st.comfort_fan_active = False
            return ClimateDecision(
                strategy=StrategyMode.AIR_QUALITY_DRY,
                recommended_hvac_mode="dry",
                recommended_fan_mode="low",
                effective_target_temp_c=None,
                zone_commands=_multi_split_cmds("dry", fan="low"),
                damper_max_pct=damper_max,
                reason=(
                    f"Dehumidification active (low fan for faster moisture removal): "
                    f"indoor humidity {max_hum:.0f}% > {hum_target:.0f}% target"
                ),
                diagnostics=diag,
                **base_flags,
            )

        if co2_high or room_warm or (hum_high and not hot_duct_blocked):
            st.dry_active = False
            st.ventilation_active = True
            st.comfort_fan_active = False
            triggers: list[str] = []
            if co2_high and max_co2 is not None:
                if effective_co2_target < cfg.target_co2_ppm and not hot_duct_blocked:
                    triggers.append(
                        f"CO2 {max_co2:.0f} ppm > {effective_co2_target:.0f} adaptive target"
                    )
                else:
                    triggers.append(f"CO2 {max_co2:.0f} ppm > {cfg.target_co2_ppm:.0f}")
            if room_warm and ref_temp is not None:
                if cfg.has_fresh_air_intake:
                    triggers.append(f"room temp {ref_temp:.1f}°C > 26°C")
                else:
                    triggers.append(
                        f"recirculating balance ({indoor_spread:.1f}°C spread: "
                        f"{min_indoor:.1f}°C -> {ref_temp:.1f}°C)"
                    )
            if hum_high and max_hum is not None:
                triggers.append(f"humidity {max_hum:.0f}% (fan fallback during peak)")
            supply_note = f", supply {duct:.1f}°C" if duct is not None else ""

            return ClimateDecision(
                strategy=StrategyMode.AIR_QUALITY_VENT,
                recommended_hvac_mode="fan_only",
                recommended_fan_mode=fan_mode,
                effective_target_temp_c=None,
                zone_commands=_multi_split_cmds("fan_only"),
                damper_max_pct=damper_max,
                reason=f"Smart ventilation ({', '.join(triggers)}{supply_note})",
                diagnostics=diag,
                **base_flags,
            )

        # 6d. Mild-Warm Comfort Fan (verified in-duct supply temp, or safe outdoor + low-PV fallback)
        if (
            cfg.enable_comfort_fan
            and not night_quiet
            and not hot_duct_blocked
            and ref_temp is not None
        ):
            enter_temp = cfg.base_ideal_temp_c + 1.0
            exit_temp = cfg.base_ideal_temp_c + 0.5
            in_warm_band = (
                (exit_temp <= ref_temp <= cfg.max_vent_supply_temp_c)
                if st.comfort_fan_active
                else (enter_temp <= ref_temp <= cfg.max_vent_supply_temp_c)
            )
            supply_ok = False
            air_desc = ""
            if duct is not None:
                supply_ok = duct <= ref_temp + 0.5 if st.comfort_fan_active else duct <= ref_temp
                air_desc = f"safe supply air {duct:.1f}°C"
            elif snapshot.outdoor_temp_c is not None:
                low_sun = snapshot.pv_power_kw is None or snapshot.pv_power_kw < 1.5
                if low_sun:
                    if snapshot.pv_power_kw is not None:
                        margin = 0.5 if st.comfort_fan_active else 1.5
                    else:
                        margin = 1.0 if st.comfort_fan_active else 2.0
                    supply_ok = snapshot.outdoor_temp_c <= (ref_temp - margin)
                    air_desc = f"cooler outdoor air {snapshot.outdoor_temp_c:.1f}°C (low sun)"

            if in_warm_band and supply_ok:
                st.comfort_fan_active = True
                st.ventilation_active = True
                st.dry_active = False
                breeze_fan = self._select_vent_fan_mode(
                    ref_temp,
                    night_quiet=False,
                    max_fan_mode=cfg.vent_max_fan_mode,
                )
                return ClimateDecision(
                    strategy=StrategyMode.COMFORT_FAN_BREEZE,
                    recommended_hvac_mode="fan_only",
                    recommended_fan_mode=breeze_fan,
                    effective_target_temp_c=None,
                    zone_commands=_multi_split_cmds("fan_only", fan=breeze_fan),
                    damper_max_pct=cfg.vent_damper_warm_pct,
                    reason=(
                        f"Comfort breeze: indoor {ref_temp:.1f}°C with {air_desc} (no compressor)"
                    ),
                    diagnostics=diag,
                    **base_flags,
                )

        st.ventilation_active = False
        st.comfort_fan_active = False
        st.dry_active = False
        return None

    # ------------------------------------------------------------------
    # State helpers & anti-short-cycling
    # ------------------------------------------------------------------

    def _is_zone_eligible(
        self,
        zone: ZoneReading,
        all_zones: list[ZoneReading],
        is_day_window: bool,
        default_eligible: bool = True,
    ) -> bool:
        """Apply Living-by-Day / Bedrooms-by-Night schedule when enabled and both roles exist."""
        if not self.config.living_day_bedrooms_night:
            return default_eligible
        has_living = any(z.role == "living" for z in all_zones)
        has_bedroom = any(z.role == "bedroom" for z in all_zones)
        if is_day_window:
            return zone.role == "living" if has_living else True
        return zone.role == "bedroom" if has_bedroom else True

    def _resolve_zone_mode(self, zone: ZoneReading, desired_main_mode: str) -> str:
        """Choose the active hvac_mode for a zone or independent split unit."""
        if self.config.hvac_topology == HvacTopology.MULTI_SPLIT:
            return desired_main_mode
        if self.config.zone_active_hvac_mode != "auto_detect":
            return self.config.zone_active_hvac_mode
        if not zone.supported_hvac_modes or "heat_cool" in zone.supported_hvac_modes:
            return "heat_cool"
        if desired_main_mode in zone.supported_hvac_modes:
            return desired_main_mode
        return "heat_cool"

    @staticmethod
    def _round_half_c(temp_c: float) -> float:
        """Round temperature to nearest 0.5°C for clean thermostat setpoints."""
        return round(temp_c * 2.0) / 2.0

    def _build_coast_targets(
        self, snapshot: ClimateSnapshot, prev_mode: str
    ) -> tuple[float | None, tuple[ZoneCommand, ...]]:
        """Build low-energy coasting commands setting target temp = current room temp."""
        cfg = self.config
        st = self.state

        all_temps = (
            self._collect_temps(snapshot, role="bedroom")
            + self._collect_temps(snapshot, role="living")
        )
        if snapshot.main_current_temp_c is not None:
            all_temps.append(snapshot.main_current_temp_c)
        fallback_temp = (
            self._round_half_c(sum(all_temps) / len(all_temps)) if all_temps else None
        )

        if cfg.hvac_topology == HvacTopology.SINGLE_ZONE or not snapshot.zones:
            base = (
                self._round_half_c(snapshot.main_current_temp_c)
                if snapshot.main_current_temp_c is not None
                else fallback_temp
            )
            return base, ()

        active_set = set(st.last_active_zone_ids)
        if not active_set:
            active_set = {z.entity_id for z in snapshot.zones if z.role == "bedroom"} or {
                z.entity_id for z in snapshot.zones
            }

        zone_cmds: list[ZoneCommand] = []
        active_temps: list[float] = []
        for z in snapshot.zones:
            if z.entity_id in active_set:
                z_temp = (
                    self._round_half_c(z.current_temp_c)
                    if z.current_temp_c is not None
                    else fallback_temp
                )
                if z_temp is not None:
                    active_temps.append(z_temp)
                zone_cmds.append(
                    ZoneCommand(
                        z.entity_id,
                        self._resolve_zone_mode(z, prev_mode),
                        z_temp,
                        fan_mode="low" if cfg.hvac_topology == HvacTopology.MULTI_SPLIT else None,
                    )
                )
            else:
                zone_cmds.append(ZoneCommand(z.entity_id, "off", None))

        effective_target = (
            self._round_half_c(sum(active_temps) / len(active_temps))
            if active_temps
            else fallback_temp
        )
        return effective_target, tuple(zone_cmds)

    def _finalize(
        self,
        decision: ClimateDecision,
        snapshot: ClimateSnapshot,
        bypass_cycle_guard: bool = False,
    ) -> ClimateDecision:
        """Apply min-run coasting (target=current temp) and min-off cooldown to reduce cycling."""
        st = self.state
        cfg = self.config
        now = snapshot.now
        prev_mode = st.last_commanded_hvac_mode
        new_mode = decision.recommended_hvac_mode

        min_run = (
            cfg.min_cycle_minutes if cfg.min_cycle_minutes is not None else cfg.min_run_minutes
        )
        min_off = (
            cfg.min_cycle_minutes if cfg.min_cycle_minutes is not None else cfg.min_off_minutes
        )

        if (
            not bypass_cycle_guard
            and prev_mode is not None
            and prev_mode != new_mode
            and st.last_mode_change_at is not None
        ):
            elapsed = now - st.last_mode_change_at

            # 1. Minimum ON time: when turning off/fan from active cool/heat before min_run_minutes,
            #    keep HVAC on and coast at current room temperature to minimize inverter draw.
            if prev_mode in ("cool", "heat") and new_mode not in ("cool", "heat"):
                if elapsed < timedelta(minutes=min_run):
                    remaining = max(1, min_run - int(elapsed.total_seconds() // 60))
                    coast_temp, coast_zones = self._build_coast_targets(snapshot, prev_mode)
                    temp_txt = f"{coast_temp:.1f}°C" if coast_temp is not None else "current temp"
                    return replace(
                        decision,
                        recommended_hvac_mode=prev_mode,
                        recommended_fan_mode="low",
                        effective_target_temp_c=coast_temp,
                        zone_commands=coast_zones,
                        cycle_guard_held=True,
                        reason=(
                            f"Min-run coasting: holding '{prev_mode}' at current temp ({temp_txt}) "
                            f"for ~{remaining} more min to reduce on/off cycles [{decision.reason}]"
                        ),
                    )

            # 2. Minimum ON time for 'dry' (uses min_off window since dry cannot coast by setpoint)
            if prev_mode == "dry" and new_mode not in COMPRESSOR_MODES:
                if elapsed < timedelta(minutes=min_off):
                    remaining = max(1, min_off - int(elapsed.total_seconds() // 60))
                    return replace(
                        decision,
                        recommended_hvac_mode=prev_mode,
                        cycle_guard_held=True,
                        reason=(
                            f"Min-run guard: holding 'dry' for ~{remaining} more min "
                            f"[{decision.reason}]"
                        ),
                    )

            # 3. Minimum OFF cooldown: only after a compressor mode actually shut off
            if (
                prev_mode not in COMPRESSOR_MODES
                and new_mode in COMPRESSOR_MODES
                and st.last_compressor_off_at is not None
            ):
                off_elapsed = now - st.last_compressor_off_at
                if off_elapsed < timedelta(minutes=min_off):
                    remaining = max(1, min_off - int(off_elapsed.total_seconds() // 60))
                    held_zones = (
                        self._all_zones_off(snapshot.zones) if prev_mode == "off" else ()
                    )
                    return replace(
                        decision,
                        recommended_hvac_mode=prev_mode,
                        recommended_fan_mode=None if prev_mode == "off" else decision.recommended_fan_mode,
                        effective_target_temp_c=None,
                        zone_commands=held_zones,
                        cycle_guard_held=True,
                        reason=(
                            f"Min-off cooldown: holding '{prev_mode}' for ~{remaining} more min "
                            f"to reduce HVAC on/off cycles [{decision.reason}]"
                        ),
                    )

        if prev_mode != new_mode:
            st.last_mode_change_at = now
            if prev_mode in COMPRESSOR_MODES and new_mode not in COMPRESSOR_MODES:
                st.last_compressor_off_at = now
            if prev_mode == "cool":
                st.last_cool_ended_at = now
        if new_mode == "fan_only":
            if st.fan_only_started_at is None:
                st.fan_only_started_at = now
        else:
            st.fan_only_started_at = None
        st.last_commanded_hvac_mode = new_mode
        st.last_strategy = decision.strategy
        active_ids = tuple(z.entity_id for z in decision.zone_commands if z.hvac_mode != "off")
        if active_ids:
            st.last_active_zone_ids = active_ids
        return decision

    def _check_duct_safety(
        self, snapshot: ClimateSnapshot, ref_temp: float | None
    ) -> tuple[bool, str | None]:
        """Verify in-duct supply temperature is not too hot before/during fan_only operation."""
        cfg = self.config
        st = self.state
        now = snapshot.now

        if st.hot_duct_backoff_until is not None:
            if now < st.hot_duct_backoff_until:
                return (
                    True,
                    f"hot-duct protection backoff until {st.hot_duct_backoff_until.strftime('%H:%M')}",
                )
            st.hot_duct_backoff_until = None

        duct = snapshot.duct_temp_c
        if duct is None:
            if snapshot.outdoor_temp_c is not None:
                if snapshot.outdoor_temp_c >= cfg.max_vent_supply_temp_c:
                    return (
                        True,
                        f"outdoor air too hot ({snapshot.outdoor_temp_c:.1f}°C >= "
                        f"{cfg.max_vent_supply_temp_c:.1f}°C limit)",
                    )
                if ref_temp is not None and snapshot.outdoor_temp_c > ref_temp + 1.5:
                    return (
                        True,
                        f"outdoor air ({snapshot.outdoor_temp_c:.1f}°C) warmer than indoor "
                        f"({ref_temp:.1f}°C)",
                    )
            return False, None

        is_fan_moving = (
            st.fan_only_started_at is not None
            and (now - st.fan_only_started_at) >= timedelta(minutes=2)
        )

        # 1. Absolute ceiling: never blow supply air at or above max_vent_supply_temp_c
        if duct >= cfg.max_vent_supply_temp_c:
            if is_fan_moving:
                st.hot_duct_backoff_until = now + timedelta(minutes=cfg.hot_duct_backoff_minutes)
            return (
                True,
                f"supply air too hot ({duct:.1f}°C >= {cfg.max_vent_supply_temp_c:.1f}°C limit)",
            )

        # 2. Live moving supply air: abort & back off 30 min if warmer than indoor rooms
        if is_fan_moving and ref_temp is not None and duct > ref_temp + 0.5:
            st.hot_duct_backoff_until = now + timedelta(minutes=cfg.hot_duct_backoff_minutes)
            return (
                True,
                f"moving supply air ({duct:.1f}°C) warmer than indoor ({ref_temp:.1f}°C); "
                f"backing off {cfg.hot_duct_backoff_minutes} min",
            )

        # 3. Stagnant plenum air before fan starts: don't even try if plenum is baking hot
        if not is_fan_moving and ref_temp is not None and duct > ref_temp + 2.5:
            return (
                True,
                f"plenum supply air too hot ({duct:.1f}°C vs {ref_temp:.1f}°C indoor)",
            )

        return False, None

    def _check_early_free_period(
        self,
        snapshot: ClimateSnapshot,
        free_active: bool,
        usable_kwh: float | None,
    ) -> tuple[bool, str | None]:
        """Start free-period thermal banking early if ample battery sits before the free window."""
        cfg = self.config
        st = self.state
        if (
            free_active
            or not cfg.enable_free_period
            or not cfg.has_battery
            or cfg.free_early_start_minutes <= 0
            or snapshot.battery_soc_pct is None
        ):
            st.early_free_active = False
            return False, None

        early_start = _subtract_minutes(cfg.free_period_start, cfg.free_early_start_minutes)
        if not in_time_window(snapshot.now.time(), early_start, cfg.free_period_start):
            st.early_free_active = False
            return False, None

        start_str = cfg.free_period_start.strftime("%H:%M")
        soc = snapshot.battery_soc_pct

        # Optional usable-kWh gate when explicitly configured (> 0) and capacity is known
        if usable_kwh is not None and cfg.free_early_min_usable_kwh > 0.0:
            min_kwh = cfg.free_early_min_usable_kwh
            threshold = max(0.0, min_kwh - 1.5) if st.early_free_active else min_kwh
            if usable_kwh >= threshold:
                st.early_free_active = True
                return True, f"{usable_kwh:.1f} kWh usable >= {min_kwh:.1f} kWh before {start_str}"
            st.early_free_active = False
            return False, None

        # Primary configurable SOC % threshold (e.g., >= 50% with 5% hysteresis)
        min_soc = cfg.free_early_min_soc_pct
        threshold_soc = max(0.0, min_soc - 5.0) if st.early_free_active else min_soc
        if soc >= threshold_soc:
            st.early_free_active = True
            kwh_note = f" ({usable_kwh:.1f} kWh usable)" if usable_kwh is not None else ""
            return True, f"SOC {soc:.0f}%{kwh_note} >= {min_soc:.0f}% before {start_str}"
        st.early_free_active = False
        return False, None

    def _update_solar_surplus(self, pv_power_kw: float | None) -> bool:
        if pv_power_kw is None:
            self.state.solar_surplus_active = False
            return False
        if self.state.solar_surplus_active:
            self.state.solar_surplus_active = pv_power_kw >= self.config.pv_surplus_exit_kw
        else:
            self.state.solar_surplus_active = pv_power_kw >= self.config.pv_surplus_kw
        return self.state.solar_surplus_active

    def _update_high_usage_guard(
        self, snapshot: ClimateSnapshot, peak_active: bool
    ) -> tuple[bool, float | None]:
        """Track sustained high grid import (or non-solar consumption) during peak hours."""
        if not peak_active:
            self.state.high_usage_since = None
            return False, snapshot.grid_import_kw

        effective_import: float | None = None
        if snapshot.grid_import_kw is not None:
            effective_import = snapshot.grid_import_kw
        elif snapshot.consumed_power_kw is not None and (
            snapshot.pv_power_kw is None or snapshot.pv_power_kw < 1.0
        ):
            effective_import = snapshot.consumed_power_kw

        if effective_import is not None and effective_import > self.config.high_usage_limit_kw:
            if self.state.high_usage_since is None:
                self.state.high_usage_since = snapshot.now
            elapsed = snapshot.now - self.state.high_usage_since
            tripped = elapsed >= timedelta(minutes=self.config.high_usage_duration_min)
            return tripped, effective_import

        self.state.high_usage_since = None
        return False, effective_import

    def _update_cold_alert(self, snapshot: ClimateSnapshot) -> None:
        now = snapshot.now
        if now.time() >= time(7, 0) and self.state.last_alert_reset_date != now.date():
            self.state.cold_alert_latched = False
            self.state.last_alert_reset_date = now.date()

        if in_time_window(now.time(), time(0, 0), time(6, 0)):
            temps = self._collect_temps(snapshot, role="bedroom")
            if not temps and snapshot.main_current_temp_c is not None:
                temps = [snapshot.main_current_temp_c]
            if temps and min(temps) < self.config.cold_alert_temp_c:
                self.state.cold_alert_latched = True

    def _compute_battery_budget(
        self, snapshot: ClimateSnapshot, peak_active: bool
    ) -> tuple[float | None, float | None, float | None]:
        """Compute usable kWh, projected end-of-peak SOC %, and estimated HVAC runtime (h)."""
        cfg = self.config
        if (
            not cfg.has_battery
            or cfg.battery_capacity_kwh is None
            or cfg.battery_capacity_kwh <= 0
            or snapshot.battery_soc_pct is None
        ):
            return None, None, None

        soc = snapshot.battery_soc_pct
        cap = cfg.battery_capacity_kwh
        usable_pct = max(0.0, soc - cfg.battery_reserve_soc_pct)
        usable_kwh = round(cap * (usable_pct / 100.0), 2)

        hvac_duty_kw = max(0.3, cfg.hvac_power_kw * 0.65)
        if snapshot.consumed_power_kw is not None:
            raw_base = (
                snapshot.consumed_power_kw - hvac_duty_kw
                if snapshot.main_hvac_mode in COMPRESSOR_MODES
                else snapshot.consumed_power_kw
            )
            baseload_kw = min(max(0.4, raw_base), 2.5)
        else:
            baseload_kw = 0.8

        pv_kw = max(0.0, snapshot.pv_power_kw or 0.0)
        net_draw_now = baseload_kw + hvac_duty_kw - pv_kw
        if net_draw_now <= 0.1:
            est_runtime_h = 24.0
        else:
            est_runtime_h = round(min(24.0, usable_kwh / net_draw_now), 1)

        now_t = snapshot.now.time()
        if peak_active:
            hours_left = _hours_between(now_t, cfg.peak_end)
            avg_pv_kw = pv_kw * 0.5  # Evening solar tapers across remaining peak window
            net_peak_kw = max(0.0, baseload_kw + hvac_duty_kw - avg_pv_kw)
            kwh_needed = net_peak_kw * hours_left
            projected_soc = round(max(0.0, soc - (kwh_needed / cap) * 100.0), 1)
        elif in_time_window(now_t, time(6, 0), cfg.peak_start):
            peak_hours = _hours_between(cfg.peak_start, cfg.peak_end)
            kwh_needed = (baseload_kw + hvac_duty_kw) * peak_hours
            projected_soc = round(max(0.0, soc - (kwh_needed / cap) * 100.0), 1)
        else:
            projected_soc = None

        return usable_kwh, projected_soc, est_runtime_h

    def _peak_battery_status(
        self,
        soc: float | None,
        usable_kwh: float | None,
        projected_soc: float | None,
    ) -> tuple[str, str]:
        """Classify peak battery headroom as 'abundant', 'moderate', or 'low'."""
        cfg = self.config
        if soc is None:
            return (
                "low",
                f"Peak battery protection: SOC unavailable (< {cfg.peak_soc_min_pct:.0f}% min); deferring cooling",
            )

        # Capacity-aware projected SOC budgeting when battery_capacity_kwh is configured
        if (
            cfg.battery_capacity_kwh is not None
            and cfg.battery_capacity_kwh > 0
            and projected_soc is not None
            and usable_kwh is not None
        ):
            min_proj = max(cfg.projected_soc_min_pct, cfg.battery_reserve_soc_pct + 5.0)
            effective_min = (
                min_proj - 3.0
                if self.state.last_strategy == StrategyMode.PEAK_BATTERY_COOL
                else min_proj
            )
            end_str = cfg.peak_end.strftime("%H:%M")
            if soc <= cfg.battery_reserve_soc_pct or projected_soc < effective_min:
                return (
                    "low",
                    f"Peak battery protection: {soc:.0f}% SOC ({usable_kwh:.1f} kWh usable on "
                    f"{cfg.battery_capacity_kwh:.0f} kWh) projects {projected_soc:.0f}% at "
                    f"{end_str} (< {min_proj:.0f}% min); deferring cooling",
                )
            if projected_soc >= cfg.projected_soc_abundant_pct:
                return (
                    "abundant",
                    f"Peak battery-backed cooling ({soc:.0f}% SOC, {usable_kwh:.1f} kWh usable, "
                    f"projected {projected_soc:.0f}% at {end_str})",
                )
            return (
                "moderate",
                f"Peak battery-backed cooling ({soc:.0f}% SOC, {usable_kwh:.1f} kWh usable, "
                f"projected {projected_soc:.0f}% at {end_str})",
            )

        # Fallback: static SOC % thresholds when battery capacity is not configured
        if soc < cfg.peak_soc_min_pct:
            return (
                "low",
                f"Peak battery protection: SOC {soc:.0f}% < {cfg.peak_soc_min_pct:.0f}% minimum; deferring cooling",
            )
        if soc >= cfg.peak_soc_abundant_pct:
            return "abundant", f"Peak battery-backed cooling (SOC {soc:.0f}%)"
        return "moderate", f"Peak battery-backed cooling (SOC {soc:.0f}%)"

    def _classify_energy_tier(
        self,
        free_active: bool,
        cheap_overnight_active: bool,
        solar_surplus: bool,
        peak_active: bool,
        overnight_active: bool,
        battery_soc: float | None,
        usable_kwh: float | None = None,
        projected_soc: float | None = None,
    ) -> EnergyTier:
        if free_active:
            return EnergyTier.FREE_WINDOW
        if cheap_overnight_active:
            return EnergyTier.CHEAP_OVERNIGHT
        if solar_surplus:
            return EnergyTier.SOLAR_SURPLUS
        if peak_active:
            if not self.config.has_battery:
                return EnergyTier.PEAK_GRID_ONLY
            status, _ = self._peak_battery_status(
                soc=battery_soc, usable_kwh=usable_kwh, projected_soc=projected_soc
            )
            if status == "abundant":
                return EnergyTier.PEAK_ABUNDANT_BATTERY
            if status == "moderate":
                return EnergyTier.PEAK_MODERATE_BATTERY
            return EnergyTier.PEAK_LOW_BATTERY
        if overnight_active:
            return EnergyTier.OFF_PEAK_OVERNIGHT
        return EnergyTier.STANDARD

    def _calculate_ideal_temp(
        self,
        free_active: bool,
        cheap_overnight_active: bool,
        solar_surplus: bool,
        peak_active: bool,
        post_peak_evening_solar_only: bool,
        forecast_max: float | None,
    ) -> float:
        cfg = self.config
        if free_active and forecast_max is not None:
            if forecast_max > cfg.free_cool_forecast_threshold_c:
                return cfg.free_cool_target_c
            if forecast_max < cfg.free_heat_forecast_threshold_c:
                return cfg.free_heat_target_c
            return cfg.base_ideal_temp_c

        if cheap_overnight_active:
            return cfg.cheap_overnight_cool_target_c

        # Post-peak evening on solar-only homes (sun is down, peak is over): use base comfort temp
        if post_peak_evening_solar_only:
            return cfg.base_ideal_temp_c

        # Users without solar keep base comfort temp off-peak, relaxing during peak hours
        if not cfg.has_solar:
            return cfg.base_ideal_temp_c + (4.0 if peak_active else 0.0)

        if forecast_max is not None and forecast_max > 35.0:
            return cfg.base_ideal_temp_c + (1.0 if solar_surplus else 5.0)
        if forecast_max is None or forecast_max > 25.0:
            return cfg.base_ideal_temp_c + (0.0 if solar_surplus else 4.0)
        return cfg.base_ideal_temp_c + (2.0 if solar_surplus else 5.0)

    def _is_economizer_available(
        self,
        max_indoor: float | None,
        outdoor_temp: float | None,
        min_vent_temp: float,
    ) -> bool:
        if max_indoor is None or outdoor_temp is None:
            return False
        if outdoor_temp < min_vent_temp:
            return False
        cfg = self.config
        if self.state.economizer_active:
            return (
                max_indoor >= cfg.economizer_trigger_temp_c - cfg.temp_hysteresis_c
                and (max_indoor - outdoor_temp) >= 0.5
            )
        return (
            max_indoor >= cfg.economizer_trigger_temp_c
            and (max_indoor - outdoor_temp) >= cfg.economizer_delta_c
        )

    def _current_overnight_target(self, now_t: time) -> float | None:
        for step in self.config.overnight_steps:
            if in_time_window(now_t, step.start, step.end):
                return step.target_temp_c
        return None

    @staticmethod
    def _select_vent_fan_mode(
        ref_temp: float | None,
        night_quiet: bool,
        max_fan_mode: str = "high",
    ) -> str:
        temp = ref_temp if ref_temp is not None else 23.0
        if night_quiet:
            if temp > 28.0:
                desired = "medium"
            elif temp > 25.0:
                desired = "auto"
            else:
                desired = "low"
        else:
            desired = "high" if temp > 27.0 else "auto"

        rank = {"low": 1, "medium": 2, "auto": 3, "high": 4}
        cap = max_fan_mode.lower() if max_fan_mode else "high"
        if cap in rank and rank[desired] > rank[cap]:
            return cap
        return desired

    @staticmethod
    def _collect_temps(snapshot: ClimateSnapshot, role: str) -> list[float]:
        temps: list[float] = []
        if role == "bedroom":
            temps.extend(snapshot.bedroom_temps_c)
        elif role == "living":
            temps.extend(snapshot.living_temps_c)
        for zone in snapshot.zones:
            if zone.role == role and zone.current_temp_c is not None:
                temps.append(zone.current_temp_c)
        return temps

    @staticmethod
    def _all_zones_off(zones: list[ZoneReading]) -> tuple[ZoneCommand, ...]:
        return tuple(ZoneCommand(z.entity_id, "off", None) for z in zones)
