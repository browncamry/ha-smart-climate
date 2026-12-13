"""Unit tests for SmartClimateCoordinator dry-run vs active HA command dispatch."""

from __future__ import annotations

from collections.abc import Coroutine
from datetime import datetime
from typing import Any, TypeVar
import unittest

from tests.ha_stubs import FakeConfigEntry, FakeHass, install_ha_stubs

_T = TypeVar("_T")


def _run_coro(coro: Coroutine[Any, Any, _T]) -> _T:
    """Drive a pure non-I/O coroutine to completion without spawning an event loop socketpair."""
    try:
        coro.send(None)
    except StopIteration as exc:
        return exc.value
    raise AssertionError("Coroutine yielded unexpectedly in synchronous unit test")

_FIXED_NOW = datetime(2026, 1, 15, 12, 30)
install_ha_stubs(now_fn=lambda: _FIXED_NOW)

from homeassistant.util import dt as dt_util  # noqa: E402

from custom_components.smart_climate.const import (  # noqa: E402
    CONF_BATTERY_CAPACITY_KWH,
    CONF_BATTERY_SOC_SENSOR,
    CONF_BEDROOM_ZONES,
    CONF_DAMPER_MAX_ENTITIES,
    CONF_DAMPER_MIN_ENTITIES,
    CONF_DRY_RUN,
    CONF_ENABLE_FREE_PERIOD,
    CONF_FORECAST_MAX_SENSOR,
    CONF_GRID_IMPORT_SENSOR,
    CONF_GRID_INVERT_SIGN,
    CONF_HVAC_TOPOLOGY,
    CONF_LIVING_ZONES,
    CONF_MAIN_CLIMATE,
    CONF_PV_POWER_SENSOR,
    CONF_WEATHER_ENTITY,
    HvacTopology,
    StrategyMode,
)
from custom_components.smart_climate.coordinator import SmartClimateCoordinator  # noqa: E402


