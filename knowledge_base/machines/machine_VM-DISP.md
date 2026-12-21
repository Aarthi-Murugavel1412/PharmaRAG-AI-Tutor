---
doc_type: "machine"
scope: "machine_specific"
machine_code: "VM-DISP"
machine_name: "Dispensing Booth (RLAF) & Vibro Sifter"
stage_number: 1
aliases: ["dispensing", "rlaf", "laf", "sifter", "weighing", "balance", "vibro sifter", "dispensing booth"]
status: "DRAFT - generated from the simulator recipe; needs subject-expert review"
---
# VM-DISP - Dispensing Booth (RLAF) & Vibro Sifter

## Overview & Purpose
VM-DISP is stage 1 of 9 in the Paracetamol 500 mg film-coated tablet batch (68.50 kg recipe).
Dispense all 5 raw materials under LAF containment (10–25 Pa) with ±0.2% weigh accuracy.

Input: 5 raw material lots totaling 68.50 kg (Paracetamol BP 50.0 kg + 4 excipients).
Expected output: 5 sealed & verified raw material lots (68.50 kg total) ready for granulation

## Standard Operating Steps
1. Verify cleanroom HEPA differential pressure (10–25 Pa) & tare weigh scoop
2. Select each ingredient on rack, scoop onto digital balance to ±0.2% accuracy
3. Pass dispensed material through Vibro Sifter #40 & print weight slip
4. Seal each dispensed bag & complete 5/5 material reconciliation

## Critical Process Parameters & Operating Limits
- Booth differential pressure, minimum (Pa): 10
- Booth differential pressure, maximum (Pa): 25
- Weighing tolerance (fraction of target): 0.002
- Paracetamol BP Weight: target 50.0 kg, allowed 49.9 to 50.1 kg, alarm limit 0.2. Verify balance within ±0.2% before sealing bag.
- Booth HEPA ΔP: target 18 Pa, allowed 10 to 25 Pa, alarm limit 10. Maintain positive containment pressure ≥ 10 Pa.

## Mandatory Safety Interlocks & GMP Rules
1. Tare the balance before weighing. Weighing without taring breaks data integrity.
2. Check the booth differential pressure before and during dispensing. Below the interlock value, stop and close open containers.
3. Pass dispensed powder through the vibro sifter, print the weight slip and confirm it is VERIFIED before sealing the bag.
4. Seal each bag before moving to the next material. Reconcile all materials (5 of 5) before the batch is released.
5. Magnesium Stearate (1.00 kg) is kept separate and goes to the blender (VM-BLEND). It must never go to granulation.

## Common Operational Deviations
- LAF Booth HEPA Differential Pressure Loss (Beginner): HEPA pressure drops below 10 Pa interlock during API dispensing. Learning goal: Respond safely to containment ΔP breach before resuming weighing.
- API Balance Over-Dispensing Spike (Intermediate): Scoop control irregularity puts net weighed API outside valid tolerance limits. Learning goal: Identify out-of-tolerance weighment alarm and re-tare / adjust scoop weight within ±0.2%.
- Vibro Sifter 40-Mesh Screen Blinding (Intermediate): Agglomerated excipient clumps blind vibratory sieve mesh, creating backpressure. Learning goal: Pause vibro sifter, declog sieve deck using sanitary scraper, and re-engage vibration sequence.
- UV-C Germicidal Lamp Safety Interlock Trip (Advanced): UV-C germicidal lamp activates mid-weighing while operator is at the booth. Learning goal: Recognize UV hazard alarm, halt dispensing immediately, switch UV off and verify illumination safe state.
- Analytical Balance Load Cell Zero Drift (+35g) (Intermediate): Load cell thermal drift causes +35g offset on active weigh pan. Learning goal: Identify calibration drift warning, clear tare pan, and run 10 kg verification calibration routine.
