---
doc_type: "machine"
scope: "machine_specific"
machine_code: "VM-COAT"
machine_name: "Automatic Coating Pan (AC-01)"
stage_number: 7
aliases: ["coating", "coating pan", "film coating", "spray", "weight gain"]
status: "DRAFT - generated from the simulator recipe; needs subject-expert review"
---
# VM-COAT - Automatic Coating Pan (AC-01)

## Overview & Purpose
VM-COAT is stage 7 of 9 in the Paracetamol 500 mg film-coated tablet batch (68.50 kg recipe).
HPMC aqueous film coating at 65 °C inlet air & ≥ 0.6 bar atomizing air to +2.9% weight gain.

Input: 67.0 kg Paracetamol core tablets + 60 L polymer suspension.
Expected output: 68.9 kg smooth film-coated tablets (+2.9% weight gain)

## Standard Operating Steps
1. Load 67.0 kg core tablets, set pan speed (8 RPM) & run PREHEAT to exhaust ≥ 40 °C
2. Select SPRAY phase, confirm atomizing air ≥ 0.6 bar & start spray pump
3. Spray until +2.9% target weight gain (smooth appearance)
4. Run DRY cycle (300 s), switch to COOL (bed ≤ 35 °C), discharge & release

## Critical Process Parameters & Operating Limits
- Target coating weight gain (%): 2.9
- Minimum atomizing air pressure (bar): 0.6
- Inlet air temperature, minimum (°C): 65
- Target Weight Gain: target 2.9 %, allowed 2.0 to 5.0 %. Maintain ≥ 5 RPM pan speed during spraying.
- Atomizing Air: target 0.6 bar, allowed 0.5 to 0.8 bar. Low atomizing air interlocks spray gun.

## Mandatory Safety Interlocks & GMP Rules
1. Phases run in order: PREHEAT, SPRAY, DRY, COOL.
2. Exhaust temperature must reach the minimum before spraying. Atomizing air must be at or above the minimum, or the spray gun is interlocked.
3. Keep pan speed in the allowed range during spraying and discharge.
4. The spray pump stops automatically at the target weight gain.
5. Finish drying, cool the bed to the limit, then open the discharge chute. Close the chute before sending to inspection.

## Common Operational Deviations
- Atomizing Air Manifold Pressure Drop (< 0.6 bar) (Intermediate): Compressed air header pressure drops to 0.25 bar during spray cycle, triggering spray pump interlock. Learning goal: Acknowledge buzzer, restore compressed air regulator to 1.2 bar, purge spray manifold, and resume coating.
- Inlet Heater Trip / Exhaust Underheat (< 40 °C) (Intermediate): Heater interruption drops exhaust temp to 32.5 °C during active film spraying, threatening tablet overwetting. Learning goal: Halt spray pump, reset heater bank, stabilize exhaust ≥ 42 °C, and resume smooth drying.
- Spray Gun Nozzle Clog / Delivery Stall (Advanced): Suspension pigment drying in fluid tip spikes nozzle backpressure to 3.8 bar and stalls spray feed. Learning goal: Acknowledge alarm, pulse-clean nozzle with warm WFI needle wash, verify atomized mist, and restart spray.
- Pattern Air Pressure Collapse (< 0.5 bar) (Intermediate): Pattern air regulator diaphragm fails, dropping pattern pressure to 0.2 bar and concentrating droplet spray. Learning goal: Silence buzzer, re-align pattern valve to 0.9 bar, verify wide elliptical fan geometry, and resume.
- Pan Negative Differential Pressure Loss (ΔP > -15 Pa) (Intermediate): Exhaust blower VFD slip drops pan differential pressure to -5 Pa, risking cleanroom aerosol escape. Learning goal: Acknowledge buzzer, increase exhaust fan speed to restore -35 Pa pan draft, and resume spray.
- Cleanroom Pan Access Door Interlock Breach (Beginner): Tempered glass access door magnetic switch opens mid-cycle, triggering emergency pan stop. Learning goal: Inspect perimeter gasket, latch door securely, confirm interlock armed, and restart pan rotation.
- Unload Diverter Chute Pneumatic Jam (Beginner): Discharge gate pneumatic cylinder actuator binds at 30% stroke during batch unloading. Learning goal: Silence buzzer, clear obstruction in diverter chute, verify full open stroke, and resume discharge.