class TestSmartClimateCoordinator(unittest.TestCase):
    """Verify HA state parsing, dry-run suppression, and active idempotent dispatch."""

    def _setup_hass(self) -> tuple[FakeHass, FakeConfigEntry]:
        hass = FakeHass()
        hass.states.set("climate.izone_controller_402001812", "off", {"fan_mode": "low"})
        hass.states.set(
            "climate.master_leisur", "off", {"current_temperature": 25.5, "temperature": 24.0}
        )
        hass.states.set(
            "climate.m_js_rooms", "off", {"current_temperature": 25.0, "temperature": 24.0}
        )
        hass.states.set(
            "climate.living", "off", {"current_temperature": 26.0, "temperature": 24.0}
        )
        hass.states.set("sensor.today_s_forecast_max_temperature", "34.0")
        hass.states.set("sensor.sigen_plant_pv_power", "6.2")
        hass.states.set("sensor.sigen_plant_battery_state_of_charge", "82.0")
        hass.states.set("number.bedrooms_damper_maximum", "60")
        hass.states.set("number.bedrooms_damper_minimum", "10")

        entry = FakeConfigEntry(
            data={
                CONF_MAIN_CLIMATE: "climate.izone_controller_402001812",
                CONF_BEDROOM_ZONES: ["climate.master_leisur", "climate.m_js_rooms"],
                CONF_LIVING_ZONES: ["climate.living"],
                CONF_DAMPER_MAX_ENTITIES: ["number.bedrooms_damper_maximum"],
                CONF_DAMPER_MIN_ENTITIES: ["number.bedrooms_damper_minimum"],
                CONF_FORECAST_MAX_SENSOR: "sensor.today_s_forecast_max_temperature",
                CONF_PV_POWER_SENSOR: "sensor.sigen_plant_pv_power",
                CONF_BATTERY_SOC_SENSOR: "sensor.sigen_plant_battery_state_of_charge",
                CONF_DRY_RUN: True,
            }
        )
        return hass, entry

    def test_dry_run_records_actions_without_calling_ha_services(self) -> None:
        dt_util.now = lambda: datetime(2026, 1, 15, 12, 30)
        hass, entry = self._setup_hass()
        coordinator = SmartClimateCoordinator(hass, entry)

        decision = _run_coro(coordinator._async_update_data())

        self.assertEqual(decision.strategy, StrategyMode.FREE_PERIOD_PRECOOL)
        self.assertEqual(len(hass.services.calls), 0)
        self.assertTrue(any(a.startswith("[DRY-RUN]") for a in coordinator.last_actions))

    def test_active_mode_dispatches_minimal_idempotent_service_calls(self) -> None:
        dt_util.now = lambda: datetime(2026, 1, 15, 12, 30)
        hass, entry = self._setup_hass()
        entry.data[CONF_DRY_RUN] = False
        coordinator = SmartClimateCoordinator(hass, entry)

        _run_coro(coordinator._async_update_data())

        # Bedrooms should be set to heat_cool + 20°C; living already off so skipped; main -> cool + auto
        called = {(d, s, data.get("entity_id")) for d, s, data in hass.services.calls}
        self.assertIn(("climate", "set_hvac_mode", "climate.master_leisur"), called)
        self.assertIn(("climate", "set_temperature", "climate.master_leisur"), called)
        self.assertIn(("climate", "set_hvac_mode", "climate.m_js_rooms"), called)
        self.assertIn(("climate", "set_temperature", "climate.m_js_rooms"), called)
        self.assertNotIn(("climate", "set_hvac_mode", "climate.living"), called)
        self.assertIn(("climate", "set_fan_mode", "climate.izone_controller_402001812"), called)
        self.assertIn(("climate", "set_hvac_mode", "climate.izone_controller_402001812"), called)

        # Simulate HA reflecting the new state -> second evaluation sends 0 calls (idempotent!)
        hass.services.calls.clear()
        hass.states.set("climate.izone_controller_402001812", "cool", {"fan_mode": "auto"})
        hass.states.set(
            "climate.master_leisur", "heat_cool", {"current_temperature": 24.0, "temperature": 20.0}
        )
        hass.states.set(
            "climate.m_js_rooms", "heat_cool", {"current_temperature": 24.0, "temperature": 20.0}
        )
        _run_coro(coordinator._async_update_data())
        self.assertEqual(len(hass.services.calls), 0)

    def test_handles_unavailable_sensors_gracefully(self) -> None:
        dt_util.now = lambda: datetime(2026, 1, 15, 15, 30)
        hass, entry = self._setup_hass()
        hass.states.set("sensor.today_s_forecast_max_temperature", "unavailable")
        hass.states.set("sensor.sigen_plant_pv_power", "unknown")
        hass.states.set("sensor.sigen_plant_battery_state_of_charge", "unavailable")
        coordinator = SmartClimateCoordinator(hass, entry)

        decision = _run_coro(coordinator._async_update_data())
        self.assertEqual(decision.strategy, StrategyMode.IDLE)
        self.assertEqual(decision.recommended_hvac_mode, "off")

    def test_watt_and_fahrenheit_unit_normalization_with_single_zone_and_weather(self) -> None:
        dt_util.now = lambda: datetime(2026, 1, 15, 12, 30)
        hass = FakeHass()
        # US single-zone thermostat in °F, Fronius-style inverter in Watts, native weather.home
        hass.states.set(
            "climate.ecobee_main",
            "off",
            {
                "current_temperature": 78.8,  # 26.0 °C
                "temperature": 75.2,
                "temperature_unit": "°F",
                "hvac_modes": ["off", "cool", "heat", "auto"],
                "fan_modes": ["Auto", "Low", "High"],
            },
        )
        hass.states.set("sensor.fronius_pv", "5600", {"unit_of_measurement": "W"})
        hass.states.set("sensor.net_grid", "-4500", {"unit_of_measurement": "W"})
        hass.states.set(
            "weather.home",
            "sunny",
            {"temperature": 91.4, "temperature_unit": "°F"},  # 33.0 °C outdoor
        )
        hass.services.responses[("weather", "get_forecasts")] = {
            "weather.home": {"forecast": [{"temperature": 95.0}]}  # 35.0 °C daily high
        }

        entry = FakeConfigEntry(
            data={
                CONF_HVAC_TOPOLOGY: HvacTopology.SINGLE_ZONE.value,
                CONF_MAIN_CLIMATE: "climate.ecobee_main",
                CONF_PV_POWER_SENSOR: "sensor.fronius_pv",
                CONF_GRID_IMPORT_SENSOR: "sensor.net_grid",
                CONF_GRID_INVERT_SIGN: True,
                CONF_WEATHER_ENTITY: "weather.home",
                CONF_ENABLE_FREE_PERIOD: True,
                CONF_DRY_RUN: False,
            }
        )
        coordinator = SmartClimateCoordinator(hass, entry)

        # Conditional capability flags reflect configured hardware cleanly
        self.assertTrue(coordinator.has_solar)
        self.assertFalse(coordinator.has_battery)
        self.assertTrue(coordinator.is_solar_only)
        self.assertTrue(coordinator.enable_solar_banking)
        self.assertFalse(coordinator.has_co2)
        self.assertTrue(coordinator.has_outdoor_source)

        decision = _run_coro(coordinator._async_update_data())

        # Normalized 5600 W -> 5.6 kW solar surplus, -4500 W inverted -> 4.5 kW import
        self.assertTrue(decision.solar_surplus_active)
        self.assertAlmostEqual(decision.diagnostics["pv_power_kw"], 5.6)
        self.assertAlmostEqual(decision.diagnostics["effective_import_kw"], 4.5)
        self.assertAlmostEqual(decision.diagnostics["forecast_max_temp_c"], 35.0)
        self.assertEqual(decision.strategy, StrategyMode.FREE_PERIOD_PRECOOL)

        # Single-zone thermostat receives cool, 'Auto' (mapped case), and 68.0 °F (20.0 °C)
        temp_calls = [
            data for d, s, data in hass.services.calls if d == "climate" and s == "set_temperature"
        ]
        fan_calls = [
            data for d, s, data in hass.services.calls if d == "climate" and s == "set_fan_mode"
        ]
        self.assertEqual(len(temp_calls), 1)
        self.assertEqual(temp_calls[0]["entity_id"], "climate.ecobee_main")
        self.assertAlmostEqual(temp_calls[0]["temperature"], 68.0)
        self.assertEqual(fan_calls[0]["fan_mode"], "Auto")

    def test_multi_split_dispatch_without_master_controller(self) -> None:
        dt_util.now = lambda: datetime(2026, 1, 15, 10, 30)
        hass = FakeHass()
        hass.states.set(
            "climate.bedroom_ac",
            "off",
            {
                "current_temperature": 26.0,
                "hvac_modes": ["off", "cool", "heat", "fan_only"],
                "fan_modes": ["low", "mid", "high", "auto"],
            },
        )
        hass.states.set(
            "climate.living_ac",
            "cool",
            {
                "current_temperature": 22.0,
                "hvac_modes": ["off", "cool", "heat", "fan_only"],
            },
        )
        hass.states.set("sensor.pv_watts", "6000", {"unit_of_measurement": "W"})
        hass.states.set("sensor.forecast_max", "30.0", {"unit_of_measurement": "°C"})

        entry = FakeConfigEntry(
            data={
                CONF_HVAC_TOPOLOGY: HvacTopology.MULTI_SPLIT.value,
                CONF_BEDROOM_ZONES: ["climate.bedroom_ac"],
                CONF_LIVING_ZONES: ["climate.living_ac"],
                CONF_PV_POWER_SENSOR: "sensor.pv_watts",
                CONF_FORECAST_MAX_SENSOR: "sensor.forecast_max",
                CONF_DRY_RUN: False,
            }
        )
        coordinator = SmartClimateCoordinator(hass, entry)
        _run_coro(coordinator._async_update_data())

        calls = {(d, s, data.get("entity_id"), data.get("hvac_mode")) for d, s, data in hass.services.calls}
        self.assertIn(("climate", "set_hvac_mode", "climate.bedroom_ac", "cool"), calls)
        self.assertIn(("climate", "set_hvac_mode", "climate.living_ac", "off"), calls)

    def test_coordinator_exposes_battery_budget_metrics(self) -> None:
        dt_util.now = lambda: datetime(2026, 1, 15, 18, 0)
        hass, entry = self._setup_hass()
        entry.data[CONF_BATTERY_CAPACITY_KWH] = 32.0
        hass.states.set("sensor.sigen_plant_battery_state_of_charge", "60.0")
        hass.states.set("sensor.sigen_plant_pv_power", "0.0")

        coordinator = SmartClimateCoordinator(hass, entry)
        self.assertTrue(coordinator.has_battery_capacity)

        decision = _run_coro(coordinator._async_update_data())
        self.assertAlmostEqual(decision.usable_battery_kwh, 14.4)
        self.assertIsNotNone(decision.projected_end_of_peak_soc_pct)
        self.assertIsNotNone(decision.estimated_battery_hvac_runtime_h)
        self.assertGreater(decision.estimated_battery_hvac_runtime_h, 4.0)

    def test_dry_run_and_live_overrides_persist_across_reloads(self) -> None:
        dt_util.now = lambda: datetime(2026, 1, 15, 12, 30)
        hass, entry = self._setup_hass()
        entry.data[CONF_DRY_RUN] = True  # Initial setup defaulted to dry-run ON

        coord1 = SmartClimateCoordinator(hass, entry)
        self.assertTrue(coord1.dry_run)
        _run_coro(coord1.async_set_dry_run(False))
        _run_coro(coord1.async_set_live_value("base_ideal_temp", 23.0))

        # Simulate HA restart / integration reload creating a fresh coordinator instance
        coord2 = SmartClimateCoordinator(hass, entry)
        _run_coro(coord2.async_load_persisted_state())
        self.assertFalse(coord2.dry_run)
        self.assertAlmostEqual(coord2.get_live_value("base_ideal_temp", 24.0), 23.0)

    def test_auto_reads_izone_supply_temperature_attribute(self) -> None:
        dt_util.now = lambda: datetime(2026, 1, 15, 15, 30)
        hass, entry = self._setup_hass()
        hass.states.set(
            "climate.izone_controller_402001812",
            "off",
            {"fan_mode": "low", "supply_temperature": 24.2},
        )
        hass.states.set("sensor.sigen_plant_pv_power", "1.0")
        coordinator = SmartClimateCoordinator(hass, entry)

        decision = _run_coro(coordinator._async_update_data())
        self.assertAlmostEqual(decision.diagnostics["duct_temp_c"], 24.2)
        self.assertEqual(decision.strategy, StrategyMode.COMFORT_FAN_BREEZE)
        self.assertEqual(decision.recommended_hvac_mode, "fan_only")

    def test_snaps_set_temperature_to_entity_target_temp_step(self) -> None:
        dt_util.now = lambda: datetime(2026, 1, 15, 21, 35)
        hass = FakeHass()
        hass.states.set("climate.main", "cool", {"fan_mode": "auto"})
        hass.states.set(
            "climate.zone_1",
            "heat_cool",
            {
                "current_temperature": 25.5,
                "temperature": 22.0,
                "target_temp_step": 1.0,
                "min_temp": 18.0,
                "max_temp": 30.0,
            },
        )
        hass.states.set("sensor.pv", "0.0")
        entry = FakeConfigEntry(
            data={
                CONF_HVAC_TOPOLOGY: HvacTopology.DUCTED_ZONES.value,
                CONF_MAIN_CLIMATE: "climate.main",
                CONF_BEDROOM_ZONES: ["climate.zone_1"],
                CONF_PV_POWER_SENSOR: "sensor.pv",
                CONF_DRY_RUN: False,
                "base_ideal_temp": 23.5,
                "peak_start": "15:00",
                "peak_end": "21:00",
            }
        )
        coordinator = SmartClimateCoordinator(hass, entry)
        _run_coro(coordinator._async_update_data())

        temp_calls = [
            data for d, s, data in hass.services.calls if d == "climate" and s == "set_temperature"
        ]
        self.assertEqual(len(temp_calls), 1)
        # 23.5°C snapped to whole-degree step 1.0 -> 24.0°C
        self.assertEqual(temp_calls[0]["temperature"], 24.0)

        # Once zone reflects 24.0°C, second cycle sends 0 set_temperature calls (idempotent!)
        hass.services.calls.clear()
        hass.states.set(
            "climate.zone_1",
            "heat_cool",
            {
                "current_temperature": 25.5,
                "temperature": 24.0,
                "target_temp_step": 1.0,
            },
        )
        _run_coro(coordinator._async_update_data())
        self.assertEqual(len(hass.services.calls), 0)

    def test_seasonally_disabled_zones_and_sensors_are_ignored(self) -> None:
        dt_util.now = lambda: datetime(2026, 1, 15, 10, 30)
        hass = FakeHass()
        hass.states.set("climate.main", "off", {"fan_mode": "low"})
        # Guest room is scorching hot (29°C) with 1200 ppm CO2 and 80% humidity — but seasonally disabled!
        hass.states.set(
            "climate.master", "off", {"current_temperature": 22.5, "temperature": 24.0}
        )
        hass.states.set(
            "climate.guest", "off", {"current_temperature": 29.0, "temperature": 24.0}
        )
        hass.states.set("sensor.guest_temp", "29.5")
        hass.states.set("sensor.master_co2", "500")
        hass.states.set("sensor.guest_co2", "1250")
        hass.states.set("sensor.master_hum", "48")
        hass.states.set("sensor.guest_hum", "82")
        hass.states.set("sensor.pv", "6.5")
        hass.states.set("sensor.forecast", "30.0")

        entry = FakeConfigEntry(
            data={
                CONF_HVAC_TOPOLOGY: HvacTopology.DUCTED_ZONES.value,
                CONF_MAIN_CLIMATE: "climate.main",
                CONF_BEDROOM_ZONES: ["climate.master", "climate.guest"],
                CONF_PV_POWER_SENSOR: "sensor.pv",
                CONF_FORECAST_MAX_SENSOR: "sensor.forecast",
                "bedroom_temp_sensors": ["sensor.guest_temp"],
                "co2_sensors": ["sensor.master_co2", "sensor.guest_co2"],
                "humidity_sensors": ["sensor.master_hum", "sensor.guest_hum"],
                CONF_DRY_RUN: False,
            },
            options={
                "disabled_zones": ["climate.guest"],
                "disabled_sensors": ["sensor.guest_temp", "sensor.guest_co2", "sensor.guest_hum"],
            },
        )
        coordinator = SmartClimateCoordinator(hass, entry)
        decision = _run_coro(coordinator._async_update_data())

        # Master is 22.5°C, 500 ppm CO2, 48% hum -> stays IDLE and sends 0 commands when guest is already off
        self.assertEqual(decision.strategy, StrategyMode.IDLE)
        self.assertEqual(decision.recommended_hvac_mode, "off")
        self.assertAlmostEqual(decision.diagnostics["max_indoor_temp_c"], 22.5)
        self.assertAlmostEqual(decision.diagnostics["max_co2_ppm"], 500.0)
        self.assertAlmostEqual(decision.diagnostics["max_humidity_pct"], 48.0)
        self.assertEqual(len(hass.services.calls), 0)

        # If disabled guest zone is turned on -> coordinator actively forces it OFF!
        hass.states.set(
            "climate.guest", "heat_cool", {"current_temperature": 29.0, "temperature": 24.0}
        )
        _run_coro(coordinator._async_update_data())
        self.assertEqual(
            hass.services.calls,
            [("climate", "set_hvac_mode", {"entity_id": "climate.guest", "hvac_mode": "off"})],
        )


if __name__ == "__main__":
    unittest.main()
