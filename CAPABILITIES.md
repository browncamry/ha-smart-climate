# Smart Climate Optimizer — Capabilities by Home Setup

Smart Climate Optimizer automatically adapts its UI, entities, and control strategies to the hardware and sensors you configure. You do **not** need solar, a battery, CO2 monitors, or a free-energy tariff to use it—each additional sensor unlocks smarter energy-saving behavior.

---

## Energy Hardware Comparison

| Capability / Period | Solar + Battery *(Full)* | Solar Only *(No Battery)* | No Solar, No Battery *(Grid / ToU)* |
|---|---|---|---|
| **Energy Inputs Needed** | PV Power + Battery SOC *(+ optional Battery Capacity kWh & Grid/Consumption meter)* | PV Power *(+ optional Grid/Consumption meter)* | None required *(optional Grid/Consumption meter for Peak High-Usage Guard)* |
| **Daytime Off-Peak / Shoulder** | **Solar-driven (`solar_surplus_cool` / `solar_surplus_heat`)**: cools to `24–25 °C` (or pre-heats on cold sunny days) whenever PV ≥ surplus threshold (with cloud hysteresis); relaxes to `28–29 °C` and idles when cloudy. *(Optional Pre-Peak Solar Banking once battery ≥ 90%.)* | **Solar-driven + auto Pre-Peak Solar Thermal Banking**: cools/heats on solar surplus all day, and in the last **3 hours before Peak** (default) automatically banks the whole house to `20 °C` (hot) or `23 °C` (cold) **only while solar surplus covers the load** (zero paid grid draw on cloudy days). | **ToU comfort (`standard_comfort_cool` / `standard_comfort_heat`)**: cools zones to `base_ideal_temp` (`24 °C`) and heats cold winter days (`< 16 °C` forecast) to `21 °C` during cheaper off-peak hours. |
| **Free Energy Window** *(optional, e.g. 12:00–14:55)* | **Thermal banking + battery early start**: starts up to `1–3 h` early (default `60 min`, configurable to `120 min`) if battery SOC ≥ configurable threshold (default **`50%`**, or optional usable kWh), then pre-cools (`20 °C`) on hot days (`> 24 °C`) or pre-heats (`23 °C`) on cold days (`< 16 °C`), exiting cleanly before paid rates start. | **Thermal banking**: identical—stores residual cooling/heating in thermal mass during free grid hours. | **Thermal banking**: identical—stores residual cooling/heating in thermal mass during free grid hours (e.g. OVO Free 3 / midday free plans). |
| **Peak Tariff Hours** *(e.g. 16:30–21:00)* | **Battery-budgeted**:<br>• *With Battery Capacity (kWh)*: computes usable kWh & **Projected End-of-Peak SOC** over remaining peak hours; blocks cooling/dry if projected SOC `< 20%`, cools to `ideal_temp` at `20–45%`, and grants `-1 °C` bonus at `≥ 45%`.<br>• *Without capacity*: uses static SOC tiers (`57%` min / `75%` abundant). | **Solar-or-protect**: allows cooling if late-afternoon PV ≥ surplus threshold; otherwise defers cooling (`peak_grid_protect`) unless you opt into **Allow Peak-Hour Cooling on Grid Power** (at conservative `28–29 °C`). | **Peak tariff protect**: relaxes `ideal_temp` by `+4 °C` (`28 °C`) and defers cooling (`peak_grid_protect`) by default to avoid expensive peak rates, or cools conservatively if **Allow Peak-Hour Cooling on Grid Power** is enabled. |
| **Peak High-Usage Shutoff** *(requires Grid Import or House Consumption sensor)* | Tracks sustained peak grid import (`> 4 kW` for `30 min`) and forces HVAC `off` immediately (bypasses min-run coasting). | Same. | Same (if a smart meter / Shelly / CT clamp power sensor is mapped). |
| **Overnight Heating (`22:00–05:55`)** *(optional toggle)* | Stepped comfort curve (`19 → 20 → 20.5 → 21 °C`) or single flat target + optional 5 AM living warm-up + clean `05:55` shutoff + `00:00–06:00` cold room alert. | Same. | Same. |
| **Anti-Short-Cycling & Min-Run Coasting** | Holds `cool`/`heat` on for `30 min` default—coasting at current room temp (`low` fan) if demand ends early—plus `15 min` off cooldown before restarting. | Same. | Same. |
| **Extra Dashboard Entities Created** | `Solar Surplus Active`, `Solar Surplus Threshold`, plus `Usable Battery Energy (kWh)`, `Projected End-of-Peak SOC (%)`, `Est. Battery HVAC Runtime (h)`, and `Projected SOC Floor` *(or `Peak Battery SOC Reserve` in static mode)*. | `Solar Surplus Active`, `Solar Surplus Threshold` *(all battery entities hidden)*. | Clean core controls only *(all solar & battery entities hidden)*. |

