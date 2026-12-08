# Smart Climate Optimizer (Home Assistant Custom Integration)

A hardware-agnostic, HACS-compatible Home Assistant custom integration (`smart_climate`) that optimizes HVAC comfort and energy bills using **solar PV**, **battery SOC**, **free-energy / time-of-use windows**, **weather forecasts**, **free-cooling economizer logic**, and optional **CO2 / humidity air-quality sensors**—with **Dry-Run (Advise Only) Mode** and **anti-short-cycling protection**.

See [CAPABILITIES.md](CAPABILITIES.md) for a full side-by-side breakdown of how the integration behaves across **Solar + Battery**, **Solar Only**, and **No-Solar / Grid-Only** homes, [create_dashboard.md](create_dashboard.md) for a ready-to-paste Home Assistant dashboard, and [`configuration_examples/`](configuration_examples/) for step-by-step brand guides ([Rinnai / iZone](configuration_examples/rinnai.md), [Actron Air](configuration_examples/actron.md)).

## Works With Any Hardware

Configured 100% through the Home Assistant UI (with native **Reconfigure** support to swap devices later):

- **HVAC Architectures**:
  - **Ducted + Zone Controllers** (iZone, AirTouch, Advantage Air / MyAir) — auto-detects zone `heat_cool` vs `cool`/`heat` modes and supports both `number.*` and `cover.*` dampers.
  - **Single-Zone / Split System / Smart Thermostat** (Daikin, Mitsubishi, Sensibo, Ecobee, Nest) — controls mode, fan, and target temperature directly on one `climate.*` entity.
  - **Multi-Split (Independent Room Units)** — manages separate room AC units directly with no master controller.
- **Any Solar Inverter / Battery / Grid Meter** (Sigenergy, Fronius, Enphase, SolarEdge, Sungrow, Tesla Powerwall, GoodWe, Shelly):
  - Automatically normalizes **`W`, `kW`, and `MW`** power sensors.
  - Supports dedicated grid-import sensors OR net grid sensors (with an invert-sign option and automatic export clamping).
  - Works seamlessly **without a battery**, **without solar**, or **without a free-energy tariff**.
- **Any Weather & Indoor Sensors**:
  - Supports any native Home Assistant `weather.*` entity (automatically pulls daily forecast high via `weather.get_forecasts` and outdoor temp) or a dedicated forecast sensor.
  - Automatically normalizes **`°F` and `°C`** temperatures (and converts target setpoints back to `°F` for US thermostats).
  - **CO2 and humidity sensors are completely optional**—controls and entities for unconfigured hardware are automatically hidden so your dashboard stays clean.

## Optimization Priority State Machine

1. **Peak High-Usage Guard**: Tracks sustained grid import (or non-solar consumption) during peak hours (`> 4 kW` for `30 min`) and shuts HVAC off.
2. **Free-Energy Thermal Banking** *(optional toggle)*: Pre-cools (`20 °C`) on hot forecast days (`> 24 °C`) or pre-heats (`23 °C`) on cold forecast days (`< 16 °C`), exiting cleanly at the end of the free window.
3. **Solar Surplus Cooling & Pre-Heating**: Uses PV surplus (`≥ 5 kW`, `3.5 kW` hysteresis exit) to cool to your base comfort target (`24–25 °C`) and relaxes relative targets (`28–29 °C`) when solar drops.
4. **Peak-Hour Battery / Tariff Protection**:
   - *With battery + capacity (kWh)*: Computes usable stored kWh, house baseload + estimated HVAC duty draw, and **Projected End-of-Peak SOC** over the remaining peak hours—automatically acting more prudently on small batteries (e.g. `8–10 kWh`) while unlocking more comfort on large batteries (`24–40 kWh`) or late in the peak window. Also exposes `Usable Battery Energy (kWh)`, `Projected End-of-Peak SOC (%)`, and `Estimated Battery HVAC Runtime (h)`.
   - *With battery (no capacity entered)*: Falls back cleanly to static SOC thresholds (`57%` min / `75%` abundant).
   - *Without battery*: Defers peak grid cooling by default (unless late-afternoon solar surplus is active or you opt in to peak grid cooling).
