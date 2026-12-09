# Creating a Smart Climate Optimizer Dashboard in Home Assistant

This guide shows how to build a dedicated **Smart Climate** dashboard in Home Assistant using **100% built-in cards** (no custom HACS frontend cards required). It gives you:

- Master **Automation** and **Dry-Run Mode** toggles
- One-tap buttons for **Force Evaluate**, **1-Hour Manual Override**, and **Resume**
- A live **Dry-Run Action Inspector** showing the exact `[DRY-RUN]` service calls and plain-English reasoning
- Live-tunable threshold sliders (Base Ideal Temp, Peak SOC Reserve, Solar Surplus, Pre-Cool/Pre-Heat Targets, CO2)
- A 24-hour **History Graph** to compare recommended vs. actual HVAC behavior during Dry-Run

---

## Step 1: Create a New Dashboard

1. In Home Assistant, go to **Settings → Dashboards**.
2. Click **+ Add Dashboard** (bottom right) and choose **New dashboard from scratch**.
3. Configure:
   - **Title**: `Smart Climate`
   - **Icon**: `mdi:home-thermometer`
   - **Show in sidebar**: Enabled
4. Click **Create**, then open **Smart Climate** from the left sidebar.

---

## Step 2: Paste the Dashboard YAML

1. Click the **pencil icon (Edit Dashboard)** in the top right.
2. Click the **three-dot menu (⋮)** in the top right → **Raw configuration editor**.
3. Replace the contents with the YAML below and click **Save** (then click **X** and **Done**).

```yaml
title: Smart Climate
views:
  - title: Optimizer
    path: optimizer
    icon: mdi:brain
    type: masonry
    cards:
      # 1. Master Controls & Quick Actions
      - type: vertical-stack
        cards:
          - type: entities
            title: Master Controls
            show_header_toggle: false
            entities:
              - entity: switch.smart_climate_optimizer_automation_enabled
                name: Automation Enabled
              - entity: switch.smart_climate_optimizer_dry_run_mode_advise_only
                name: Dry-Run Mode (Advise Only)
              - entity: sensor.smart_climate_optimizer_active_strategy
                name: Active Strategy
              - entity: sensor.smart_climate_optimizer_energy_tier
                name: Energy Tier
              - entity: sensor.smart_climate_optimizer_recommended_hvac_mode
                name: Recommended HVAC Mode
              - entity: sensor.smart_climate_optimizer_recommended_fan_mode
                name: Recommended Fan Mode

          - type: horizontal-stack
            cards:
              - type: button
                name: Evaluate Now
                icon: mdi:refresh
                tap_action:
                  action: perform-action
                  perform_action: smart_climate.force_evaluate
              - type: button
                name: Pause 1h
                icon: mdi:pause-circle-outline
                tap_action:
                  action: perform-action
                  perform_action: smart_climate.set_temporary_override
                  data:
                    minutes: 60
              - type: button
                name: Resume
                icon: mdi:play-circle-outline
                tap_action:
                  action: perform-action
                  perform_action: smart_climate.set_temporary_override
                  data:
                    minutes: 0

      # 2. Live Intelligence & Dry-Run Action Inspector
      - type: markdown
        title: Live Decision & Planned Actions
        content: >
          {% set s = 'sensor.smart_climate_optimizer_active_strategy' %}
          {% set dry = state_attr(s, 'dry_run') %}
          **Mode:** {{ 'DRY-RUN (Advise Only)' if dry else 'ACTIVE CONTROL' }}  
          **Strategy:** `{{ states(s) }}`  
          **Recommended HVAC:** `{{ states('sensor.smart_climate_optimizer_recommended_hvac_mode') }}` (Fan: `{{ states('sensor.smart_climate_optimizer_recommended_fan_mode') }}`)  
          **Ideal Temp:** {{ states('sensor.smart_climate_optimizer_ideal_temperature') }} °C | **Effective Target:** {{ states('sensor.smart_climate_optimizer_effective_target_temperature') }} °C  

          **Reason:**  
          {{ state_attr('sensor.smart_climate_optimizer_decision_reason', 'full_reason') or states('sensor.smart_climate_optimizer_decision_reason') }}

          {% set actions = state_attr(s, 'last_actions') or [] %}
          **Last Planned / Executed Actions:**
          {% for a in actions %}
          - `{{ a }}`
          {% else %}
          - None
          {% endfor %}

          {% set zones = state_attr(s, 'zone_commands') or [] %}
          {% if zones | length > 0 %}
          **Zone Targets:**
          {% for z in zones %}
          - `{{ z.entity_id }}`: **{{ z.hvac_mode }}**{% if z.target_temp_c is not none %} @ {{ z.target_temp_c }} °C{% endif %}
          {% endfor %}
          {% endif %}

      # 3. Energy, Economizer & Alert Indicators
      - type: entities
        title: Status & Protection Indicators
        entities:
          - entity: binary_sensor.smart_climate_optimizer_free_energy_period_active
            name: Free Energy Period Active
          - entity: binary_sensor.smart_climate_optimizer_solar_surplus_active
            name: Solar Surplus Active
          - entity: binary_sensor.smart_climate_optimizer_economizer_free_cooling_available
            name: Economizer Free Cooling Available
          - entity: binary_sensor.smart_climate_optimizer_high_usage_guard_active
            name: High Usage Guard Active
          - entity: binary_sensor.smart_climate_optimizer_hot_duct_protection_active
            name: Hot Duct Protection Active
          - entity: binary_sensor.smart_climate_optimizer_overnight_cold_room_alert
            name: Overnight Cold Room Alert
          # Optional — created automatically when Battery Capacity (kWh) is configured:
          - entity: sensor.smart_climate_optimizer_usable_battery_energy
            name: Usable Battery Energy
          - entity: sensor.smart_climate_optimizer_projected_end_of_peak_soc
            name: Projected End-of-Peak SOC
          - entity: sensor.smart_climate_optimizer_estimated_battery_hvac_runtime
            name: Est. HVAC Battery Runtime

      # 4. Live-Tunable Thresholds
      - type: entities
        title: Live Tuning
        entities:
          - entity: number.smart_climate_optimizer_base_ideal_temperature
            name: Base Ideal Temperature
          # Use Projected End-of-Peak SOC Floor when Battery Capacity (kWh) is set;
          # otherwise use number.smart_climate_optimizer_peak_battery_soc_reserve:
          - entity: number.smart_climate_optimizer_projected_end_of_peak_soc_floor
            name: Projected End-of-Peak SOC Floor
          - entity: number.smart_climate_optimizer_solar_surplus_threshold
            name: Solar Surplus Threshold
          - entity: number.smart_climate_optimizer_free_period_pre_cool_target
            name: Free-Period Pre-Cool Target
          - entity: number.smart_climate_optimizer_free_period_pre_heat_target
            name: Free-Period Pre-Heat Target
          - entity: number.smart_climate_optimizer_target_co2_threshold
            name: Target CO2 Threshold

      # 5. 24-Hour Dry-Run Comparison Graph
      - type: history-graph
        title: 24-Hour Optimizer Timeline
        hours_to_show: 24
        entities:
          - entity: sensor.smart_climate_optimizer_recommended_hvac_mode
            name: Recommended Mode
          - entity: sensor.smart_climate_optimizer_active_strategy
            name: Strategy
          - entity: sensor.smart_climate_optimizer_ideal_temperature
            name: Ideal Temp
          - entity: sensor.smart_climate_optimizer_effective_target_temperature
            name: Target Temp
```

