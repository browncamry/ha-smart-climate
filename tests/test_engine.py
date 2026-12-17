"""Comprehensive unit tests for SmartClimateEngine."""

from __future__ import annotations

from datetime import datetime, timedelta
import unittest

from tests.ha_stubs import install_ha_stubs

install_ha_stubs()

from custom_components.smart_climate.const import (  # noqa: E402
    EnergyTier,
    HvacTopology,
    StrategyMode,
)
from custom_components.smart_climate.engine import SmartClimateEngine  # noqa: E402
from custom_components.smart_climate.models import (  # noqa: E402
    ClimateConfig,
    ClimateSnapshot,
    ZoneReading,
)


def _zones(master: float = 23.0, kids: float = 23.0, living: float = 23.0) -> list[ZoneReading]:
    return [
        ZoneReading("climate.master_leisur", role="bedroom", current_temp_c=master),
        ZoneReading("climate.m_js_rooms", role="bedroom", current_temp_c=kids),
        ZoneReading("climate.living", role="living", current_temp_c=living),
    ]


class TestSmartClimateEngine(unittest.TestCase):
    """Test all decision branches, hysteresis, and bug fixes of the engine."""

    def test_free_period_precool_and_clean_exit(self) -> None:
        engine = SmartClimateEngine(ClimateConfig())

        # 12:30 during free period on a hot 33°C forecast day -> pre-cool bedrooms to 20°C
        snap = ClimateSnapshot(
            now=datetime(2026, 1, 15, 12, 30),
            zones=_zones(master=25.0, kids=25.0, living=26.0),
            forecast_max_temp_c=33.0,
            pv_power_kw=4.0,
        )
        dec = engine.evaluate(snap)
        self.assertEqual(dec.strategy, StrategyMode.FREE_PERIOD_PRECOOL)
        self.assertEqual(dec.energy_tier, EnergyTier.FREE_WINDOW)
        self.assertEqual(dec.recommended_hvac_mode, "cool")
        self.assertEqual(dec.effective_target_temp_c, 20.0)
        self.assertTrue(dec.free_period_active)

        cmd_map = {c.entity_id: c for c in dec.zone_commands}
        self.assertEqual(cmd_map["climate.master_leisur"].hvac_mode, "heat_cool")
        self.assertEqual(cmd_map["climate.master_leisur"].target_temp_c, 20.0)
        self.assertEqual(cmd_map["climate.m_js_rooms"].hvac_mode, "heat_cool")
        self.assertEqual(cmd_map["climate.living"].hvac_mode, "off")

        # 14:55 end of free period -> cleanly exits to IDLE even within 10 min of a mode change
        snap_end = ClimateSnapshot(
            now=datetime(2026, 1, 15, 14, 55),
            zones=_zones(master=20.5, kids=20.5, living=24.0),
            forecast_max_temp_c=33.0,
            pv_power_kw=2.0,
        )
        dec_end = engine.evaluate(snap_end)
        self.assertEqual(dec_end.strategy, StrategyMode.IDLE)
        self.assertEqual(dec_end.recommended_hvac_mode, "off")
        self.assertFalse(dec_end.free_period_active)
        self.assertFalse(dec_end.cycle_guard_held)

    def test_free_period_preheat_on_cold_day(self) -> None:
        engine = SmartClimateEngine(ClimateConfig())
        snap = ClimateSnapshot(
            now=datetime(2026, 7, 10, 13, 0),
            zones=_zones(master=17.0, kids=16.5, living=17.5),
            forecast_max_temp_c=13.5,
        )
        dec = engine.evaluate(snap)
        self.assertEqual(dec.strategy, StrategyMode.FREE_PERIOD_PREHEAT)
        self.assertEqual(dec.recommended_hvac_mode, "heat")
        self.assertEqual(dec.effective_target_temp_c, 23.0)
        # All zones including living are pre-heated
        self.assertTrue(all(c.hvac_mode == "heat_cool" and c.target_temp_c == 23.0 for c in dec.zone_commands))

    def test_solar_surplus_dynamic_ideal_temp_and_hysteresis(self) -> None:
        engine = SmartClimateEngine(ClimateConfig())

        # 10:30, forecast 38°C, PV 6.0 kW -> ideal_temp = 25.0°C, cools warm bedroom
        dec1 = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 10, 30),
                zones=_zones(master=26.0, kids=24.0, living=24.0),
                forecast_max_temp_c=38.0,
                pv_power_kw=6.0,
            )
        )
        self.assertEqual(dec1.strategy, StrategyMode.SOLAR_SURPLUS_COOL)
        self.assertEqual(dec1.ideal_temp_c, 25.0)
        self.assertTrue(dec1.solar_surplus_active)
        cmd_map = {c.entity_id: c for c in dec1.zone_commands}
        self.assertEqual(cmd_map["climate.master_leisur"].hvac_mode, "heat_cool")
        self.assertEqual(cmd_map["climate.m_js_rooms"].hvac_mode, "off")

        # Cloud dips PV to 4.0 kW (above 3.5 kW exit threshold) -> stays in solar surplus
        dec2 = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 10, 45),
                zones=_zones(master=25.8, kids=24.0, living=24.0),
                forecast_max_temp_c=38.0,
                pv_power_kw=4.0,
            )
        )
        self.assertTrue(dec2.solar_surplus_active)
        self.assertEqual(dec2.strategy, StrategyMode.SOLAR_SURPLUS_COOL)

        # PV drops to 2.0 kW -> exits solar surplus, ideal_temp shifts to 29.0°C, HVAC idles
        dec3 = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 11, 0),
                zones=_zones(master=25.8, kids=24.0, living=24.0),
                forecast_max_temp_c=38.0,
                pv_power_kw=2.0,
            )
        )
        self.assertFalse(dec3.solar_surplus_active)
        self.assertEqual(dec3.ideal_temp_c, 29.0)
        self.assertEqual(dec3.recommended_hvac_mode, "off")

    def test_peak_battery_soc_tiers(self) -> None:
        # 1. Low battery (<57%) -> protect battery, no compressor cooling
        engine_low = SmartClimateEngine(ClimateConfig())
        dec_low = engine_low.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 18, 0),
                zones=_zones(master=29.5, kids=29.0, living=29.0),
                forecast_max_temp_c=30.0,
                pv_power_kw=0.2,
                battery_soc_pct=45.0,
                outdoor_temp_c=32.0,
            )
        )
        self.assertEqual(dec_low.strategy, StrategyMode.PEAK_BATTERY_PROTECT)
        self.assertEqual(dec_low.energy_tier, EnergyTier.PEAK_LOW_BATTERY)
        self.assertEqual(dec_low.recommended_hvac_mode, "off")

        # 2. Moderate battery (65%) -> cool to ideal_temp (28°C on 30°C day)
        engine_mid = SmartClimateEngine(ClimateConfig())
        dec_mid = engine_mid.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 18, 0),
                zones=_zones(master=28.8, kids=26.0, living=29.0),
                forecast_max_temp_c=30.0,
                pv_power_kw=0.2,
                battery_soc_pct=65.0,
                outdoor_temp_c=32.0,
            )
        )
        self.assertEqual(dec_mid.strategy, StrategyMode.PEAK_BATTERY_COOL)
        self.assertEqual(dec_mid.energy_tier, EnergyTier.PEAK_MODERATE_BATTERY)
        self.assertEqual(dec_mid.recommended_hvac_mode, "cool")
        self.assertEqual(dec_mid.effective_target_temp_c, 28.0)

        # 3. Abundant battery (85%) -> 1°C comfort bonus (27°C), NOT a buggy 20°C flip
        engine_high = SmartClimateEngine(ClimateConfig())
        dec_high = engine_high.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 18, 0),
                zones=_zones(master=27.5, kids=23.0, living=25.0),
                forecast_max_temp_c=30.0,
                pv_power_kw=0.2,
                battery_soc_pct=85.0,
                outdoor_temp_c=32.0,
            )
        )
        self.assertEqual(dec_high.strategy, StrategyMode.PEAK_BATTERY_COOL)
        self.assertEqual(dec_high.energy_tier, EnergyTier.PEAK_ABUNDANT_BATTERY)
        self.assertEqual(dec_high.effective_target_temp_c, 27.0)

        # 4. Abundant battery (85%) when rooms are already cool -> stays IDLE (fixes YAML bug)
        engine_cool = SmartClimateEngine(ClimateConfig())
        dec_cool = engine_cool.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 18, 0),
                zones=_zones(master=23.0, kids=22.5, living=23.0),
                forecast_max_temp_c=30.0,
                pv_power_kw=0.2,
                battery_soc_pct=85.0,
            )
        )
        self.assertEqual(dec_cool.strategy, StrategyMode.IDLE)
        self.assertEqual(dec_cool.recommended_hvac_mode, "off")

    def test_high_grid_import_guard_replaces_buggy_pv_shutoff(self) -> None:
        engine = SmartClimateEngine(ClimateConfig())
        t0 = datetime(2026, 1, 15, 17, 30)

        # High PV alone does NOT trip the guard
        dec_pv = engine.evaluate(
            ClimateSnapshot(
                now=t0,
                zones=_zones(master=29.0, kids=29.0),
                pv_power_kw=6.0,
                grid_import_kw=0.0,
                battery_soc_pct=80.0,
            )
        )
        self.assertFalse(dec_pv.high_usage_guard_active)

        # High grid import (>4 kW) starts timer at t0, still not tripped at +20 min
        for offset in (0, 20):
            dec = engine.evaluate(
                ClimateSnapshot(
                    now=t0 + timedelta(minutes=offset),
                    zones=_zones(master=29.0, kids=29.0),
                    pv_power_kw=0.0,
                    grid_import_kw=4.8,
                    battery_soc_pct=80.0,
                )
            )
            self.assertFalse(dec.high_usage_guard_active)

        # At +30 min sustained -> shuts off HVAC immediately
        dec_trip = engine.evaluate(
            ClimateSnapshot(
                now=t0 + timedelta(minutes=30),
                zones=_zones(master=29.0, kids=29.0),
                pv_power_kw=0.0,
                grid_import_kw=4.8,
                battery_soc_pct=80.0,
            )
        )
        self.assertTrue(dec_trip.high_usage_guard_active)
        self.assertEqual(dec_trip.strategy, StrategyMode.HIGH_USAGE_SHUTOFF)
        self.assertEqual(dec_trip.recommended_hvac_mode, "off")

    def test_overnight_stepped_heating_and_5am_living_warmup(self) -> None:
        # 23:00 -> step target 19.0°C
        engine = SmartClimateEngine(ClimateConfig())
        dec1 = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 7, 10, 23, 0),
                zones=_zones(master=19.5, kids=18.2, living=17.0),
            )
        )
        self.assertEqual(dec1.strategy, StrategyMode.OVERNIGHT_HEAT)
        self.assertEqual(dec1.recommended_hvac_mode, "heat")
        self.assertEqual(dec1.effective_target_temp_c, 19.0)
        cmd_map = {c.entity_id: c for c in dec1.zone_commands}
        self.assertEqual(cmd_map["climate.living"].hvac_mode, "off")

        # 04:00 -> step target 21.0°C
        dec2 = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 7, 11, 4, 0),
                zones=_zones(master=20.0, kids=20.2, living=17.0),
            )
        )
        self.assertEqual(dec2.effective_target_temp_c, 21.0)

        # 05:10 -> bedrooms warm (22°C), living cold (17°C) -> morning warm-up living only
        engine2 = SmartClimateEngine(ClimateConfig())
        dec3 = engine2.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 7, 11, 5, 10),
                zones=_zones(master=22.0, kids=22.0, living=17.0),
            )
        )
        self.assertEqual(dec3.strategy, StrategyMode.MORNING_WARMUP)
        self.assertEqual(dec3.recommended_hvac_mode, "heat")
        cmd_map3 = {c.entity_id: c for c in dec3.zone_commands}
        self.assertEqual(cmd_map3["climate.living"].hvac_mode, "heat_cool")
        self.assertEqual(cmd_map3["climate.living"].target_temp_c, 20.0)
        self.assertEqual(cmd_map3["climate.master_leisur"].hvac_mode, "off")

        # 05:55 -> overnight window ends cleanly
        dec4 = engine2.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 7, 11, 5, 55),
                zones=_zones(master=22.0, kids=22.0, living=19.5),
            )
        )
        self.assertEqual(dec4.strategy, StrategyMode.IDLE)
        self.assertEqual(dec4.recommended_hvac_mode, "off")

        # Morning living warm-up disabled via config -> stays IDLE at 05:10 even if living is 17°C
        engine_no_warmup = SmartClimateEngine(ClimateConfig(enable_morning_warmup=False))
        dec5 = engine_no_warmup.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 7, 11, 5, 10),
                zones=_zones(master=22.0, kids=22.0, living=17.0),
            )
        )
        self.assertEqual(dec5.strategy, StrategyMode.IDLE)
        self.assertEqual(dec5.recommended_hvac_mode, "off")

    def test_economizer_free_cooling_fresh_air_vs_recirculating(self) -> None:
        # 1. With fresh-air / economy-cycle intake damper -> runs fan_only automatically
        fresh_engine = SmartClimateEngine(ClimateConfig(has_fresh_air_intake=True))
        dec_fresh = fresh_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 19, 30),
                zones=_zones(master=26.0, kids=25.5, living=25.0),
                outdoor_temp_c=21.0,
                forecast_max_temp_c=30.0,
                battery_soc_pct=40.0,
            )
        )
        self.assertTrue(dec_fresh.economizer_available)
        self.assertEqual(dec_fresh.strategy, StrategyMode.ECONOMIZER_FREE_COOL)
        self.assertEqual(dec_fresh.recommended_hvac_mode, "fan_only")
        self.assertEqual(dec_fresh.damper_max_pct, 100)

        # 2. Recirculating system with comfort fan disabled, uniform warm rooms & low CO2 -> stays IDLE
        #    with economizer_available=True and 'open windows' tip
        recirc_engine = SmartClimateEngine(
            ClimateConfig(has_fresh_air_intake=False, enable_comfort_fan=False)
        )
        dec_recirc = recirc_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 21, 30),
                zones=_zones(master=26.6, kids=26.2, living=26.0),
                outdoor_temp_c=22.8,
                co2_readings_ppm=[520.0],
                forecast_max_temp_c=30.0,
            )
        )
        self.assertTrue(dec_recirc.economizer_available)
        self.assertEqual(dec_recirc.strategy, StrategyMode.IDLE)
        self.assertEqual(dec_recirc.recommended_hvac_mode, "off")
        self.assertIn("open windows", dec_recirc.reason.lower())

        # 3. Recirculating system with large indoor spread (27°C bedroom vs 23.5°C living) -> mixes
        dec_mix = recirc_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 21, 45),
                zones=_zones(master=27.0, kids=26.5, living=23.5),
                outdoor_temp_c=22.8,
                co2_readings_ppm=[520.0],
            )
        )
        self.assertEqual(dec_mix.strategy, StrategyMode.AIR_QUALITY_VENT)
        self.assertEqual(dec_mix.recommended_hvac_mode, "fan_only")
        self.assertIn("recirculating balance", dec_mix.reason.lower())

        # 4. Custom damper percentages & max ventilation fan cap for duct pressure safety
        capped_engine = SmartClimateEngine(
            ClimateConfig(
                vent_damper_mild_pct=70,
                vent_damper_warm_pct=90,
                vent_max_fan_mode="low",
            )
        )
        dec_capped = capped_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 3, 10, 15, 0),
                zones=_zones(master=28.0, kids=27.5),
                co2_readings_ppm=[900.0],
                outdoor_temp_c=24.0,
            )
        )
        self.assertEqual(dec_capped.strategy, StrategyMode.AIR_QUALITY_VENT)
        self.assertEqual(dec_capped.recommended_fan_mode, "low")
        self.assertEqual(dec_capped.damper_max_pct, 90)

        dec_mild = capped_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 3, 10, 15, 30),
                zones=_zones(master=22.0, kids=22.0),
                co2_readings_ppm=[900.0],
                outdoor_temp_c=21.0,
            )
        )
        self.assertEqual(dec_mild.damper_max_pct, 70)

    def test_air_quality_co2_hysteresis_and_peak_dry_fallback(self) -> None:
        engine = SmartClimateEngine(ClimateConfig())
        t0 = datetime(2026, 3, 10, 21, 30)

        # CO2 820 ppm -> triggers ventilation
        dec1 = engine.evaluate(
            ClimateSnapshot(
                now=t0,
                zones=_zones(master=23.5, kids=23.5),
                co2_readings_ppm=[820.0],
                humidity_readings_pct=[50.0],
                outdoor_temp_c=22.0,
            )
        )
        self.assertEqual(dec1.strategy, StrategyMode.AIR_QUALITY_VENT)
        self.assertEqual(dec1.recommended_hvac_mode, "fan_only")

        # CO2 drops to 710 ppm (above 670 ppm hysteresis exit) -> stays ventilating
        dec2 = engine.evaluate(
            ClimateSnapshot(
                now=t0 + timedelta(minutes=15),
                zones=_zones(master=23.5, kids=23.5),
                co2_readings_ppm=[710.0],
                humidity_readings_pct=[50.0],
                outdoor_temp_c=22.0,
            )
        )
        self.assertEqual(dec2.strategy, StrategyMode.AIR_QUALITY_VENT)

        # CO2 drops to 650 ppm -> stops ventilating & resets damper min to 0
        dec3 = engine.evaluate(
            ClimateSnapshot(
                now=t0 + timedelta(minutes=30),
                zones=_zones(master=23.5, kids=23.5),
                co2_readings_ppm=[650.0],
                humidity_readings_pct=[50.0],
                outdoor_temp_c=22.0,
            )
        )
        self.assertEqual(dec3.strategy, StrategyMode.IDLE)
        self.assertEqual(dec3.recommended_hvac_mode, "off")
        self.assertEqual(dec3.damper_min_pct, 0)

        # High humidity during non-peak -> dry mode
        dec4 = engine.evaluate(
            ClimateSnapshot(
                now=t0 + timedelta(minutes=45),
                zones=_zones(master=24.5, kids=24.5),
                humidity_readings_pct=[62.0],
                outdoor_temp_c=23.0,
            )
        )
        self.assertEqual(dec4.strategy, StrategyMode.AIR_QUALITY_DRY)
        self.assertEqual(dec4.recommended_hvac_mode, "dry")
        self.assertEqual(dec4.recommended_fan_mode, "low")

        # High humidity during peak with LOW battery -> falls back to fan_only
        engine_peak = SmartClimateEngine(ClimateConfig())
        dec_peak_hum = engine_peak.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 3, 10, 18, 0),
                zones=_zones(master=24.5, kids=24.5),
                humidity_readings_pct=[65.0],
                outdoor_temp_c=24.0,
                battery_soc_pct=30.0,
            )
        )
        self.assertEqual(dec_peak_hum.strategy, StrategyMode.AIR_QUALITY_VENT)
        self.assertEqual(dec_peak_hum.recommended_hvac_mode, "fan_only")

    def test_anti_short_cycling_guard_and_override(self) -> None:
        engine = SmartClimateEngine(ClimateConfig(min_cycle_minutes=10))
        t0 = datetime(2026, 1, 15, 10, 0)

        # Enter solar cooling
        dec1 = engine.evaluate(
            ClimateSnapshot(
                now=t0,
                zones=_zones(master=26.0),
                forecast_max_temp_c=30.0,
                pv_power_kw=6.0,
            )
        )
        self.assertEqual(dec1.recommended_hvac_mode, "cool")

        # 3 minutes later PV drops -> engine wants off, but cycle guard holds 'cool'
        dec2 = engine.evaluate(
            ClimateSnapshot(
                now=t0 + timedelta(minutes=3),
                zones=_zones(master=25.0),
                forecast_max_temp_c=30.0,
                pv_power_kw=1.0,
            )
        )
        self.assertTrue(dec2.cycle_guard_held)
        self.assertEqual(dec2.recommended_hvac_mode, "cool")

        # 11 minutes later -> allowed to turn off
        dec3 = engine.evaluate(
            ClimateSnapshot(
                now=t0 + timedelta(minutes=11),
                zones=_zones(master=25.0),
                forecast_max_temp_c=30.0,
                pv_power_kw=1.0,
            )
        )
        self.assertFalse(dec3.cycle_guard_held)
        self.assertEqual(dec3.recommended_hvac_mode, "off")

        # Manual override pauses control
        engine.set_override(t0 + timedelta(minutes=60))
        dec_ov = engine.evaluate(
            ClimateSnapshot(
                now=t0 + timedelta(minutes=20),
                main_hvac_mode="cool",
                zones=_zones(master=22.0),
            )
        )
        self.assertEqual(dec_ov.strategy, StrategyMode.MANUAL_OVERRIDE)
        self.assertEqual(dec_ov.recommended_hvac_mode, "cool")

    def test_min_run_30min_coasting_at_current_temp_and_min_off_cooldown(self) -> None:
        # Default: min_run_minutes=30, min_off_minutes=15
        engine = SmartClimateEngine(ClimateConfig())
        t0 = datetime(2026, 1, 15, 10, 0)

        # 10:00 -> Solar surplus cools master zone (26.2°C -> 24.0°C); kids/living stay off
        dec1 = engine.evaluate(
            ClimateSnapshot(
                now=t0,
                zones=_zones(master=26.2, kids=22.5, living=22.5),
                forecast_max_temp_c=30.0,
                pv_power_kw=6.0,
            )
        )
        self.assertEqual(dec1.recommended_hvac_mode, "cool")
        self.assertEqual(dec1.effective_target_temp_c, 24.0)

        # 10:12 (12 min < 30 min) -> PV drops, engine wants off, but holds 'cool' and
        # coasts active master zone at its current temp (24.6°C -> rounded 24.5°C) on low fan!
        dec_coast = engine.evaluate(
            ClimateSnapshot(
                now=t0 + timedelta(minutes=12),
                zones=_zones(master=24.6, kids=22.5, living=22.5),
                forecast_max_temp_c=30.0,
                pv_power_kw=1.0,
            )
        )
        self.assertTrue(dec_coast.cycle_guard_held)
        self.assertEqual(dec_coast.recommended_hvac_mode, "cool")
        self.assertEqual(dec_coast.recommended_fan_mode, "low")
        self.assertEqual(dec_coast.effective_target_temp_c, 24.5)
        self.assertIn("Min-run coasting", dec_coast.reason)
        cmd_map = {c.entity_id: c for c in dec_coast.zone_commands}
        self.assertEqual(cmd_map["climate.master_leisur"].hvac_mode, "heat_cool")
        self.assertEqual(cmd_map["climate.master_leisur"].target_temp_c, 24.5)
        self.assertEqual(cmd_map["climate.m_js_rooms"].hvac_mode, "off")
        self.assertEqual(cmd_map["climate.living"].hvac_mode, "off")

        # 10:31 (31 min >= 30 min) -> cleanly turns off
        dec_off = engine.evaluate(
            ClimateSnapshot(
                now=t0 + timedelta(minutes=31),
                zones=_zones(master=24.6, kids=22.5, living=22.5),
                forecast_max_temp_c=30.0,
                pv_power_kw=1.0,
            )
        )
        self.assertFalse(dec_off.cycle_guard_held)
        self.assertEqual(dec_off.recommended_hvac_mode, "off")

        # 10:38 (7 min after off < 15 min min_off) -> PV spikes back, held OFF by min-off cooldown
        dec_cooldown = engine.evaluate(
            ClimateSnapshot(
                now=t0 + timedelta(minutes=38),
                zones=_zones(master=26.0, kids=22.5, living=22.5),
                forecast_max_temp_c=30.0,
                pv_power_kw=6.5,
            )
        )
        self.assertTrue(dec_cooldown.cycle_guard_held)
        self.assertEqual(dec_cooldown.recommended_hvac_mode, "off")
        self.assertIn("Min-off cooldown", dec_cooldown.reason)

        # 10:47 (16 min after off >= 15 min) -> allowed to turn cool back ON
        dec_restart = engine.evaluate(
            ClimateSnapshot(
                now=t0 + timedelta(minutes=47),
                zones=_zones(master=26.0, kids=22.5, living=22.5),
                forecast_max_temp_c=30.0,
                pv_power_kw=6.5,
            )
        )
        self.assertFalse(dec_restart.cycle_guard_held)
        self.assertEqual(dec_restart.recommended_hvac_mode, "cool")
        self.assertEqual(dec_restart.effective_target_temp_c, 24.0)

        # Fresh startup after HA restart (unavailable -> off -> cool within 2 min) must NOT trigger min-off cooldown
        boot_engine = SmartClimateEngine(
            ClimateConfig(
                has_solar=True,
                has_battery=False,
                base_ideal_temp_c=22.0,
                peak_start=datetime(2026, 1, 15, 15, 0).time(),
                peak_end=datetime(2026, 1, 15, 21, 0).time(),
            )
        )
        # First tick right after HA boot: sensors not ready yet -> IDLE / off
        dec_boot = boot_engine.evaluate(
            ClimateSnapshot(now=datetime(2026, 1, 15, 21, 41), zones=[])
        )
        self.assertEqual(dec_boot.recommended_hvac_mode, "off")
        # 2 minutes later: sensors report 25°C -> cools immediately without bogus 15-min wait!
        dec_ready = boot_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 21, 43),
                zones=_zones(master=25.0, kids=25.0, living=25.0),
                outdoor_temp_c=22.0,
                pv_power_kw=0.0,
            )
        )
        self.assertFalse(dec_ready.cycle_guard_held)
        self.assertEqual(dec_ready.recommended_hvac_mode, "cool")
        self.assertEqual(dec_ready.effective_target_temp_c, 22.0)

    def test_no_solar_no_battery_offpeak_comfort_and_peak_protection(self) -> None:
        engine = SmartClimateEngine(
            ClimateConfig(
                has_solar=False,
                has_battery=False,
                enable_free_period=False,
                peak_allow_grid_cooling=False,
            )
        )
        # 10:30 off-peak hot day -> cools warm zone to base_ideal_temp (24.0°C)
        dec_cool = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 10, 30),
                zones=_zones(master=26.5, kids=23.0, living=26.0),
                forecast_max_temp_c=34.0,
            )
        )
        self.assertEqual(dec_cool.strategy, StrategyMode.STANDARD_COMFORT_COOL)
        self.assertEqual(dec_cool.recommended_hvac_mode, "cool")
        self.assertEqual(dec_cool.effective_target_temp_c, 24.0)
        cmd_map = {c.entity_id: c for c in dec_cool.zone_commands}
        self.assertEqual(cmd_map["climate.master_leisur"].hvac_mode, "heat_cool")
        self.assertEqual(cmd_map["climate.living"].hvac_mode, "heat_cool")
        self.assertEqual(cmd_map["climate.m_js_rooms"].hvac_mode, "off")

        # 10:30 off-peak cold winter day -> heats cold zones to 21.0°C
        winter_engine = SmartClimateEngine(
            ClimateConfig(has_solar=False, has_battery=False, enable_free_period=False)
        )
        dec_heat = winter_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 7, 15, 10, 30),
                zones=_zones(master=18.5, kids=21.5, living=18.0),
                forecast_max_temp_c=13.0,
            )
        )
        self.assertEqual(dec_heat.strategy, StrategyMode.STANDARD_COMFORT_HEAT)
        self.assertEqual(dec_heat.recommended_hvac_mode, "heat")
        self.assertEqual(dec_heat.effective_target_temp_c, 21.0)

        # 18:00 peak hours -> protects bills (PEAK_GRID_PROTECT)
        peak_engine = SmartClimateEngine(
            ClimateConfig(
                has_solar=False,
                has_battery=False,
                enable_free_period=False,
                peak_allow_grid_cooling=False,
            )
        )
        dec_peak = peak_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 18, 0),
                zones=_zones(master=29.0, kids=29.0, living=29.0),
                forecast_max_temp_c=34.0,
                outdoor_temp_c=33.0,
            )
        )
        self.assertEqual(dec_peak.strategy, StrategyMode.PEAK_GRID_PROTECT)
        self.assertEqual(dec_peak.recommended_hvac_mode, "off")

    def test_supply_temp_hot_duct_protection_and_backoff(self) -> None:
        engine = SmartClimateEngine(ClimateConfig())
        t0 = datetime(2026, 1, 15, 15, 30)

        # 1. Indoor 26.0°C, supply air 25.0°C (cool & safe) -> Mild-warm comfort breeze runs
        dec1 = engine.evaluate(
            ClimateSnapshot(
                now=t0,
                zones=_zones(master=26.0, kids=25.8, living=25.8),
                duct_temp_c=25.0,
                co2_readings_ppm=[520.0],
                pv_power_kw=1.0,
            )
        )
        self.assertEqual(dec1.strategy, StrategyMode.COMFORT_FAN_BREEZE)
        self.assertEqual(dec1.recommended_hvac_mode, "fan_only")
        self.assertFalse(dec1.hot_duct_protection_active)

        # 2. 3 minutes later, moving supply air rises to 27.0°C (> indoor 26.0 + 0.5)
        #    -> Immediately aborts fan_only and engages 30-min hot-duct backoff!
        dec2 = engine.evaluate(
            ClimateSnapshot(
                now=t0 + timedelta(minutes=3),
                zones=_zones(master=26.0, kids=25.8, living=25.8),
                duct_temp_c=27.0,
                co2_readings_ppm=[520.0],
                pv_power_kw=1.0,
            )
        )
        self.assertTrue(dec2.hot_duct_protection_active)
        self.assertEqual(dec2.strategy, StrategyMode.IDLE)
        self.assertEqual(dec2.recommended_hvac_mode, "off")

        # 3. 10 minutes later, even if duct reads 24.5°C, 30-min backoff still holds fan off
        dec3 = engine.evaluate(
            ClimateSnapshot(
                now=t0 + timedelta(minutes=13),
                zones=_zones(master=26.0, kids=25.8, living=25.8),
                duct_temp_c=24.5,
                co2_readings_ppm=[520.0],
                pv_power_kw=1.0,
            )
        )
        self.assertTrue(dec3.hot_duct_protection_active)
        self.assertEqual(dec3.recommended_hvac_mode, "off")

        # 4. 31 minutes after abort -> backoff expires and safe 24.5°C supply air resumes breeze
        dec4 = engine.evaluate(
            ClimateSnapshot(
                now=t0 + timedelta(minutes=34),
                zones=_zones(master=26.0, kids=25.8, living=25.8),
                duct_temp_c=24.5,
                co2_readings_ppm=[520.0],
                pv_power_kw=1.0,
            )
        )
        self.assertFalse(dec4.hot_duct_protection_active)
        self.assertEqual(dec4.strategy, StrategyMode.COMFORT_FAN_BREEZE)
        self.assertEqual(dec4.recommended_hvac_mode, "fan_only")

    def test_adaptive_co2_tightening_and_hot_duct_suppression(self) -> None:
        engine = SmartClimateEngine(ClimateConfig(target_co2_ppm=750.0, adaptive_co2_enabled=True))
        # Warm room (26.2°C >= base 24 + 2) tightens CO2 target to 600 ppm -> 640 ppm triggers vent!
        dec_warm = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 3, 10, 15, 30),
                zones=_zones(master=26.2, kids=26.0, living=26.0),
                duct_temp_c=25.0,
                co2_readings_ppm=[640.0],
                pv_power_kw=1.0,
            )
        )
        self.assertEqual(dec_warm.strategy, StrategyMode.AIR_QUALITY_VENT)
        self.assertEqual(dec_warm.recommended_hvac_mode, "fan_only")
        self.assertAlmostEqual(dec_warm.diagnostics["effective_co2_target_ppm"], 600.0)

        # Hot supply air (29.0°C >= 27.5°C limit) blocks 640 ppm adaptive CO2 vent
        hot_engine = SmartClimateEngine(ClimateConfig(target_co2_ppm=750.0, adaptive_co2_enabled=True))
        dec_hot = hot_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 3, 10, 15, 30),
                zones=_zones(master=26.2, kids=26.0, living=26.0),
                duct_temp_c=29.0,
                co2_readings_ppm=[640.0],
                pv_power_kw=1.0,
            )
        )
        self.assertTrue(dec_hot.hot_duct_protection_active)
        self.assertEqual(dec_hot.recommended_hvac_mode, "off")

    def test_post_cooling_residual_cold_flush(self) -> None:
        engine = SmartClimateEngine(ClimateConfig())
        # 14:50 -> Free period pre-cool active
        dec1 = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 14, 50),
                zones=_zones(master=20.5, kids=20.5, living=23.0),
                forecast_max_temp_c=33.0,
                duct_temp_c=13.5,
            )
        )
        self.assertEqual(dec1.strategy, StrategyMode.FREE_PERIOD_PRECOOL)

        # 14:55 -> Free period ends, ducts still 14.5°C (< 20.5 - 2.0) -> harvests cold air on low fan!
        dec2 = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 14, 55),
                zones=_zones(master=20.5, kids=20.5, living=23.0),
                forecast_max_temp_c=33.0,
                duct_temp_c=14.5,
                pv_power_kw=2.0,
            )
        )
        self.assertEqual(dec2.strategy, StrategyMode.RESIDUAL_COLD_FLUSH)
        self.assertEqual(dec2.recommended_hvac_mode, "fan_only")
        self.assertEqual(dec2.recommended_fan_mode, "low")

        # 15:02 -> Supply air warmed to 20.0°C (within 0.8°C of rooms) -> shuts completely off
        dec3 = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 15, 2),
                zones=_zones(master=20.5, kids=20.5, living=23.0),
                forecast_max_temp_c=33.0,
                duct_temp_c=20.0,
                pv_power_kw=2.0,
            )
        )
        self.assertEqual(dec3.strategy, StrategyMode.IDLE)
        self.assertEqual(dec3.recommended_hvac_mode, "off")

    def test_comfort_fan_outdoor_fallback_respects_solar_roof_heat(self) -> None:
        engine = SmartClimateEngine(ClimateConfig(enable_comfort_fan=True))

        # No duct sensor, sunny afternoon (PV 3.5 kW) -> blocked because roof is baking
        dec_sunny = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 15, 30),
                zones=_zones(master=26.5, kids=26.2, living=26.2),
                outdoor_temp_c=24.0,
                pv_power_kw=3.5,
                co2_readings_ppm=[500.0],
            )
        )
        self.assertEqual(dec_sunny.strategy, StrategyMode.IDLE)
        self.assertEqual(dec_sunny.recommended_hvac_mode, "off")

        # No duct sensor, evening / low sun (PV 0.2 kW) & outdoor 22.8°C vs indoor 26.5°C -> comfort breeze!
        dec_evening = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 21, 30),
                zones=_zones(master=26.5, kids=26.2, living=26.2),
                outdoor_temp_c=22.8,
                pv_power_kw=0.2,
                co2_readings_ppm=[500.0],
            )
        )
        self.assertEqual(dec_evening.strategy, StrategyMode.COMFORT_FAN_BREEZE)
        self.assertEqual(dec_evening.recommended_hvac_mode, "fan_only")
        self.assertEqual(dec_evening.recommended_fan_mode, "auto")

    def test_early_free_period_start_with_ample_battery(self) -> None:
        cfg = ClimateConfig(
            has_battery=True,
            battery_capacity_kwh=24.0,
            battery_reserve_soc_pct=15.0,
            free_early_start_minutes=60,
            free_early_min_usable_kwh=9.0,
        )
        engine = SmartClimateEngine(cfg)

        # 10:45 (75 min before 12:00 -> outside 60-min early window) -> does NOT start early
        dec_too_early = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 10, 45),
                zones=_zones(master=24.0, kids=24.0),
                forecast_max_temp_c=35.0,
                battery_soc_pct=70.0,  # 13.2 kWh usable
                pv_power_kw=2.0,
            )
        )
        self.assertEqual(dec_too_early.strategy, StrategyMode.IDLE)

        # 11:10 (50 min before 12:00) with 60% SOC = 10.8 kWh usable (>= 9.0 kWh) -> starts pre-cool early!
        dec_early = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 11, 10),
                zones=_zones(master=24.0, kids=24.0),
                forecast_max_temp_c=35.0,
                battery_soc_pct=60.0,  # 24 * (60-15)/100 = 10.8 kWh usable
                pv_power_kw=2.0,
            )
        )
        self.assertEqual(dec_early.strategy, StrategyMode.FREE_PERIOD_PRECOOL)
        self.assertEqual(dec_early.recommended_hvac_mode, "cool")
        self.assertEqual(dec_early.effective_target_temp_c, 20.0)
        self.assertFalse(dec_early.free_period_active)
        self.assertTrue(dec_early.diagnostics["early_free_active"])
        self.assertIn("Early free-period thermal banking", dec_early.reason)

        # 11:25 battery dips to 50% SOC = 8.4 kWh usable (above 7.5 kWh hysteresis exit) -> stays banking!
        dec_hyst = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 11, 25),
                zones=_zones(master=22.0, kids=22.0),
                forecast_max_temp_c=35.0,
                battery_soc_pct=50.0,
                pv_power_kw=2.0,
            )
        )
        self.assertEqual(dec_hyst.strategy, StrategyMode.FREE_PERIOD_PRECOOL)

        # Fresh engine at 11:15 with low battery (45% = 7.2 kWh < 9.0 kWh) -> waits until 12:00
        dec_low = SmartClimateEngine(cfg).evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 11, 15),
                zones=_zones(master=24.0, kids=24.0),
                forecast_max_temp_c=35.0,
                battery_soc_pct=45.0,
                pv_power_kw=2.0,
            )
        )
        self.assertEqual(dec_low.strategy, StrategyMode.IDLE)

        # Configurable SOC % mode (default free_early_min_usable_kwh=0.0): 2 hours before free period at 50% SOC!
        soc_engine = SmartClimateEngine(
            ClimateConfig(
                has_battery=True,
                battery_capacity_kwh=24.0,
                free_early_start_minutes=120,  # 2 hours before 12:00 -> 10:00
                free_early_min_soc_pct=50.0,
                free_early_min_usable_kwh=0.0,
            )
        )
        dec_soc_ok = soc_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 10, 15),
                zones=_zones(master=24.0, kids=24.0),
                forecast_max_temp_c=35.0,
                battery_soc_pct=52.0,
                pv_power_kw=2.0,
            )
        )
        self.assertEqual(dec_soc_ok.strategy, StrategyMode.FREE_PERIOD_PRECOOL)
        self.assertIn("52%", dec_soc_ok.reason)

        # Hysteresis holds down to 46% (>= 45% exit)
        dec_soc_hyst = soc_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 10, 35),
                zones=_zones(master=22.0, kids=22.0),
                forecast_max_temp_c=35.0,
                battery_soc_pct=46.0,
                pv_power_kw=2.0,
            )
        )
        self.assertEqual(dec_soc_hyst.strategy, StrategyMode.FREE_PERIOD_PRECOOL)

        # Static SOC mode (no battery capacity configured) at 11:15 with 55% SOC (>= 50% default) -> starts early
        static_engine = SmartClimateEngine(ClimateConfig(has_battery=True, battery_capacity_kwh=None))
        dec_static = static_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 7, 10, 11, 15),
                zones=_zones(master=18.0, kids=18.0, living=18.0),
                forecast_max_temp_c=13.0,
                battery_soc_pct=55.0,
            )
        )
        self.assertEqual(dec_static.strategy, StrategyMode.FREE_PERIOD_PREHEAT)
        self.assertEqual(dec_static.effective_target_temp_c, 23.0)

    def test_pre_peak_solar_thermal_banking_for_solar_only_home(self) -> None:
        # 12 kW solar-only home (no battery, no free tariff), peak 15:00-21:00, 3h lead (12:00-15:00)
        cfg = ClimateConfig(
            has_solar=True,
            has_battery=False,
            enable_free_period=False,
            enable_solar_banking=True,
            solar_banking_lead_minutes=180,
            peak_start=datetime(2026, 1, 15, 15, 0).time(),
            peak_end=datetime(2026, 1, 15, 21, 0).time(),
            pv_surplus_kw=4.0,
        )
        engine = SmartClimateEngine(cfg)

        # 13:00 sunny (8.5 kW PV, 0 kW grid import, 34°C forecast) -> banks whole house to 20°C!
        dec_bank = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 13, 0),
                zones=_zones(master=23.0, kids=23.0, living=23.0),
                forecast_max_temp_c=34.0,
                pv_power_kw=8.5,
                grid_import_kw=0.0,
            )
        )
        self.assertEqual(dec_bank.strategy, StrategyMode.SOLAR_THERMAL_BANK_COOL)
        self.assertEqual(dec_bank.recommended_hvac_mode, "cool")
        self.assertEqual(dec_bank.effective_target_temp_c, 20.0)
        self.assertTrue(all(c.hvac_mode == "heat_cool" and c.target_temp_c == 20.0 for c in dec_bank.zone_commands))

        # Cloudy midday (2.0 kW PV < 4.0 kW) -> does NOT pull paid grid power
        dec_cloudy = SmartClimateEngine(cfg).evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 13, 0),
                zones=_zones(master=23.0, kids=23.0, living=23.0),
                forecast_max_temp_c=34.0,
                pv_power_kw=2.0,
                grid_import_kw=0.2,
            )
        )
        self.assertEqual(dec_cloudy.strategy, StrategyMode.IDLE)

        # High appliance load causing grid import > 0.5 kW despite PV -> skips banking
        dec_importing = SmartClimateEngine(cfg).evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 13, 0),
                zones=_zones(master=23.0, kids=23.0, living=23.0),
                forecast_max_temp_c=34.0,
                pv_power_kw=6.0,
                grid_import_kw=1.8,
            )
        )
        self.assertNotEqual(dec_importing.strategy, StrategyMode.SOLAR_THERMAL_BANK_COOL)

        # Solar + battery home opted into solar banking waits until battery >= 90% SOC
        bat_cfg = ClimateConfig(
            has_solar=True,
            has_battery=True,
            enable_free_period=False,
            enable_solar_banking=True,
            peak_start=datetime(2026, 1, 15, 15, 0).time(),
        )
        dec_bat_charging = SmartClimateEngine(bat_cfg).evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 13, 0),
                zones=_zones(master=23.0, kids=23.0, living=23.0),
                forecast_max_temp_c=34.0,
                pv_power_kw=7.0,
                battery_soc_pct=75.0,
            )
        )
        self.assertEqual(dec_bat_charging.strategy, StrategyMode.IDLE)

        dec_bat_full = SmartClimateEngine(bat_cfg).evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 13, 0),
                zones=_zones(master=23.0, kids=23.0, living=23.0),
                forecast_max_temp_c=34.0,
                pv_power_kw=7.0,
                battery_soc_pct=96.0,
            )
        )
        self.assertEqual(dec_bat_full.strategy, StrategyMode.SOLAR_THERMAL_BANK_COOL)

    def test_cold_room_overnight_alert_latch_and_reset(self) -> None:
        engine = SmartClimateEngine(ClimateConfig(cold_alert_temp_c=22.0))

        # 02:00 bedroom 21.2°C -> latches cold room alert
        dec1 = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 7, 10, 2, 0),
                bedroom_temps_c=[21.2],
            )
        )
        self.assertTrue(dec1.cold_room_alert)

        # 07:05 -> resets latch
        dec2 = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 7, 10, 7, 5),
                bedroom_temps_c=[21.5],
            )
        )
        self.assertFalse(dec2.cold_room_alert)
        self.assertFalse(engine.state.cold_alert_latched)

    def test_no_battery_peak_grid_protection_and_opt_in(self) -> None:
        # Solar-only home (no battery): peak grid cooling deferred by default
        engine = SmartClimateEngine(
            ClimateConfig(has_battery=False, has_solar=True, peak_allow_grid_cooling=False)
        )
        dec = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 18, 0),
                zones=_zones(master=29.5, kids=29.0),
                forecast_max_temp_c=31.0,
                pv_power_kw=0.5,
                outdoor_temp_c=32.0,
            )
        )
        self.assertEqual(dec.energy_tier, EnergyTier.PEAK_GRID_ONLY)
        self.assertEqual(dec.strategy, StrategyMode.PEAK_GRID_PROTECT)
        self.assertEqual(dec.recommended_hvac_mode, "off")

        # When peak_allow_grid_cooling=True, allows cooling to conservative ideal_temp (28°C)
        engine_optin = SmartClimateEngine(
            ClimateConfig(has_battery=False, has_solar=True, peak_allow_grid_cooling=True)
        )
        dec_optin = engine_optin.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 18, 0),
                zones=_zones(master=29.5, kids=25.0),
                forecast_max_temp_c=31.0,
                pv_power_kw=0.5,
                outdoor_temp_c=32.0,
            )
        )
        self.assertEqual(dec_optin.strategy, StrategyMode.PEAK_BATTERY_COOL)
        self.assertEqual(dec_optin.recommended_hvac_mode, "cool")
        self.assertEqual(dec_optin.effective_target_temp_c, 28.0)

    def test_single_zone_and_multi_split_topologies(self) -> None:
        # Single-zone thermostat with no child zones, no CO2, no humidity, flat overnight heat
        sz_engine = SmartClimateEngine(
            ClimateConfig(
                hvac_topology=HvacTopology.SINGLE_ZONE,
                has_battery=False,
                has_solar=False,
                enable_free_period=False,
                overnight_use_stepped_curve=False,
                overnight_flat_target_c=19.5,
            )
        )
        dec_sz = sz_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 7, 10, 23, 30),
                main_current_temp_c=18.0,
            )
        )
        self.assertEqual(dec_sz.strategy, StrategyMode.OVERNIGHT_HEAT)
        self.assertEqual(dec_sz.recommended_hvac_mode, "heat")
        self.assertEqual(dec_sz.effective_target_temp_c, 19.5)
        self.assertEqual(dec_sz.zone_commands, ())

        # Multi-split: independent units get direct 'cool' mode (not 'heat_cool')
        ms_engine = SmartClimateEngine(
            ClimateConfig(hvac_topology=HvacTopology.MULTI_SPLIT)
        )
        dec_ms = ms_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 11, 0),
                zones=_zones(master=26.0, kids=22.0, living=25.5),
                forecast_max_temp_c=30.0,
                pv_power_kw=6.0,
            )
        )
        self.assertEqual(dec_ms.strategy, StrategyMode.SOLAR_SURPLUS_COOL)
        cmd_map = {c.entity_id: c for c in dec_ms.zone_commands}
        self.assertEqual(cmd_map["climate.master_leisur"].hvac_mode, "cool")
        self.assertEqual(cmd_map["climate.living"].hvac_mode, "cool")
        self.assertEqual(cmd_map["climate.m_js_rooms"].hvac_mode, "off")

    def test_feature_toggles_disable_free_period_and_overnight_heating(self) -> None:
        engine = SmartClimateEngine(
            ClimateConfig(enable_free_period=False, enable_overnight_heating=False)
        )
        # 12:30 hot day without free period enabled -> does NOT pre-cool
        dec_day = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 12, 30),
                zones=_zones(master=25.0, kids=25.0),
                forecast_max_temp_c=34.0,
                pv_power_kw=2.0,
            )
        )
        self.assertFalse(dec_day.free_period_active)
        self.assertEqual(dec_day.strategy, StrategyMode.IDLE)

        # 02:00 cold night without overnight heating enabled -> stays IDLE
        dec_night = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 7, 10, 2, 0),
                zones=_zones(master=17.0, kids=17.0),
            )
        )
        self.assertEqual(dec_night.strategy, StrategyMode.IDLE)

    def test_battery_capacity_small_vs_large_projected_soc(self) -> None:
        # 1. Small 8 kWh battery at 60% SOC @ 17:00 (4h peak left) -> prudent protect!
        small_engine = SmartClimateEngine(
            ClimateConfig(
                has_battery=True,
                battery_capacity_kwh=8.0,
                battery_reserve_soc_pct=15.0,
                hvac_power_kw=2.5,
            )
        )
        dec_small = small_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 17, 0),
                zones=_zones(master=29.0, kids=29.0),
                forecast_max_temp_c=31.0,
                battery_soc_pct=60.0,
                outdoor_temp_c=33.0,
                pv_power_kw=0.0,
            )
        )
        self.assertAlmostEqual(dec_small.usable_battery_kwh, 3.6)
        self.assertLess(dec_small.projected_end_of_peak_soc_pct, 20.0)
        self.assertEqual(dec_small.energy_tier, EnergyTier.PEAK_LOW_BATTERY)
        self.assertEqual(dec_small.strategy, StrategyMode.PEAK_BATTERY_PROTECT)
        self.assertEqual(dec_small.recommended_hvac_mode, "off")

        # 2. Large 32 kWh battery at 50% SOC @ 18:30 (2.5h peak left) -> allows cooling!
        large_engine = SmartClimateEngine(
            ClimateConfig(
                has_battery=True,
                battery_capacity_kwh=32.0,
                battery_reserve_soc_pct=15.0,
                hvac_power_kw=2.5,
            )
        )
        dec_large = large_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 18, 30),
                zones=_zones(master=29.0, kids=25.0),
                forecast_max_temp_c=31.0,
                battery_soc_pct=50.0,
                outdoor_temp_c=32.0,
                pv_power_kw=0.0,
            )
        )
        self.assertAlmostEqual(dec_large.usable_battery_kwh, 11.2)
        self.assertGreater(dec_large.projected_end_of_peak_soc_pct, 25.0)
        self.assertEqual(dec_large.energy_tier, EnergyTier.PEAK_MODERATE_BATTERY)
        self.assertEqual(dec_large.strategy, StrategyMode.PEAK_BATTERY_COOL)
        self.assertEqual(dec_large.effective_target_temp_c, 28.0)

        # 3. Large 32 kWh battery at 75% SOC @ 19:00 -> abundant projected SOC, -1°C bonus!
        dec_abundant = large_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 19, 0),
                zones=_zones(master=27.6, kids=25.0),
                forecast_max_temp_c=31.0,
                battery_soc_pct=75.0,
                outdoor_temp_c=31.0,
                pv_power_kw=0.0,
            )
        )
        self.assertGreaterEqual(dec_abundant.projected_end_of_peak_soc_pct, 45.0)
        self.assertEqual(dec_abundant.energy_tier, EnergyTier.PEAK_ABUNDANT_BATTERY)
        self.assertEqual(dec_abundant.effective_target_temp_c, 27.0)

    def test_time_remaining_in_peak_scales_prudency(self) -> None:
        # 13.5 kWh Powerwall at 50% SOC: blocked at 17:00 (4h left), allowed at 20:15 (0.75h left)
        cfg = ClimateConfig(
            has_battery=True,
            battery_capacity_kwh=13.5,
            battery_reserve_soc_pct=15.0,
            hvac_power_kw=2.5,
        )
        dec_early = SmartClimateEngine(cfg).evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 17, 0),
                zones=_zones(master=29.0),
                forecast_max_temp_c=31.0,
                battery_soc_pct=50.0,
                outdoor_temp_c=32.0,
            )
        )
        self.assertEqual(dec_early.strategy, StrategyMode.PEAK_BATTERY_PROTECT)

        dec_late = SmartClimateEngine(cfg).evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 20, 15),
                zones=_zones(master=29.0),
                forecast_max_temp_c=31.0,
                battery_soc_pct=50.0,
                outdoor_temp_c=32.0,
            )
        )
        self.assertEqual(dec_late.strategy, StrategyMode.PEAK_BATTERY_COOL)
        self.assertEqual(dec_late.recommended_hvac_mode, "cool")

    def test_cheap_overnight_full_comfort_cool_heat_and_clean_exit(self) -> None:
        # 1. Disabled by default: warm summer night at 01:00 stays IDLE
        default_engine = SmartClimateEngine(ClimateConfig())
        dec_default = default_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 1, 0),
                zones=_zones(master=25.5, kids=25.0, living=26.0),
                pv_power_kw=0.0,
                battery_soc_pct=15.0,
            )
        )
        self.assertEqual(dec_default.strategy, StrategyMode.IDLE)

        # 2. Enabled (00:00-06:00, cool 22°C, heat 21°C, bedrooms only): cools freely despite 10% SOC & 0 PV
        cfg = ClimateConfig(
            enable_cheap_overnight=True,
            cheap_overnight_cool_target_c=22.0,
            cheap_overnight_heat_target_c=21.0,
            cheap_overnight_include_living=False,
        )
        engine = SmartClimateEngine(cfg)
        dec_cool = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 1, 0),
                zones=_zones(master=25.0, kids=24.5, living=26.5),
                pv_power_kw=0.0,
                battery_soc_pct=10.0,
            )
        )
        self.assertEqual(dec_cool.energy_tier, EnergyTier.CHEAP_OVERNIGHT)
        self.assertEqual(dec_cool.strategy, StrategyMode.CHEAP_OVERNIGHT_COOL)
        self.assertEqual(dec_cool.recommended_hvac_mode, "cool")
        self.assertEqual(dec_cool.effective_target_temp_c, 22.0)
        cmd_map = {c.entity_id: c for c in dec_cool.zone_commands}
        self.assertEqual(cmd_map["climate.master_leisur"].hvac_mode, "heat_cool")
        self.assertEqual(cmd_map["climate.m_js_rooms"].hvac_mode, "heat_cool")
        self.assertEqual(cmd_map["climate.living"].hvac_mode, "off")

        # 3. Clean exit at 06:00 bypasses min-run hold so paid morning tariff isn't wasted
        dec_exit = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 6, 0),
                main_hvac_mode="cool",
                zones=_zones(master=22.5, kids=22.5, living=24.0),
                pv_power_kw=0.0,
                battery_soc_pct=10.0,
            )
        )
        self.assertEqual(dec_exit.strategy, StrategyMode.IDLE)
        self.assertEqual(dec_exit.recommended_hvac_mode, "off")
        self.assertFalse(dec_exit.cycle_guard_held)

        # 4. Cold winter night with include_living=True heats whole house freely to 21°C
        winter_engine = SmartClimateEngine(
            ClimateConfig(
                enable_cheap_overnight=True,
                cheap_overnight_cool_target_c=22.0,
                cheap_overnight_heat_target_c=21.0,
                cheap_overnight_include_living=True,
                enable_overnight_heating=False,
            )
        )
        dec_heat = winter_engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 7, 10, 2, 30),
                zones=_zones(master=18.5, kids=19.0, living=17.5),
                pv_power_kw=0.0,
                battery_soc_pct=12.0,
            )
        )
        self.assertEqual(dec_heat.energy_tier, EnergyTier.CHEAP_OVERNIGHT)
        self.assertEqual(dec_heat.strategy, StrategyMode.CHEAP_OVERNIGHT_HEAT)
        self.assertEqual(dec_heat.recommended_hvac_mode, "heat")
        self.assertEqual(dec_heat.effective_target_temp_c, 21.0)
        heat_map = {c.entity_id: c for c in dec_heat.zone_commands}
        self.assertEqual(heat_map["climate.master_leisur"].hvac_mode, "heat_cool")
        self.assertEqual(heat_map["climate.living"].hvac_mode, "heat_cool")

    def test_solar_only_post_peak_evening_offpeak_cooling(self) -> None:
        # Brother's setup: solar-only (no battery), 3-9pm peak, base ideal 22°C
        cfg = ClimateConfig(
            has_solar=True,
            has_battery=False,
            enable_free_period=False,
            base_ideal_temp_c=22.0,
            peak_start=datetime(2026, 1, 15, 15, 0).time(),
            peak_end=datetime(2026, 1, 15, 21, 0).time(),
        )
        engine = SmartClimateEngine(cfg)

        # 21:34 (post-peak evening off-peak, before 22:00 bedtime) -> cools bedrooms AND living to 22°C
        dec_evening = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 21, 34),
                zones=_zones(master=25.0, kids=25.0, living=25.0),
                outdoor_temp_c=22.0,
                forecast_max_temp_c=31.0,
                pv_power_kw=0.0,
            )
        )
        self.assertEqual(dec_evening.strategy, StrategyMode.STANDARD_COMFORT_COOL)
        self.assertEqual(dec_evening.recommended_hvac_mode, "cool")
        self.assertEqual(dec_evening.ideal_temp_c, 22.0)
        self.assertEqual(dec_evening.effective_target_temp_c, 22.0)
        ev_map = {c.entity_id: c for c in dec_evening.zone_commands}
        self.assertEqual(ev_map["climate.living"].hvac_mode, "heat_cool")

        # At 22:30 / 23:35 (after 22:00 overnight start) -> cools bedrooms ONLY, turns living room OFF!
        dec_late = engine.evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 23, 35),
                zones=_zones(master=24.0, kids=24.0, living=25.0),
                outdoor_temp_c=21.0,
                forecast_max_temp_c=31.0,
                pv_power_kw=0.0,
            )
        )
        self.assertEqual(dec_late.strategy, StrategyMode.STANDARD_COMFORT_COOL)
        self.assertEqual(dec_late.recommended_hvac_mode, "cool")
        late_map = {c.entity_id: c for c in dec_late.zone_commands}
        self.assertEqual(late_map["climate.master_leisur"].hvac_mode, "heat_cool")
        self.assertEqual(late_map["climate.m_js_rooms"].hvac_mode, "heat_cool")
        self.assertEqual(late_map["climate.living"].hvac_mode, "off")

        # During peak (18:00), still protects against expensive peak grid import
        dec_peak = SmartClimateEngine(cfg).evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 18, 0),
                zones=_zones(master=27.0, kids=27.0, living=27.0),
                outdoor_temp_c=30.0,
                forecast_max_temp_c=31.0,
                pv_power_kw=0.5,
            )
        )
        self.assertEqual(dec_peak.strategy, StrategyMode.PEAK_GRID_PROTECT)
        self.assertEqual(dec_peak.recommended_hvac_mode, "off")

    def test_living_by_day_bedrooms_by_night_schedule(self) -> None:
        cfg = ClimateConfig(
            has_solar=True,
            has_battery=False,
            enable_free_period=False,
            enable_solar_banking=True,
            base_ideal_temp_c=22.0,
            peak_start=datetime(2026, 1, 15, 15, 0).time(),
            peak_end=datetime(2026, 1, 15, 21, 0).time(),
            living_day_bedrooms_night=True,
            day_zone_start=datetime(2026, 1, 15, 7, 0).time(),
            day_zone_end=datetime(2026, 1, 15, 21, 30).time(),
        )

        # 1. Daytime solar surplus (10:30, inside 07:00-21:30) -> Living ON, Bedrooms OFF (even though hot!)
        dec_day = SmartClimateEngine(cfg).evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 10, 30),
                zones=_zones(master=26.5, kids=26.5, living=25.5),
                forecast_max_temp_c=31.0,
                pv_power_kw=7.0,
            )
        )
        self.assertEqual(dec_day.strategy, StrategyMode.SOLAR_SURPLUS_COOL)
        day_map = {c.entity_id: c for c in dec_day.zone_commands}
        self.assertEqual(day_map["climate.living"].hvac_mode, "heat_cool")
        self.assertEqual(day_map["climate.master_leisur"].hvac_mode, "off")
        self.assertEqual(day_map["climate.m_js_rooms"].hvac_mode, "off")

        # 2. Afternoon peak with solar surplus (16:00, still daytime) -> Living ON, Bedrooms OFF
        dec_peak_solar = SmartClimateEngine(cfg).evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 16, 0),
                zones=_zones(master=26.5, kids=26.5, living=25.5),
                forecast_max_temp_c=31.0,
                pv_power_kw=6.5,
            )
        )
        self.assertEqual(dec_peak_solar.strategy, StrategyMode.PEAK_BATTERY_COOL)
        ps_map = {c.entity_id: c for c in dec_peak_solar.zone_commands}
        self.assertEqual(ps_map["climate.living"].hvac_mode, "heat_cool")
        self.assertEqual(ps_map["climate.master_leisur"].hvac_mode, "off")

        # 3. Post-peak evening BEFORE day_zone_end (21:15 < 21:30) -> Living ON, Bedrooms OFF
        dec_ev = SmartClimateEngine(cfg).evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 21, 15),
                zones=_zones(master=25.0, kids=25.0, living=25.0),
                forecast_max_temp_c=31.0,
                pv_power_kw=0.0,
            )
        )
        self.assertEqual(dec_ev.strategy, StrategyMode.STANDARD_COMFORT_COOL)
        ev_map = {c.entity_id: c for c in dec_ev.zone_commands}
        self.assertEqual(ev_map["climate.living"].hvac_mode, "heat_cool")
        self.assertEqual(ev_map["climate.master_leisur"].hvac_mode, "off")

        # 4. Nighttime AFTER day_zone_end (21:35 >= 21:30) -> Bedrooms ON, Living OFF!
        dec_night = SmartClimateEngine(cfg).evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 21, 35),
                zones=_zones(master=25.0, kids=25.0, living=26.0),
                forecast_max_temp_c=31.0,
                pv_power_kw=0.0,
            )
        )
        self.assertEqual(dec_night.strategy, StrategyMode.STANDARD_COMFORT_COOL)
        night_map = {c.entity_id: c for c in dec_night.zone_commands}
        self.assertEqual(night_map["climate.master_leisur"].hvac_mode, "heat_cool")
        self.assertEqual(night_map["climate.m_js_rooms"].hvac_mode, "heat_cool")
        self.assertEqual(night_map["climate.living"].hvac_mode, "off")

    def test_peak_dynamic_partial_solar_target_and_max_temp_ceiling(self) -> None:
        cfg = ClimateConfig(
            has_solar=True,
            has_battery=False,
            enable_free_period=False,
            base_ideal_temp_c=23.5,
            pv_surplus_kw=5.0,
            peak_start=datetime(2026, 1, 15, 15, 0).time(),
            peak_end=datetime(2026, 1, 15, 21, 0).time(),
            peak_allow_grid_cooling=False,
            peak_max_temp_c=26.5,
            living_day_bedrooms_night=True,
            day_zone_start=datetime(2026, 1, 15, 7, 0).time(),
            day_zone_end=datetime(2026, 1, 15, 21, 30).time(),
        )

        # 1. Strong partial afternoon solar (3.5 kW PV) at 16:30 -> dynamically cools Lounge ~25.0°C
        dec_mid_pv = SmartClimateEngine(cfg).evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 16, 30),
                zones=_zones(master=26.0, kids=26.0, living=26.0),
                forecast_max_temp_c=31.0,
                pv_power_kw=3.5,
                grid_import_kw=0.2,
            )
        )
        self.assertEqual(dec_mid_pv.strategy, StrategyMode.PEAK_BATTERY_COOL)
        self.assertEqual(dec_mid_pv.recommended_hvac_mode, "cool")
        self.assertGreater(dec_mid_pv.effective_target_temp_c, 23.5)
        self.assertLessEqual(dec_mid_pv.effective_target_temp_c, 25.5)
        mid_map = {c.entity_id: c for c in dec_mid_pv.zone_commands}
        self.assertEqual(mid_map["climate.living"].hvac_mode, "heat_cool")
        self.assertEqual(mid_map["climate.master_leisur"].hvac_mode, "off")

        # 2. Tapering solar (2.0 kW PV) yields a higher (more conservative) target than 3.5 kW PV
        dec_low_pv = SmartClimateEngine(cfg).evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 17, 30),
                zones=_zones(master=26.0, kids=26.0, living=26.2),
                forecast_max_temp_c=31.0,
                pv_power_kw=2.0,
                grid_import_kw=0.3,
            )
        )
        self.assertEqual(dec_low_pv.strategy, StrategyMode.PEAK_BATTERY_COOL)
        self.assertGreater(dec_low_pv.effective_target_temp_c, dec_mid_pv.effective_target_temp_c)

        # 3. After sunset (19:45, 0 PV): Lounge 26.0°C (<= 26.5°C ceiling) -> stays OFF (saves peak bill)
        dec_under_ceil = SmartClimateEngine(cfg).evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 19, 45),
                zones=_zones(master=25.5, kids=25.5, living=26.0),
                forecast_max_temp_c=31.0,
                pv_power_kw=0.0,
                outdoor_temp_c=29.0,
            )
        )
        self.assertEqual(dec_under_ceil.recommended_hvac_mode, "off")

        # 4. After sunset (19:45, 0 PV): Lounge climbs to 27.6°C (> 26.5°C ceiling) -> cools Lounge to 26.5°C!
        dec_over_ceil = SmartClimateEngine(cfg).evaluate(
            ClimateSnapshot(
                now=datetime(2026, 1, 15, 19, 45),
                zones=_zones(master=27.0, kids=27.0, living=27.6),
                forecast_max_temp_c=31.0,
                pv_power_kw=0.0,
                outdoor_temp_c=29.0,
            )
        )
        self.assertEqual(dec_over_ceil.strategy, StrategyMode.PEAK_BATTERY_COOL)
        self.assertEqual(dec_over_ceil.recommended_hvac_mode, "cool")
        self.assertEqual(dec_over_ceil.effective_target_temp_c, 26.5)
        self.assertIn("max-temp ceiling", dec_over_ceil.reason)
        ceil_map = {c.entity_id: c for c in dec_over_ceil.zone_commands}
        self.assertEqual(ceil_map["climate.living"].hvac_mode, "heat_cool")
        self.assertEqual(ceil_map["climate.master_leisur"].hvac_mode, "off")


if __name__ == "__main__":
    unittest.main()
