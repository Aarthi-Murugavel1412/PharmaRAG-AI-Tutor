---
doc_type: "machine"
scope: "machine_specific"
machine_code: "VM-BLEND"
machine_name: "Octagonal Blender (OB-01)"
stage_number: 5
aliases: ["blender", "blending", "octagonal", "lubrication", "magnesium stearate", "rsd"]
status: "DRAFT - generated from the simulator recipe; needs subject-expert review"
---
# VM-BLEND - Octagonal Blender (OB-01)

## Overview & Purpose
VM-BLEND is stage 5 of 9 in the Paracetamol 500 mg film-coated tablet batch (68.50 kg recipe).
Octagonal blender pre-blend 15 min @ 12 RPM, add 1.0 kg Mg. Stearate, mix 3 min (RSD ≤ 2.0%).

Input: 67.4 kg milled Paracetamol granules + 1.0 kg Magnesium Stearate.
Expected output: 68.4 kg lubricated Paracetamol blend (RSD ≤ 2.0%)

## Standard Operating Steps
1. Ensure blender is at HOME (0°) & charge 67.4 kg milled granules
2. Run 15:00 min Pre-Blend at 12 RPM
3. Charge 1.0 kg Magnesium Stearate ONLY after pre-blend finishes, mix 3:00 min
4. Draw top/mid/bottom thief sample (RSD ≤ 2.0%), jog HOME (0°) & discharge

## Critical Process Parameters & Operating Limits
- Blender speed (RPM): 12
- Pre-blend time (s): 900
- Lubrication time (s): 180
- Blend uniformity RSD limit (%): 2.0
- Pre-Blend Time: target 900 s, allowed 840 to 960 s. Complete full pre-blend before adding lubricant.
- Uniformity RSD: target 1.2 %, allowed 0.5 to 2.0 %, alarm limit 2.0. Early Mg Stearate or clumping fails RSD > 2.0%.

## Mandatory Safety Interlocks & GMP Rules
1. Charge only at the HOME position with the butterfly valve closed. Jog and charging are blocked while the blender is moving.
2. The safety guard shows LOCKED while the shell rotates. Nobody enters the guarded zone until it has stopped.
3. Complete the full pre-blend before adding lubricant. Adding it early causes a uniformity (RSD) failure.
4. Blend uniformity must be at or below the RSD limit. If it fails, a corrective re-blend or escalation to QMS is required.
5. Open the discharge valve only after blending is complete, then send to compression.

## Common Operational Deviations
- Blend Uniformity Segregation (%RSD > 2.0%) (Advanced): Thief sampling fails acceptance limit due to lubricant micro-agglomerates. Learning goal: Run corrective re-blend homogenization & pass resample before discharge.
- Safety Light Curtain Perimeter Interlock Trip (Beginner): Photoelectric curtain beam interrupted around octagonal shell mid-preblend. Learning goal: Inspect safety perimeter clearance, reset safety relay & complete blending cycle.
- Pneumatic Vacuum Conveying Blower Failure (Beginner): Vacuum transfer differential drops below -0.35 bar while charging milled granules. Learning goal: Clean blocked vacuum HEPA intake filter, restore -0.48 bar pressure & vacuum-charge granules.
- Shell & RTC Bin Static Earthing Continuity Loss (> 10 Ω) (Beginner): ATEX electrostatic ground continuity clamp detached; earth loop resistance reads 52 Ω. Learning goal: Fasten grounding clamp to shell & RTC bin and confirm < 2 Ω continuity before charging.
- Worm-Gear Drive Motor Overload (> 12.0 A) (Intermediate): Dense Paracetamol granule mass spikes gearbox drive current to 14.6 A mid-preblend. Learning goal: Silence alarm, inspect shaft clearance, reset VFD thermal trip & resume cascading.
- Shell Tumbling Speed VFD Drift (18 RPM Overspeed) (Intermediate): VFD speed drifts upward to 18 RPM, risking centrifugal wall pinning instead of cascading. Learning goal: Lock VFD closed-loop encoder PID back to validated 12 RPM tumbling regime.
- Pneumatic Discharge Butterfly Valve Seal Jam (Intermediate): Compacted powder bridge binds butterfly discharge disc at 15° open on valve command. Learning goal: Fire pneumatic declog pulse, free butterfly disc seat & complete RTC bin discharge.
- RTC Bin Inflatable Docking Collar Leak (< 1.5 bar) (Beginner): Silicone RTC coupling collar drops to 0.3 bar prior to blend discharge. Learning goal: Inflate silicone RTC collar to 2.0 bar airtight seal before opening discharge valve.