---

## Step 3: Customize for Your Home

### Optional Entities You Didn't Configure
Smart Climate Optimizer only creates entities for features/sensors you configured during setup. If you see **"Entity not available"** on a row (for example, if you don't have CO2 sensors, a battery, or a free-energy period), edit that card and remove the unused row:

- No battery → remove `number.smart_climate_optimizer_projected_end_of_peak_soc_floor` (or `peak_battery_soc_reserve`) and the 3 battery budget sensors
- Battery without capacity (static SOC % mode) → replace `number.smart_climate_optimizer_projected_end_of_peak_soc_floor` with `number.smart_climate_optimizer_peak_battery_soc_reserve` and remove the 3 battery budget sensors
- No solar PV → remove `binary_sensor.smart_climate_optimizer_solar_surplus_active` and `number.smart_climate_optimizer_solar_surplus_threshold`
- No free-energy window → remove `binary_sensor.smart_climate_optimizer_free_energy_period_active` and the two `free_period_*` number entities
- No CO2 sensors → remove `number.smart_climate_optimizer_target_co2_threshold`
- No outdoor / weather sensor → remove `binary_sensor.smart_climate_optimizer_economizer_free_cooling_available`

### Compare Against Your Real HVAC & Solar in the History Card
To visually compare Dry-Run decisions against your live system, add your own HVAC, PV, and battery entities to the **24-Hour Optimizer Timeline** card (or add a second History Graph card). For example, on an iZone + Sigenergy setup:

```yaml
- type: history-graph
  title: Dry-Run vs Actual HVAC & Solar
  hours_to_show: 24
  entities:
    - entity: climate.izone_controller_402001812
      name: Actual HVAC
    - entity: sensor.smart_climate_optimizer_recommended_hvac_mode
      name: Dry-Run Recommended
    - entity: sensor.sigen_plant_pv_power
      name: PV Power (kW)
    - entity: sensor.sigen_plant_battery_state_of_charge
      name: Battery SOC (%)
```

### Verify Entity IDs (Area Prefix or Renamed Device)
- **Area prefix**: If you assigned the Smart Climate Optimizer device to an Area during setup (for example, **Office**), Home Assistant automatically prepends the area name to every entity ID (e.g., `sensor.office_smart_climate_optimizer_active_strategy`). Either leave the Area blank for this whole-house controller, or do a quick find-and-replace of `smart_climate_optimizer_` → `<area>_smart_climate_optimizer_` in the YAML above.
- **Check exact IDs**: You can always verify entity IDs at **Settings → Devices & Services → Smart Climate Optimizer → Entities**.
