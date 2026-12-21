---
doc_type: "machine"
scope: "machine_specific"
machine_code: "VM-COMP"
machine_name: "Rotary Tablet Press (RTP-01 / DRTP-01)"
stage_number: 6
aliases: ["compression", "tablet press", "rtp", "drtp", "press", "metal detector", "hardness"]
status: "DRAFT - generated from the simulator recipe; needs subject-expert review"
---
# VM-COMP - Rotary Tablet Press (RTP-01 / DRTP-01)

## Overview & Purpose
VM-COMP is stage 6 of 9 in the Paracetamol 500 mg film-coated tablet batch (68.50 kg recipe).
Rotary press compression: 665–705 mg weight (685 mg target, ±3 %), 10–14 kp hardness, 5.0–5.4 mm thickness.

Input: 68.4 kg lubricated Paracetamol blend (~100,000 tablet target at 685 mg).
Expected output: ~67.0 kg core Paracetamol tablets (685 mg avg, 10–14 kp)

## Standard Operating Steps
1. Pass Metal Detector challenge test (Fe/SS) before enabling feeder
2. Adjust Fill Depth (665–705 mg) and Main Force (10–14 kp hardness)
3. Engage Force Feeder & monitor live IPQC weight/hardness/thickness trends
4. Verify reject count ≤ 3.0 kg & release core tablets to coating

## Critical Process Parameters & Operating Limits
- Tablet weight, minimum (mg): 665
- Tablet weight, maximum (mg): 705
- Hardness, minimum (kp): 10
- Hardness, maximum (kp): 14
- Thickness, minimum (mm): 5.0
- Thickness, maximum (mm): 5.4
- Reject limit (kg): 3.0
- Tablet Weight: target 685 mg, allowed 665 to 705 mg, alarm limit 720. Keep within 665–705 mg via Fill Depth.
- Hardness: target 12.0 kp, allowed 10.0 to 14.0 kp, alarm limit 15.0. Keep within 10–14 kp via Main Compression Force.

## Mandatory Safety Interlocks & GMP Rules
1. The metal detector challenge test must PASS before the force feeder can be started. After an emergency stop the test must be repeated.
2. Set fill depth so tablet weight is inside the window, and main force so hardness is inside its window, before starting.
3. Monitor the in-process quality control (IPQC) values during the run. An out-of-limit setting raises an alarm.
4. Out-of-specification tablets are auto-rejected. Send the core tablets to coating only when the run is complete.

## Common Operational Deviations
- Fill Depth Weight Cam Drift (+45 mg Overweight) (Intermediate): Turret vibration loosens fill depth weight cam; average tablet weight surges to 695 mg. Learning goal: Identify checkweigher alarm and dial back Fill Depth Cam (−40 mg) to re-center within 630–670 mg.
- Metal Detector Challenge Piece Diverter Stall (Beginner): Fe/SS test challenge piece fails to actuate high-speed flap diverter gate during pre-compression check. Learning goal: Inspect pneumatic plunger, free diverter solenoid, and verify clean test passage before starting press.
- Main Compression Roller Hydraulic Pressure Drop (Intermediate): Hydraulic accumulator pressure drops, collapsing tablet breaking force to 7.2 kp (spec: 10–14 kp). Learning goal: Re-pressurize main compression roller hydraulic power pack and confirm hardness ≥ 10.0 kp.
- Force Feeder Hopper Throat Granule Bridge (Intermediate): Cohesive granule arching starves rotating paddle feeder; tablet weight collapses to 575 mg. Learning goal: Pulse pneumatic de-bridging jet, ramp feeder paddle speed (+5 RPM), and restore steady die fill.
- Turret Main Drive Motor Current Overload (> 18.5 A) (Intermediate): Powder caking in die bores spikes turret drive motor load to 22.4 A, tripping thermal VFD relay. Learning goal: Silence siren, reset VFD thermal overload relay, and verify drive current stabilizes ≤ 12.0 A.
- Turret Polycarbonate Safety Enclosure Guard Trip (Beginner): Front maintenance guard opened mid-cycle; electro-magnetic caliper disc brake emergency halts turret. Learning goal: Ensure tooling zone clearance, latch polycarbonate safety door, and re-arm master safety relay.
- Pre-Compression Air Entrapment / Tablet Capping (Advanced): Insufficient pre-compression de-aeration traps air pockets, shearing tablet crowns upon die ejection. Learning goal: Optimize pre-compression force to 3.0 kN, modulate punch dwell time, and eliminate capping defects.
