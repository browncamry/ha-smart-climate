"""Unit tests for the streamlined 4-step ConfigFlow and menu-based OptionsFlow."""

from __future__ import annotations

from collections.abc import Coroutine
import json
from pathlib import Path
from typing import Any, TypeVar
import unittest

from tests.ha_stubs import FakeConfigEntry, install_ha_stubs

install_ha_stubs()

from custom_components.smart_climate.config_flow import (  # noqa: E402
    SECTION_KEYS,
    SmartClimateConfigFlow,
    SmartClimateOptionsFlow,
    flatten_section_input,
)
from custom_components.smart_climate.const import (  # noqa: E402
    CONF_BASE_IDEAL_TEMP,
    CONF_BATTERY_CAPACITY_KWH,
    CONF_BATTERY_SOC_SENSOR,
    CONF_BEDROOM_ZONES,
    CONF_CO2_SENSORS,
    CONF_CONSUMED_POWER_SENSOR,
    CONF_DAMPER_MAX_ENTITIES,
    CONF_DRY_RUN,
    CONF_ENABLE_COMFORT_FAN,
    CONF_ENABLE_FREE_PERIOD,
    CONF_ENABLE_OVERNIGHT_HEATING,
    CONF_ENABLE_SOLAR_BANKING,
    CONF_FREE_EARLY_MIN_SOC,
    CONF_FREE_EARLY_MIN_USABLE_KWH,
    CONF_FREE_EARLY_START_MINUTES,
    CONF_GRID_IMPORT_SENSOR,
    CONF_HVAC_TOPOLOGY,
    CONF_LIVING_ZONES,
    CONF_MAIN_CLIMATE,
    CONF_MAX_VENT_SUPPLY_TEMP,
    CONF_MIN_OFF_MINUTES,
    CONF_MIN_RUN_MINUTES,
    CONF_PEAK_END,
    CONF_PEAK_START,
    CONF_PROJECTED_SOC_MIN,
    CONF_PV_POWER_SENSOR,
    CONF_PV_SURPLUS_KW,
    CONF_SOLAR_BANKING_LEAD_MINUTES,
    CONF_VENT_DAMPER_MILD_PCT,
    CONF_WEATHER_ENTITY,
    HvacTopology,
)

_T = TypeVar("_T")
_COMP_DIR = Path(__file__).resolve().parent.parent / "custom_components" / "smart_climate"


def _run_coro(coro: Coroutine[Any, Any, _T]) -> _T:
    """Drive a pure non-I/O coroutine to completion without spawning an event loop socketpair."""
    try:
        coro.send(None)
    except StopIteration as exc:
        return exc.value
    raise AssertionError("Coroutine yielded unexpectedly in synchronous unit test")


def _schema_keys(schema: Any) -> tuple[set[str], dict[str, set[str]]]:
    """Extract top-level field keys and per-section field keys from a stubbed vol.Schema."""
    top_keys: set[str] = set()
    section_fields: dict[str, set[str]] = {}
    mapping = schema.schema if hasattr(schema, "schema") else schema
    for raw_key, value in mapping.items():
        key = getattr(raw_key, "schema", raw_key)
        if key in SECTION_KEYS and hasattr(value, "schema"):
            sub_map = value.schema.schema if hasattr(value.schema, "schema") else value.schema
            section_fields[key] = {getattr(k, "schema", k) for k in sub_map}
        else:
            top_keys.add(key)
    return top_keys, section_fields