---

## Battery Sizing Intelligence (Capacity-Aware vs. Static SOC)

For **Solar + Battery** homes, entering **Battery Capacity (kWh)** upgrades peak protection from static percentages to an energy budget:

| Mode | How Peak Cooling Is Decided | Best For |
|---|---|---|
| **Capacity-Aware** *(Battery Capacity kWh entered)* | Calculates live **Usable kWh** above your reserve floor (`15%` default) and **Projected End-of-Peak SOC** across the exact hours remaining until `peak_end`. Automatically acts **more prudently** on small batteries (`8–10 kWh`) or early peak (`17:00`), and **more comfortably** on large batteries (`24–40 kWh`) or late peak (`20:15`). | Anyone who knows their battery size in kWh (recommended). |
| **Static SOC %** *(Battery Capacity left blank / `0`)* | Uses fixed SOC thresholds (`Peak Minimum Battery SOC` default `57%`, `Abundant` default `75%`). | Quick setup or testing without estimating HVAC kW draw. |

---

## Optional Environmental & Air Quality Add-Ons

All environmental sensors are optional and work identically across Solar + Battery, Solar Only, and Grid-Only setups:

| Optional Input | What It Unlocks | When Omitted |
|---|---|---|
| **Weather Entity (`weather.*`)** or **Forecast Max Sensor** | Enables temperature-based Free-Period Pre-Cool (`> 24 °C`) / Pre-Heat (`< 16 °C`), dynamic heatwave setpoint shifting (`> 35 °C`), and cold-day heating. Weather entities also provide outdoor temperature automatically. | Uses default cooling targets (`base_ideal_temp` / `+4 °C` without solar); skips forecast-triggered free-period banking. |
| **Outdoor Temperature Sensor** *(or Weather Entity)* | Enables **`Economizer Free Cooling Available`** (`≥ 2 °C` cooler outside):<br>• **Fresh-Air Intake ON**: runs low-power `fan_only` with dampers open.<br>• **Recirculating (Default OFF)**: acts as an **"Open Windows" advisory** without wasting fan power, and blocks hot-attic duct mixing when outdoor > indoor. | Economizer binary sensor is hidden; indoor-spread mixing still works across zones. |
| **In-Duct / Supply Air Temperature** *(auto-detected from iZone `supply_temperature`, or optional sensor)* | Enables **Hot-Duct Protection** (aborts `fan_only` + 30-min backoff if moving supply air is warmer than rooms or `≥ 27.5 °C`), **Post-Cooling Residual Cold Flush** (`low` fan harvests leftover coil coldness after pre-cool/solar cooling), and **Mild-Warm Comfort Breeze** (`25–27.5 °C` when supply air is verified cool). | Falls back to `outdoor_temp_c` + low-PV roof-heat guard (`outdoor ≤ indoor - 1.5 °C` & `PV < 1.5 kW`) for Comfort Breeze and Hot-Duct Protection. |
| **CO2 Sensors** | Triggers smart `fan_only` mixing when CO2 exceeds threshold (`750 ppm` default, `80 ppm` hysteresis), with **Adaptive CO2 tightening** (`-100` to `-150 ppm` when rooms are warm & ducts are safe) and day/night quiet fan speeds. | CO2 ventilation skipped; `Target CO2 Threshold` entity is hidden. |
| **Humidity Sensors** | Triggers `dry` mode when humidity exceeds `55%` (warm rooms `> 24 °C`) or `60%` (mild rooms), automatically falling back to `fan_only` during peak low-battery / grid-protect hours. | Dehumidification skipped. |

---

## Supported HVAC Architectures

| HVAC Type | Example Hardware | Control Behavior |
|---|---|---|
| **Ducted + Zone Controllers** | iZone, Actron Air, AirTouch, Advantage Air / MyAir | Controls master HVAC mode/fan + per-zone on/off & setpoints (auto-detecting `heat_cool` vs. `cool`/`heat` from each zone's `hvac_modes`) + optional `number.*` or `cover.*` dampers. |
| **Single-Zone / Split / Smart Thermostat** | Daikin, Mitsubishi, Sensibo, Ecobee, Nest | Controls `hvac_mode`, `fan_mode`, and `temperature` directly on one `climate.*` entity (automatically converts `°C ↔ °F`). |
| **Multi-Split (Independent Room Units)** | Separate room split-system ACs | Controls each room `climate.*` unit independently with no master controller required. |
