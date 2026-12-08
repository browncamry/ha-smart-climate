# Configuration Example: Rinnai Ducted HVAC (with iZone Controller)

This guide walks through configuring **Smart Climate Optimizer** for a **Rinnai ducted inverter HVAC** controlled via **iZone** (`izone` Home Assistant integration), paired with solar/battery sensors (e.g., Sigenergy) and optional room CO2/humidity monitors.

---

## Prerequisites

1. Install and configure the **iZone** integration in Home Assistant so you have:
   - One main controller entity: `climate.izone_controller_<id>`
   - Per-zone climate entities (e.g., `climate.master_leisur`, `climate.m_js_rooms`, `climate.living`)
   - Per-zone damper limit entities (e.g., `number.<zone>_damper_maximum`, `number.<zone>_damper_minimum`)
2. *(Optional)* Solar/battery inverter integration (Sigenergy, Fronius, Enphase, Sungrow, Powerwall, etc.) and room temperature/CO2/humidity sensors.

---

## Step-by-Step Setup Mapping

### Step 1 — HVAC Architecture & Features

| Field | Recommended Setting |
|---|---|
| **HVAC System Type** | `Ducted HVAC with Zone Controllers (iZone, AirTouch, MyAir)` |
| **Has Fresh-Air / Economizer Intake Damper** | **OFF** *(recirculating ducted Rinnai; enable only if you have a motorised fresh-air intake)* |
| **Enable Free-Energy Window Thermal Banking** | **ON** *(if on a free midday plan like OVO Free 3; otherwise OFF)* |
| **Enable Overnight Heating Schedule** | **ON** *(optional for winter bedroom comfort)* |
| **Start in Dry-Run Mode (Advise Only)** | **ON** *(leave ON for 24–48h to verify recommendations safely)* |

---

### Step 2 — HVAC Controller & Zone Entities

| Field | Example Rinnai / iZone Entity |
|---|---|
| **Main HVAC Controller / Thermostat** | `climate.izone_controller_402001812` |
| **Bedroom Zone / Split Climate Entities** | `climate.master_leisur`, `climate.m_js_rooms` |
| **Living Area Zone / Split Climate Entities** | `climate.living` |
| **Damper Maximum Limit Entities (`number.*`)** | `number.bedrooms_damper_maximum`, `number.master_leisur_damper_maximum` |
| **Damper Minimum Limit Entities (`number.*`)** | `number.bedrooms_damper_minimum`, `number.master_leisur_damper_minimum` |
| **Damper Position Entities (`cover.*`)** | *(Leave blank — iZone uses `number.*` min/max limits)* |

> **How Smart Climate handles iZone zones:** iZone zone climate entities typically use `heat_cool` as their active state while the main controller sets `cool`, `heat`, `dry`, `fan_only`, or `off`. Smart Climate Optimizer automatically inspects each zone's `hvac_modes` and dispatches `heat_cool` (or `cool`/`heat` where supported) cleanly.

---

### Step 3 — Solar PV, Battery & Grid Sensors *(Optional)*

| Field | Example Entity (Sigenergy) |
|---|---|
| **Solar PV Power Sensor (W or kW)** | `sensor.sigen_plant_pv_power` |
| **Battery State of Charge Sensor (%)** | `sensor.sigen_plant_battery_state_of_charge` |
| **Battery Usable/Rated Capacity (kWh)** | *(Enter your battery kWh to enable Projected End-of-Peak SOC budgeting, or leave `0`/blank for static SOC %)* |
| **Grid Import / Net Grid Power Sensor** | `sensor.sigen_plant_grid_import_power` |
| **Invert Grid Sensor Sign** | **OFF** *(positive = importing)* |
| **House Consumed Power Sensor** | `sensor.sigen_plant_consumed_power` |

---

### Step 4 — Weather, Outdoor & Air Quality Sensors *(Optional)*

| Field | Example Entity |
|---|---|
| **Weather Entity** | `weather.home` |
| **Dedicated Forecast Max Temperature Sensor** | `sensor.today_s_forecast_max_temperature` *(optional override)* |
| **Outdoor / Alfresco Temperature Sensor** | `sensor.alfresco_sensor_temperature_2` |
| **Additional Bedroom Temperature Sensors** | `sensor.master_co2_monitor_temperature`, `sensor.jake_s_co2_monitor_temperature`, `sensor.matilda_s_co2_monitor_temperature` |
| **Additional Living Room Temperature Sensors** | `sensor.iam_t1_29dd_temperature` |
| **CO2 Sensors (ppm)** | `sensor.master_co2_monitor_carbon_dioxide`, `sensor.jake_s_co2_monitor_carbon_dioxide`, `sensor.matilda_s_co2_monitor_carbon_dioxide` |
| **Humidity Sensors (%)** | `sensor.jake_s_co2_monitor_humidity`, `sensor.matilda_s_co2_monitor_humidity` |

---

### Step 5 — Energy Windows & Optimization Targets

Recommended defaults for a Rinnai ducted inverter system:

| Setting | Default / Recommended | Notes |
|---|---|---|
| **Base Ideal Cooling Temperature** | `24 °C` | Relaxed to `28–29 °C` when solar is unavailable |
| **Free Energy Period** | `12:00` – `14:50` | Pre-cool `20 °C` (`> 24 °C` forecast) / Pre-heat `23 °C` (`< 16 °C` forecast) |
| **Peak Tariff Hours** | `17:00` – `20:30` | Battery-budgeted or static SOC (`57%` min / `75%` abundant) |
| **Overnight Heating Window** | `22:00` – `05:55` | Stepped curve (`19 → 20 → 20.5 → 21 °C`) + optional 5 AM living warm-up (`20 °C`) |
| **Ventilation Damper Opening % (Mild / Warm)** | `60%` / `80%` | Applied to `number.*_damper_maximum` during `fan_only` / `dry` ventilation; minimums reset to `0%` on `off` |
| **Minimum HVAC On-Time / Off Cooldown** | `30 min` / `15 min` | Coasts at current room temperature (`low` fan) to keep the Rinnai inverter running efficiently without short-cycling |

---

## Rinnai / iZone Tips

- **Constant / Spill Zone:** Ensure your Rinnai/iZone spill/constant zone remains configured on the iZone wall controller so static duct pressure stays safe when bedroom zones close.
- **Disable Overlapping Automations:** Before turning **Dry-Run Mode** **OFF**, disable any manual YAML automations controlling `climate.izone_controller_*`, zone setpoints, or `number.*_damper_*`.
