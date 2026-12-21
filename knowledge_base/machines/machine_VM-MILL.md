---
doc_type: "machine"
scope: "machine_specific"
machine_code: "VM-MILL"
machine_name: "Multi Mill (MM-01)"
stage_number: 4
aliases: ["mill", "milling", "multi mill", "sizing", "screen", "d50", "rotor"]
status: "DRAFT - generated from the simulator recipe; needs subject-expert review"
---
# VM-MILL - Multi Mill (MM-01)

## Overview & Purpose
VM-MILL is stage 4 of 9 in the Paracetamol 500 mg film-coated tablet batch (68.50 kg recipe).
Multi-Mill sizing with 1.0 mm round-hole screen, IMPACT blade at 1500 RPM (D50 300–500 µm).

Input: 67.8 kg dried Paracetamol granules from Fluid Bed Dryer.
Expected output: 67.4 kg milled granules (D50 300–500 µm)

## Standard Operating Steps
1. Click SCREEN CHECK to verify validated 1.0 mm round-hole sieve integrity
2. Select IMPACT blade mode and ramp rotor to 1500 RPM (Level 4)
3. Open Feed Gate and mill 67.8 kg granules while monitoring motor load ≤ 8.0 A
4. Run Sieve Size Analyzer (D50 300–500 µm PASS), close gate, stop rotor & send

## Critical Process Parameters & Operating Limits
- Required screen size (mm): 1.0
- Required blade mode: IMPACT
- Target rotor speed (RPM): 1500
- D50 minimum (µm): 300
- D50 maximum (µm): 500
- Maximum motor load (A): 8.0
- Target Rotor Speed: target 1500 RPM, allowed 1200 to 1800 RPM, alarm limit 8.0. Use IMPACT blade & 1500 RPM to maintain D50 300–500 µm.
- Particle Size D50: target 420 µm, allowed 300 to 500 µm. Verify via Sieve Size Analyzer before transfer.

## Mandatory Safety Interlocks & GMP Rules
1. Run SCREEN CHECK first. The rotor is interlocked until the screen is verified.
2. The blade mode (KNIFE or IMPACT) must match the validated mode for the product.
3. Keep motor load below the limit. An oversized lump can overload the motor.
4. Run the sieve size analyser (D50) before sending the milled granules on.
5. Close the feed gate and stop the rotor before sending to blending.

## Common Operational Deviations
- Sieve Screen Aperture Mismatch (1.4 mm vs 1.0 mm) (Beginner): Coarse 1.4 mm screen is mounted on the mill instead of validated 1.0 mm round-hole screen. Learning goal: Inspect sieve screen aperture during line clearance, swap to 1.0 mm validated screen, and verify integrity.
- Granule Slug Motor Overload (> 8.0 A) (Intermediate): Hard oversized dried granule agglomerate feeds into mill chamber, spiking current and tripping overload relay. Learning goal: Silence alarm, clear jammed agglomerate slug, reset motor overload relay, and safely resume milling.
- Rotor Blade Operating Edge Mode Mismatch (KNIFE vs IMPACT) (Intermediate): Rotor spinning in KNIFE edge direction instead of validated IMPACT mode for Paracetamol granules. Learning goal: Identify blade edge deviation, reverse rotor rotation to IMPACT orientation, and stabilize kinetics.
- Sieve Screen Mesh Perforation Wire Tear / Puncture (Advanced): In-line optical particle inspection flags oversized un-milled granule breakthrough due to sieve mesh rupture. Learning goal: Halt feed gate, replace punctured screen with certified fresh screen, quarantine receiver drum, and re-inspect.
- Rotor Drive Shaft Bearing Temperature Spike (> 65 °C) (Intermediate): Drive shaft high-speed bearing surges to 74.5 °C due to synthetic grease washout during continuous milling. Learning goal: Silence alarm, charge pharmaceutical synthetic polyurea grease into bearing block, and allow thermal cooldown.
- Pneumatic Rotary Feed Gate Granule Wedge Jam (Intermediate): Granule wedge binds rotary slide gate at 25% stroke, failing full-open limit switch confirmation. Learning goal: Execute automated pneumatic reverse-stroke declog routine to dislodge granules and confirm 100% stroke.
- Receiving Drum Static Ground Bonding Loss (> 10 Ω) (Beginner): ATEX electrostatic bonding clamp detached from receiving drum; loop resistance surges to 48 Ω. Learning goal: Burnish grounding contact faces, re-clamp bonding lead, and verify loop resistance < 2 Ω prior to milling.
- In-Process Sieve Analyzer D50 Excursion (> 550 µm) (Intermediate): In-process laser diffraction analyzer measures D50 = 565 µm (validated specification: 300–500 µm). Learning goal: Recalibrate diffraction analyzer zero baseline, trim rotor speed by +100 RPM, and confirm passing D50.