class TestConfigAndOptionsFlow(unittest.TestCase):
    """Verify collapsible section flattening, 4-step setup, menu options, and translations."""

    def test_flatten_section_input_unpacks_all_sections_into_flat_dict(self) -> None:
        raw = {
            CONF_MAIN_CLIMATE: "climate.main",
            "dampers": {CONF_DAMPER_MAX_ENTITIES: ["number.damper_max"]},
            "battery_advanced": {CONF_PROJECTED_SOC_MIN: 35.0},
            "solar_banking_advanced": {CONF_SOLAR_BANKING_LEAD_MINUTES: 120},
            "vent_advanced": {CONF_MAX_VENT_SUPPLY_TEMP: 26.5},
        }
        flat = flatten_section_input(raw)
        self.assertEqual(flat[CONF_MAIN_CLIMATE], "climate.main")
        self.assertEqual(flat[CONF_DAMPER_MAX_ENTITIES], ["number.damper_max"])
        self.assertEqual(flat[CONF_PROJECTED_SOC_MIN], 35.0)
        self.assertEqual(flat[CONF_SOLAR_BANKING_LEAD_MINUTES], 120)
        self.assertEqual(flat[CONF_MAX_VENT_SUPPLY_TEMP], 26.5)
        for sec in SECTION_KEYS:
            self.assertNotIn(sec, flat)

    def test_four_step_ducted_setup_wizard_produces_flat_entry_data(self) -> None:
        flow = SmartClimateConfigFlow()

        # Step 1: user (asks HVAC type, solar, battery, dry-run)
        form1 = _run_coro(flow.async_step_user())
        self.assertEqual(form1["step_id"], "user")
        top1, _ = _schema_keys(form1["data_schema"])
        self.assertEqual(top1, {CONF_HVAC_TOPOLOGY, "has_solar", "has_battery", CONF_DRY_RUN})

        # Submit Step 1 (solar + battery) -> Step 2: hvac (with collapsed dampers section)
        form2 = _run_coro(
            flow.async_step_user(
                {
                    CONF_HVAC_TOPOLOGY: HvacTopology.DUCTED_ZONES.value,
                    "has_solar": True,
                    "has_battery": True,
                    CONF_DRY_RUN: True,
                }
            )
        )
        self.assertEqual(form2["step_id"], "hvac")
        top2, sec2 = _schema_keys(form2["data_schema"])
        self.assertEqual(top2, {CONF_MAIN_CLIMATE, CONF_BEDROOM_ZONES, CONF_LIVING_ZONES})
        self.assertIn("dampers", sec2)

        # Submit Step 2 -> Step 3: sensors (core fields visible, grid & room sensors collapsed)
        form3 = _run_coro(
            flow.async_step_hvac(
                {
                    CONF_MAIN_CLIMATE: "climate.izone",
                    CONF_BEDROOM_ZONES: ["climate.master"],
                    CONF_LIVING_ZONES: ["climate.living"],
                    "dampers": {CONF_DAMPER_MAX_ENTITIES: ["number.damper_max"]},
                }
            )
        )
        self.assertEqual(form3["step_id"], "sensors")
        top3, sec3 = _schema_keys(form3["data_schema"])
        self.assertEqual(
            top3,
            {
                CONF_WEATHER_ENTITY,
                CONF_PV_POWER_SENSOR,
                CONF_BATTERY_SOC_SENSOR,
                CONF_BATTERY_CAPACITY_KWH,
            },
        )
        self.assertEqual(set(sec3.keys()), {"grid_meters", "room_sensors"})

        # Submit Step 3 -> Step 4: schedule (5 core fields visible + collapsed advanced_targets)
        form4 = _run_coro(
            flow.async_step_sensors(
                {
                    CONF_WEATHER_ENTITY: "weather.home",
                    CONF_PV_POWER_SENSOR: "sensor.pv_power",
                    CONF_BATTERY_SOC_SENSOR: "sensor.battery_soc",
                    CONF_BATTERY_CAPACITY_KWH: 32.0,
                    "grid_meters": {CONF_GRID_IMPORT_SENSOR: "sensor.grid_import"},
                    "room_sensors": {CONF_CO2_SENSORS: ["sensor.co2_master"]},
                }
            )
        )
        self.assertEqual(form4["step_id"], "schedule")
        top4, sec4 = _schema_keys(form4["data_schema"])
        self.assertEqual(
            top4,
            {
                CONF_BASE_IDEAL_TEMP,
                CONF_PEAK_START,
                CONF_PEAK_END,
                CONF_ENABLE_FREE_PERIOD,
                CONF_ENABLE_OVERNIGHT_HEATING,
            },
        )
        self.assertIn("advanced_targets", sec4)
        self.assertIn(CONF_PROJECTED_SOC_MIN, sec4["advanced_targets"])

        # Submit Step 4 -> Entry created with completely flat data
        result = _run_coro(
            flow.async_step_schedule(
                {
                    CONF_BASE_IDEAL_TEMP: 24.0,
                    CONF_PEAK_START: "16:00:00",
                    CONF_PEAK_END: "21:00:00",
                    CONF_ENABLE_FREE_PERIOD: True,
                    CONF_ENABLE_OVERNIGHT_HEATING: False,
                    "advanced_targets": {
                        CONF_PV_SURPLUS_KW: 5.0,
                        CONF_PROJECTED_SOC_MIN: 35.0,
                    },
                }
            )
        )
        self.assertEqual(result["type"], "create_entry")
        data = result["data"]
        self.assertEqual(data[CONF_MAIN_CLIMATE], "climate.izone")
        self.assertEqual(data[CONF_DAMPER_MAX_ENTITIES], ["number.damper_max"])
        self.assertEqual(data[CONF_GRID_IMPORT_SENSOR], "sensor.grid_import")
        self.assertEqual(data[CONF_CO2_SENSORS], ["sensor.co2_master"])
        self.assertEqual(data[CONF_PROJECTED_SOC_MIN], 35.0)
        for sec in SECTION_KEYS:
            self.assertNotIn(sec, data)
        self.assertNotIn("has_solar", data)
        self.assertNotIn("has_battery", data)

    def test_step1_solar_and_battery_toggles_tailor_step3_sensors(self) -> None:
        # 1. No Solar, No Battery -> Step 3 shows only Weather + collapsed room_sensors
        grid_flow = SmartClimateConfigFlow()
        _run_coro(
            grid_flow.async_step_user(
                {
                    CONF_HVAC_TOPOLOGY: HvacTopology.SINGLE_ZONE.value,
                    "has_solar": False,
                    "has_battery": False,
                    CONF_DRY_RUN: True,
                }
            )
        )
        form_grid = _run_coro(grid_flow.async_step_hvac({CONF_MAIN_CLIMATE: "climate.split"}))
        top_grid, sec_grid = _schema_keys(form_grid["data_schema"])
        self.assertEqual(top_grid, {CONF_WEATHER_ENTITY})
        self.assertEqual(set(sec_grid.keys()), {"room_sensors"})

        # 2. Solar Only -> Step 3 shows Weather + PV + grid_meters + room_sensors (no battery fields)
        solar_flow = SmartClimateConfigFlow()
        _run_coro(
            solar_flow.async_step_user(
                {
                    CONF_HVAC_TOPOLOGY: HvacTopology.SINGLE_ZONE.value,
                    "has_solar": True,
                    "has_battery": False,
                    CONF_DRY_RUN: True,
                }
            )
        )
        form_solar = _run_coro(solar_flow.async_step_hvac({CONF_MAIN_CLIMATE: "climate.split"}))
        top_solar, sec_solar = _schema_keys(form_solar["data_schema"])
        self.assertEqual(top_solar, {CONF_WEATHER_ENTITY, CONF_PV_POWER_SENSOR})
        self.assertEqual(set(sec_solar.keys()), {"grid_meters", "room_sensors"})

        # 3. Reconfigure pre-checks flags from existing sensors and clears unchecked battery
        existing = FakeConfigEntry(
            data={
                CONF_HVAC_TOPOLOGY: HvacTopology.SINGLE_ZONE.value,
                CONF_MAIN_CLIMATE: "climate.split",
                CONF_PV_POWER_SENSOR: "sensor.pv",
                CONF_BATTERY_SOC_SENSOR: "sensor.soc",
                CONF_BATTERY_CAPACITY_KWH: 13.5,
            }
        )
        rec_flow = SmartClimateConfigFlow()
        rec_flow._test_reconfigure_entry = existing
        _run_coro(rec_flow.async_step_reconfigure())
        self.assertTrue(rec_flow._has_solar)
        self.assertTrue(rec_flow._has_battery)
        _run_coro(
            rec_flow.async_step_user(
                {
                    CONF_HVAC_TOPOLOGY: HvacTopology.SINGLE_ZONE.value,
                    "has_solar": True,
                    "has_battery": False,
                    CONF_DRY_RUN: False,
                }
            )
        )
        self.assertNotIn(CONF_BATTERY_SOC_SENSOR, rec_flow._data)
        self.assertNotIn(CONF_BATTERY_CAPACITY_KWH, rec_flow._data)

    def test_multi_split_requires_at_least_one_climate_unit(self) -> None:
        flow = SmartClimateConfigFlow()
        _run_coro(
            flow.async_step_user(
                {CONF_HVAC_TOPOLOGY: HvacTopology.MULTI_SPLIT.value, CONF_DRY_RUN: True}
            )
        )
        res = _run_coro(flow.async_step_hvac({CONF_BEDROOM_ZONES: [], CONF_LIVING_ZONES: []}))
        self.assertEqual(res["type"], "form")
        self.assertEqual(res["errors"].get("base"), "no_climate_units")

    def test_options_menu_tailors_categories_and_merges_partial_saves(self) -> None:
        # 1. Grid-only home (no solar, no battery) hides solar_battery category
        grid_entry = FakeConfigEntry(data={CONF_MAIN_CLIMATE: "climate.main"})
        grid_flow = SmartClimateOptionsFlow(grid_entry)
        menu_grid = _run_coro(grid_flow.async_step_init())
        self.assertEqual(menu_grid["type"], "menu")
        self.assertNotIn("solar_battery", menu_grid["menu_options"])
        self.assertEqual(
            menu_grid["menu_options"],
            ["tariff_comfort", "ventilation", "heating_zones", "sensors", "advanced"],
        )

        # 2. Solar + Battery home shows all 6 categories
        entry = FakeConfigEntry(
            data={
                CONF_MAIN_CLIMATE: "climate.izone",
                CONF_PV_POWER_SENSOR: "sensor.pv",
                CONF_BATTERY_SOC_SENSOR: "sensor.soc",
                CONF_BATTERY_CAPACITY_KWH: 32.0,
                CONF_DAMPER_MAX_ENTITIES: ["number.damper_max"],
                CONF_CONSUMED_POWER_SENSOR: "sensor.consumed",
                CONF_LIVING_ZONES: ["climate.living"],
                CONF_BEDROOM_ZONES: ["climate.master"],
                CONF_CO2_SENSORS: ["sensor.co2"],
                CONF_WEATHER_ENTITY: "weather.home",
            },
            options={
                CONF_PEAK_START: "15:00:00",
                CONF_MIN_RUN_MINUTES: 45,
            },
        )
        opt_flow = SmartClimateOptionsFlow(entry)
        menu_full = _run_coro(opt_flow.async_step_init())
        self.assertEqual(
            menu_full["menu_options"],
            [
                "tariff_comfort",
                "solar_battery",
                "ventilation",
                "heating_zones",
                "sensors",
                "advanced",
            ],
        )

        # Save Solar & Battery submenu with nested collapsed sections -> preserves prior options!
        sb_result = _run_coro(
            opt_flow.async_step_solar_battery(
                {
                    CONF_PV_SURPLUS_KW: 4.5,
                    CONF_ENABLE_SOLAR_BANKING: True,
                    CONF_BATTERY_CAPACITY_KWH: 32.0,
                    CONF_FREE_EARLY_START_MINUTES: 90,
                    CONF_FREE_EARLY_MIN_SOC: 50.0,
                    "solar_banking_advanced": {CONF_SOLAR_BANKING_LEAD_MINUTES: 120},
                    "battery_advanced": {
                        CONF_FREE_EARLY_MIN_USABLE_KWH: 8.0,
                        CONF_PROJECTED_SOC_MIN: 40.0,
                    },
                }
            )
        )
        self.assertEqual(sb_result["type"], "create_entry")
        saved = sb_result["data"]
        # Newly saved flat keys
        self.assertEqual(saved[CONF_PV_SURPLUS_KW], 4.5)
        self.assertEqual(saved[CONF_FREE_EARLY_START_MINUTES], 90)
        self.assertEqual(saved[CONF_FREE_EARLY_MIN_SOC], 50.0)
        self.assertEqual(saved[CONF_FREE_EARLY_MIN_USABLE_KWH], 8.0)
        self.assertEqual(saved[CONF_SOLAR_BANKING_LEAD_MINUTES], 120)
        self.assertEqual(saved[CONF_PROJECTED_SOC_MIN], 40.0)
        # Previously saved options from other categories are preserved intact
        self.assertEqual(saved[CONF_PEAK_START], "15:00:00")
        self.assertEqual(saved[CONF_MIN_RUN_MINUTES], 45)
        for sec in SECTION_KEYS:
            self.assertNotIn(sec, saved)

        # Apply saved options to entry, then edit Ventilation -> preserves Solar & Battery options
        entry.options = dict(saved)
        vent_res = _run_coro(
            opt_flow.async_step_ventilation(
                {
                    CONF_ENABLE_COMFORT_FAN: True,
                    "vent_advanced": {
                        CONF_MAX_VENT_SUPPLY_TEMP: 26.0,
                        CONF_VENT_DAMPER_MILD_PCT: 45,
                    },
                }
            )
        )
        self.assertEqual(vent_res["data"][CONF_MAX_VENT_SUPPLY_TEMP], 26.0)
        self.assertEqual(vent_res["data"][CONF_VENT_DAMPER_MILD_PCT], 45)
        self.assertEqual(vent_res["data"][CONF_FREE_EARLY_MIN_SOC], 50.0)
        self.assertEqual(vent_res["data"][CONF_MIN_RUN_MINUTES], 45)

        # Edit Sensors & Weather submenu: add CO2 sensor and clear battery SOC -> overrides entry.data!
        entry.options = dict(vent_res["data"])
        sens_res = _run_coro(
            opt_flow.async_step_sensors(
                {
                    CONF_WEATHER_ENTITY: "weather.home",
                    CONF_PV_POWER_SENSOR: "sensor.pv_new",
                    # battery_soc_sensor intentionally omitted (cleared by user)
                    "grid_meters": {},
                    "room_sensors": {CONF_CO2_SENSORS: ["sensor.co2_bedroom"]},
                }
            )
        )
        self.assertEqual(sens_res["data"][CONF_PV_POWER_SENSOR], "sensor.pv_new")
        self.assertIsNone(sens_res["data"][CONF_BATTERY_SOC_SENSOR])
        self.assertEqual(sens_res["data"][CONF_CO2_SENSORS], ["sensor.co2_bedroom"])
        # Still preserves prior options from other categories
        self.assertEqual(sens_res["data"][CONF_FREE_EARLY_MIN_SOC], 50.0)
        self.assertEqual(sens_res["data"][CONF_MIN_RUN_MINUTES], 45)

    def test_strings_and_translations_cover_all_steps_menus_sections_and_fields(self) -> None:
        strings = json.loads((_COMP_DIR / "strings.json").read_text(encoding="utf-8"))
        en = json.loads((_COMP_DIR / "translations" / "en.json").read_text(encoding="utf-8"))
        self.assertEqual(strings, en, "strings.json and translations/en.json must stay in sync")

        # Validate every config step schema against strings["config"]["step"]
        flow = SmartClimateConfigFlow()
        step_forms = [
            _run_coro(flow.async_step_user()),
        ]
        flow._has_solar = True
        flow._has_battery = True
        flow._data = {
            CONF_HVAC_TOPOLOGY: HvacTopology.DUCTED_ZONES.value,
            CONF_PV_POWER_SENSOR: "sensor.pv",
            CONF_BATTERY_SOC_SENSOR: "sensor.soc",
            CONF_BATTERY_CAPACITY_KWH: 32.0,
            CONF_CO2_SENSORS: ["sensor.co2"],
        }
        step_forms.append(_run_coro(flow.async_step_hvac()))
        step_forms.append(_run_coro(flow.async_step_sensors()))
        step_forms.append(_run_coro(flow.async_step_schedule()))

        for form in step_forms:
            step_id = form["step_id"]
            step_tr = strings["config"]["step"][step_id]
            top_keys, sec_map = _schema_keys(form["data_schema"])
            for k in top_keys:
                self.assertIn(k, step_tr["data"], f"Missing config.{step_id}.data.{k}")
            for sec_name, sub_keys in sec_map.items():
                sec_tr = step_tr["sections"][sec_name]
                for sk in sub_keys:
                    self.assertIn(sk, sec_tr["data"], f"Missing config.{step_id}.sections.{sec_name}.data.{sk}")

        # Validate every options menu step schema against strings["options"]["step"]
        full_entry = FakeConfigEntry(
            data={
                CONF_MAIN_CLIMATE: "climate.izone",
                CONF_PV_POWER_SENSOR: "sensor.pv",
                CONF_BATTERY_SOC_SENSOR: "sensor.soc",
                CONF_BATTERY_CAPACITY_KWH: 32.0,
                CONF_DAMPER_MAX_ENTITIES: ["number.dmax"],
                CONF_GRID_IMPORT_SENSOR: "sensor.grid",
                CONF_LIVING_ZONES: ["climate.living"],
                CONF_BEDROOM_ZONES: ["climate.master"],
                CONF_CO2_SENSORS: ["sensor.co2"],
                CONF_WEATHER_ENTITY: "weather.home",
            }
        )
        opt_flow = SmartClimateOptionsFlow(full_entry)
        menu = _run_coro(opt_flow.async_step_init())
        for item in menu["menu_options"]:
            self.assertIn(item, strings["options"]["step"]["init"]["menu_options"])

        opt_forms = [
            _run_coro(opt_flow.async_step_tariff_comfort()),
            _run_coro(opt_flow.async_step_solar_battery()),
            _run_coro(opt_flow.async_step_ventilation()),
            _run_coro(opt_flow.async_step_heating_zones()),
            _run_coro(opt_flow.async_step_sensors()),
            _run_coro(opt_flow.async_step_advanced()),
        ]
        # Also verify non-capacity battery branch & no-battery tariff branch
        nocap_entry = FakeConfigEntry(
            data={CONF_MAIN_CLIMATE: "climate.izone", CONF_BATTERY_SOC_SENSOR: "sensor.soc"}
        )
        opt_forms.append(_run_coro(SmartClimateOptionsFlow(nocap_entry).async_step_solar_battery()))
        nobat_entry = FakeConfigEntry(data={CONF_MAIN_CLIMATE: "climate.izone"})
        opt_forms.append(_run_coro(SmartClimateOptionsFlow(nobat_entry).async_step_tariff_comfort()))

        for form in opt_forms:
            step_id = form["step_id"]
            step_tr = strings["options"]["step"][step_id]
            top_keys, sec_map = _schema_keys(form["data_schema"])
            for k in top_keys:
                self.assertIn(k, step_tr["data"], f"Missing options.{step_id}.data.{k}")
            for sec_name, sub_keys in sec_map.items():
                sec_tr = step_tr["sections"][sec_name]
                for sk in sub_keys:
                    self.assertIn(sk, sec_tr["data"], f"Missing options.{step_id}.sections.{sec_name}.data.{sk}")


if __name__ == "__main__":
    unittest.main()
