---
doc_type: "machine"
scope: "machine_specific"
machine_code: "VM-GRAN"
machine_name: "Rapid Mixer Granulator (RMG-01) & Vibro Sifter"
stage_number: 2
aliases: ["granulation", "granulator", "rmg", "binder", "wet massing", "high shear", "chopper", "impeller"]
status: "DRAFT - generated from the simulator recipe; needs subject-expert review"
---
# VM-GRAN - Rapid Mixer Granulator (RMG-01) & Vibro Sifter

## Overview & Purpose
VM-GRAN is stage 2 of 9 in the Paracetamol 500 mg film-coated tablet batch (68.50 kg recipe).
Charge powders, dry mix 5 min, pump 24.0 L binder solution, wet mass 4 min & wet mill discharge.

Input: 4 intra-granular materials (67.5 kg dry charge) + 24.0 L purified water as granulating fluid.
Expected output: ~90.4 kg uniform wet granules discharged to FBD product bowl

## Standard Operating Steps
1. Load raw materials from Stage 1 into RMG bowl & engage lid seal interlock
2. Run dry mixing for 5 min (Impeller Slow, Chopper Off)
3. Engage Binder Pump to spray 24.0 L solution evenly & wet mass for 4 min
4. Open discharge gate & run inline sifter to produce ~90.4 kg wet granules (67.5 kg solids + 24.0 L water, ~1.2 % sifter reject)

## Critical Process Parameters & Operating Limits
- Binder solution volume (L): 24.0
- Maximum impeller current (A): 18.0
- Dry mixing time (s): 300
- Wet massing time (s): 240
- Binder Volume: target 24.0 L, allowed 23.0 to 25.0 L, alarm limit 26.0. Target 24.0 L binder at slow/fast torque control.
- Max Impeller Current: target 14.5 A, allowed 8.0 to 18.0 A, alarm limit 18.0. Torque overload > 18 A triggers alarm.

## Mandatory Safety Interlocks & GMP Rules
1. Lock the vessel lid before starting any drive. Unlock the lid before charging powders.
2. Stop the impeller and chopper before unlocking the lid.
3. Start the impeller before the chopper.
4. The binder pump stops automatically at the target volume. An over-limit impeller current raises an overload alarm and can trip the drive.
5. Set the impeller to SLOW before opening the discharge valve. Close the valve when the bowl is empty.

## Common Operational Deviations
- Pneumatic Lid Seal Deflation & Cover Interlock (Beginner): Pneumatic bowl lid seal pressure drops mid-mix triggering safety interlock halt. Learning goal: Acknowledge alarm, re-arm pneumatic lid seal & complete 2s containment stabilization hold.
- Impeller Motor High-Viscosity Current Overload (> 28.5 A) (Intermediate): Heavy wet mass drag overloads 15 kW drive motor, tripping thermal VFD relay. Learning goal: Stop binder pump, reset motor overload relay, restart at slow speed, and disperse lumps.
- High-Shear Chopper Knife Mechanical Lump Jam (Intermediate): Chopper locked rotor trips circuit breaker; requires declog oscillation routine. Learning goal: Silence alarm, engage reverse declog oscillation routine, verify shaft free clearance.
- Binder Spray Peristaltic Nozzle Pressure Spike (> 3.2 bar) (Intermediate): Nozzle tip blockage prevents fine droplet atomization, risking binder puddling. Learning goal: Stop peristaltic pump, pulse heated purified water solvent purge, and restore conical spray.
- Pneumatic Discharge Piston Gate Granule Choke (Intermediate): Discharge gate jams at 35% open; requires pneumatic pulse clearance to prevent over-mixing. Learning goal: Halt impeller discharge assist, cycle pneumatic piston clearance bursts, and verify open feedback.
- Discharge Wet Granule Sifter Screen Mesh Blinding (Intermediate): Mesh apertures blinded by wet agglomerates; throughput decays to near zero. Learning goal: Stop vibro sifter, scrape screen with sanitary PTFE scraper, and restart vibration deck.
