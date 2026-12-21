---
doc_type: "machine"
scope: "machine_specific"
machine_code: "VM-DRY"
machine_name: "Fluid Bed Dryer (FBD-01)"
stage_number: 3
aliases: ["dryer", "fbd", "drying", "fluid bed", "lod", "moisture"]
status: "DRAFT - generated from the simulator recipe; needs subject-expert review"
---
# VM-DRY - Fluid Bed Dryer (FBD-01)

## Overview & Purpose
VM-DRY is stage 3 of 9 in the Paracetamol 500 mg film-coated tablet batch (68.50 kg recipe).
Fluid bed drying at 60 °C / 450 CFM to target moisture LOD ≤ 2.0%, then cool bed ≤ 35 °C.

Input: 90.4 kg wet Paracetamol granules at ~26 % initial moisture (LOD).
Expected output: ~67.8 kg dried granules at LOD 1.0 – 2.0% (≈ 22.6 kg water evaporated)

## Standard Operating Steps
1. Dock trolley & transfer 90.4 kg wet granules pneumatically into FBD bowl
2. Inflate bowl seal ≥ 0.30 bar and start blower at 450 CFM (Level 4)
3. Switch Heater ON (60 °C) until drying countdown completes
4. Sample LOD (must be ≤ 2.0%), engage Cooling Mode to ≤ 35 °C & discharge

## Critical Process Parameters & Operating Limits
- Inlet air temperature, minimum (°C): 60
- Inlet air temperature, maximum (°C): 70
- Fluidisation airflow target (CFM): 450
- LOD minimum (%): 1.0
- LOD maximum (%): 2.0
- Initial wet-granule LOD (%): 26.2
- Bed temperature before discharge, maximum (°C): 35
- Filter bag differential pressure alarm (Pa): 150
- Inlet Air Temp: target 60 °C, allowed 55 to 65 °C, alarm limit 70. Maintain 60 °C inlet air for controlled evaporation.
- Target LOD: target 1.8 %, allowed 1.0 to 2.0 %, alarm limit 2.0. Discharge blocked until LOD ≤ 2.0%.

## Mandatory Safety Interlocks & GMP Rules
1. Load the wet granules with the bowl seal deflated. Inflate the seal to at least 0.30 bar before starting the blower.
2. The heater trips off if airflow drops below 50 CFM.
3. The drying timer only runs while the heater is on, airflow is established, the seal is good and inlet temperature is near its setpoint.
4. Discharge is blocked until LOD passes (at or below the limit). If LOD fails, drying is extended.
5. Cool the bed to the limit before deflating the seal and discharging. A high filter differential pressure is cleared with the bag shaker.

## Common Operational Deviations
- Filter Bag Differential Pressure Spike (> 150 Pa) (Beginner): Internal filter sleeves choked with powder cake mid-drying; differential pressure spikes > 150 Pa. Learning goal: Recognize exhaust airflow restriction, silence alarm, and fire reverse-pulse bag shaker to restore safe ΔP.
- Inlet Heating Coil Safety Relay Trip (Beginner): Process air heater contactor trips offline mid-cycle; temperature collapses toward ambient. Learning goal: Verify minimum fluidisation airflow (≥ 450 CFM) and reset heating coil safety relay.
- Process Air Overheat Excursion (> 75.0 °C) (Intermediate): Inlet process air temperature surges to 78.5 °C threatening active API thermal degradation. Learning goal: Engage emergency cold air bypass to quench inlet airstream and stabilize bed temperature.
- Fluidisation Air Velocity / CFM Collapse (< 250 CFM) (Intermediate): Blower VFD drive failure drops airflow to 140 CFM, collapsing fluidized bed. Learning goal: Reset blower inverter drive fault and re-ramp fluidisation airflow to Level 4 (450 CFM).
- Inflatable Bowl Silicone Gasket Pressure Loss (< 0.25 bar) (Intermediate): Inflatable silicone bowl seal drops to 0.12 bar mid-drying, threatening powder cleanroom escape. Learning goal: Re-pressurize inflatable silicone seal to ≥ 0.30 bar and complete containment stabilization hold.
- Premature Discharge Interlock Prior to LOD Spec (LOD > 2.0%) (Intermediate): Attempted bowl deflation while granule LOD remains at 3.2% (spec: ≤ 2.0%). Learning goal: Acknowledge premature discharge lockout, enforce drying cycle completion, and confirm LOD ≤ 2.0%.
