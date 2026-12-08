# Configuration Example: Actron Air Ducted HVAC (Neo / Que)

This guide walks through configuring **Smart Climate Optimizer** for an **Actron Air** ducted inverter system (Neo or Que controller) using the official Home Assistant [Actron Air integration](https://www.home-assistant.io/integrations/actron_air/).

---

## Prerequisites

1. Set up the official **Actron Air** integration in Home Assistant (**Settings → Devices & Services → Add Integration → Actron Air**).
2. Confirm the integration has created your entities (exact names match your Actron Air app naming):
   - **Main AC System (`climate`)**: e.g., `climate.actron_air`
   - **Individual Zones (`climate`)**: e.g., `climate.master_bedroom`, `climate.kids_rooms`, `climate.living`
   - **Built-in System Sensors (`sensor`)**:
     - Outdoor temperature: `sensor.actron_air_outdoor_temperature`
     - Compressor power: `sensor.actron_air_compressor_power` *(handy for tuning battery budgeting)*
   - **Built-in Zone / Peripheral Sensors (`sensor`)** *(when wireless zone sensors are paired)*:
     - Per-zone temperature & humidity: e.g., `sensor.master_bedroom_temperature`, `sensor.master_bedroom_humidity`
   - **Mode Switches (`switch`)**: Away mode, Continuous fan, Quiet mode, Turbo mode *(if supported)*
   - **Zone Damper Covers (`cover`)**: Read-only damper opening percentage per zone

---

## Step-by-Step Setup Mapping

### Step 1 — HVAC Architecture & Features

| Field | Recommended Setting |
|---|---|
| **HVAC System Type** | `Ducted HVAC with Zone Controllers (iZone, AirTouch, MyAir)` |
| **Has Fresh-Air / Economizer Intake Damper** | **OFF** *(standard recirculating Actron ducted system)* |
| **Enable Free-Energy Window Thermal Banking** | **ON** *(if on a free midday / super-off-peak tariff; otherwise OFF)* |
| **Enable Overnight Heating Schedule** | **ON** *(optional)* |
| **Start in Dry-Run Mode (Advise Only)** | **ON** *(leave ON for 24–48h to verify recommendations first)* |

---

### Step 2 — HVAC Controller & Zone Entities

| Field | Example Actron Air Entity |
|---|---|
| **Main HVAC Controller / Thermostat** | `climate.actron_air` |
| **Bedroom Zone / Split Climate Entities** | `climate.master_bedroom`, `climate.kids_rooms` |
| **Living Area Zone / Split Climate Entities** | `climate.living` |
| **Damper Maximum Limit Entities (`number.*`)** | *(Leave blank)* |
| **Damper Minimum Limit Entities (`number.*`)** | *(Leave blank)* |
| **Damper Position Entities (`cover.*`)** | *(Leave blank — see important note below!)* |

> [!IMPORTANT]
> **Leave Damper Cover Entities blank for Actron Air.** The official Home Assistant `actron_air` integration exposes per-zone `cover.*` damper entities as **read-only** sensors showing current damper opening percentage. Actron Neo and Que controllers modulate dampers automatically based on each zone's `climate.*` on/off state and target temperature.

---

### Step 3 — Solar PV, Battery & Grid Sensors *(Optional)*

Map whatever inverter, battery, or grid meter you have (Sigenergy, Fronius, Enphase, SolarEdge, Sungrow, Tesla Powerwall, Shelly, etc.), or leave fields blank if you don't have solar/battery:

| Field | Example Entity |
|---|---|
| **Solar PV Power Sensor (W or kW)** | `sensor.<inverter>_pv_power` *(optional)* |
| **Battery State of Charge Sensor (%)** | `sensor.<battery>_soc` *(optional)* |
| **Battery Usable/Rated Capacity (kWh)** | Your usable battery kWh *(optional — enables Projected End-of-Peak SOC budgeting)* |
| **Grid Import / Net Grid Power Sensor** | `sensor.<meter>_grid_import_power` *(optional)* |
| **Invert Grid Sensor Sign** | **OFF** *(enable only if negative = importing)* |
| **House Consumed Power Sensor** | `sensor.<meter>_consumed_power` *(optional)* |

---

### Step 4 — Weather, Outdoor & Air Quality Sensors *(Optional)*

Actron Air gives you built-in outdoor temperature and peripheral zone sensors right out of the box:

| Field | Example Actron Air Entity |
|---|---|
| **Weather Entity** | `weather.home` *(provides daily forecast high for pre-cooling/pre-heating)* |
| **Dedicated Forecast Max Temperature Sensor** | *(Leave blank when using `weather.home`)* |
| **Outdoor / Alfresco Temperature Sensor** | `sensor.actron_air_outdoor_temperature` *(built into `actron_air`!)* |
| **Additional Bedroom Temperature Sensors** | *(Optional — zone `climate.*` entities already report `current_temperature`, or add wireless peripheral `sensor.<zone>_temperature` entities)* |
| **Additional Living Room Temperature Sensors** | *(Optional — `sensor.living_temperature` if using a separate peripheral sensor)* |
| **CO2 Sensors (ppm)** | *(Optional third-party CO2 monitors, or leave blank)* |
| **Humidity Sensors (%)** | `sensor.master_bedroom_humidity`, `sensor.kids_rooms_humidity` *(from Actron wireless peripherals, if equipped)* |

---

### Step 5 — Energy Windows & Optimization Targets

| Setting | Recommended Starting Point | Actron Air Notes |
|---|---|---|
| **Base Ideal Cooling Temperature** | `24 °C` | Relaxed automatically when solar drops or during peak hours |
| **Estimated HVAC Compressor Power (kW)** | `2.5` – `3.5 kW` *(or check `sensor.actron_air_compressor_power`)* | Only shown when Battery Capacity (kWh) is entered; Actron's built-in compressor power sensor makes it easy to enter your real steady-state draw |
| **Minimum HVAC On-Time / Off Cooldown** | `30 min` / `15 min` | Takes advantage of Actron's variable-speed inverter (ESP / Tru-Inverter) by coasting gently at current room temperature instead of hard-cycling |
| **Maximum Ventilation Fan Speed** | `auto` or `low` | Used for CO2/mixing ventilation when triggered |

---

## Actron Air Switch & Controller Tips

- **Continuous Fan (`switch.<system>_continuous_fan`)**: Keep **OFF** so Smart Climate Optimizer can cleanly turn the system `off` or switch to `fan_only` on demand.
- **Away Mode (`switch.<system>_away_mode`)**: Keep **OFF** while Smart Climate Optimizer manages temperatures, otherwise Actron's built-in away setback may override target setpoints.
- **Quiet Mode (`switch.<system>_quiet_mode`)**: Compatible with Smart Climate Optimizer — you can optionally toggle Quiet Mode on overnight via a simple time automation for quieter bedroom operation.
- **Actron App Schedules**: Disable overlapping schedules in the Actron Air Neo/Que app before turning **Dry-Run Mode** **OFF** so the app and Smart Climate Optimizer don't fight over setpoints.
- **Useful Dashboard Extras**: Consider adding Actron's built-in `sensor.<system>_compressor_power`, `sensor.<system>_compressor_capacity`, `binary_sensor.<system>_clean_filter`, `binary_sensor.<system>_defrost_mode`, and your read-only zone damper `cover.*` entities to your Smart Climate dashboard for visibility.