5. **Overnight Heating & Morning Warm-Up** *(optional toggle)*: Supports either a stepped comfort curve (`19 °C → 20 °C → 20.5 °C → 21 °C`) or a single flat target, plus optional living-room morning warm-up.
6. **Free-Cooling Economizer & Smart Air Quality**:
   - *Fresh-Air / Economizer Intake enabled*: Automatically runs low-power `fan_only` with dampers open whenever outdoor air is `≥ 2 °C` cooler than indoors.
   - *Recirculating Systems (default)*: Keeps `Economizer Free Cooling Available` active as an **"Open Windows" advisory** without spinning the fan unnecessarily; only runs automatic `fan_only` when CO2 exceeds target (`750 ppm`), when indoor zones have a large temperature spread (`≥ 2.5 °C` mixing cooler air into hot rooms), or as a peak low-battery fallback for humidity (`dry` runs normally off-peak).
7. **Inverter-Friendly Anti-Short-Cycling**: Once turned on in `cool`/`heat`, holds HVAC on for a configurable **minimum run time (`30 min` default)**—and if demand ends early, **coasts at the current room temperature** (rounded to `0.5 °C`, on `low` fan) so the inverter ramps down to minimum draw instead of repeatedly cycling off/on. Also enforces a **minimum off cooldown (`15 min` default)** before restarting (safely bypassed for peak high-usage shutoffs and tariff window boundaries).

## Installation

### Manual Installation
1. Copy `custom_components/smart_climate` into `<config>/custom_components/smart_climate/`.
2. Restart Home Assistant.
3. Go to **Settings → Devices & Services → Add Integration → Smart Climate Optimizer**.

### HACS Custom Repository
1. Push this repository to GitHub.
2. In HACS → **Integrations → ⋮ → Custom repositories**, add the repo URL as category **Integration**.
3. Install **Smart Climate Optimizer** and restart Home Assistant.

## Example Entity Mapping (iZone + Sigenergy Reference Setup)

| Setup Step & Field | Example Entity |
|---|---|
| **HVAC Type** | `Ducted HVAC with Zone Controllers` |
| **Main HVAC Controller** | `climate.izone_controller_402001812` |
| **Bedroom Zones** | `climate.master_leisur`, `climate.m_js_rooms` |
| **Living Zones** | `climate.living` |
| **Damper Max / Min** | `number.bedrooms_damper_maximum`, `number.master_leisur_damper_maximum` / `..._minimum` |
| **Solar PV / Battery SOC** | `sensor.sigen_plant_pv_power` / `sensor.sigen_plant_battery_state_of_charge` |
| **Grid Import / Consumed** | `sensor.sigen_plant_grid_import_power` / `sensor.sigen_plant_consumed_power` |
| **Weather / Forecast Max** | `weather.home` or `sensor.today_s_forecast_max_temperature` |
| **Outdoor / Room Temps** | `sensor.alfresco_sensor_temperature_2`, room temp monitors |
| **CO2 / Humidity** *(optional)* | Room CO2 & humidity sensors (leave blank if you don't have them) |

## Safe Rollout (Dry-Run First)

1. Leave **Dry-Run Mode (Advise Only)** **ON** (`switch.smart_climate_optimizer_dry_run_mode_advise_only`) for 24–48 hours while inspecting `sensor.smart_climate_optimizer_active_strategy`, `recommended_hvac_mode`, and `decision_reason`.
2. Disable any overlapping manual climate automations.
3. Turn **Dry-Run Mode** **OFF** to enable live control.
4. Use **Reconfigure** on the integration card anytime you replace an inverter, thermostat, or sensor.

## Services

- `smart_climate.force_evaluate` — Immediately re-evaluate all sensors and apply/simulate decisions.
- `smart_climate.set_temporary_override` — Pause automated control for `minutes` (`0` resumes immediately).

## Running Tests Locally

```bash
python -m unittest discover -s tests -v
```
