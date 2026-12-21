---
doc_type: "machine"
scope: "machine_specific"
machine_code: "VM-PACK"
machine_name: "Blister & Packing Lines (BLP-01, AAP-01, SCT-01, BTP-01)"
stage_number: 9
aliases: ["packing", "packaging", "blister", "cartoning", "sealing", "vacuum leak"]
status: "DRAFT - generated from the simulator recipe; needs subject-expert review"
---
# VM-PACK - Blister & Packing Lines (BLP-01, AAP-01, SCT-01, BTP-01)

## Overview & Purpose
VM-PACK is stage 9 of 9 in the Paracetamol 500 mg film-coated tablet batch (68.50 kg recipe).
PVC blister packing line: calibrate Fill/OCR cameras, heat seal 170–180 °C & pass −0.8 bar leak test.

Input: Approved Paracetamol coated tablets (~97,000 tablets / 68.4 kg).
Expected output: Finished PVC blister cartons reconciled & leak-tested PASS

## Standard Operating Steps
1. Calibrate Fill & OCR cameras (CALIBRATE) before feeding web
2. Adjust Sealing Temp setpoint into 170–180 °C recipe & wait for forming heater ≥ 130 °C
3. Start Web Feed & run −0.8 bar methylene blue Vacuum Leak Test
4. Reconcile good blisters, rejects & cartons and complete batch record

## Critical Process Parameters & Operating Limits
- Sealing temperature, minimum (°C): 170
- Sealing temperature, maximum (°C): 180
- Reject limit (kg): 3.35
- Sealing Temp: target 175 °C, allowed 170 to 180 °C, alarm limit 185. Underheat < 170 °C fails −0.8 bar vacuum leak test.

## Mandatory Safety Interlocks & GMP Rules
1. Calibrate the fill and OCR cameras first.
2. Set the sealing temperature inside the allowed window. Underheating fails the vacuum leak test.
3. Start the web feed to run the line, then run the vacuum leak test.
4. Monitor the IPQC checks (seal, leak test, OCR print, integrity, weight) during the run before completing the batch.

## Common Operational Deviations
- Heat Sealer Platen Underheat Trip (Intermediate): Sealer zone drops 20 °C below lower sealing spec causing blister seal failure. Learning goal: Stop blister line, restore 170–180 °C sealing temp & re-verify leak test.
- Vacuum Dye Methylene Blue Leak Breach (Advanced): Blister vacuum challenge at -0.8 bar detects methylene blue dye penetration in 2 pockets. Learning goal: Quarantine suspect blister batch, re-tension lidding foil & pass confirmatory dye test.
- PVC Thermoforming Plate Underheat (114.5 °C) (Intermediate): Thermoforming preheating plate drops to 114.5 °C, creating shallow warped blister pockets. Learning goal: Switch to auxiliary heating circuit, ramp to 135 °C, and verify pocket depth.
- Foil Web Infeed Brake Tension Excursion (52.8 N) (Intermediate): Dancer arm brake slippage causes excessive web draw tension, distorting pocket registration. Learning goal: Halt infeed, re-align pneumatic dancer arm brake, and re-zero tension offset.
- High-Voltage Spark Foil Micro-Pinhole Detection (Advanced): High-voltage spark detector trips on 3 micro-perforations in aluminum backing foil. Learning goal: Excise defective foil segment, splice clean web, and re-arm high-voltage sensor.
- Rotary Brush Feeder Starvation (Empty Pockets > 2.0%) (Intermediate): Tablet bridging in hopper feed chute starves downstream pockets, reaching 4.8% empty rate. Learning goal: Agitate feeder throat, clear tablet bridging, and adjust sweeper brushes.
- In-line Vision Tablet Integrity Reject Spike (6.2%) (Advanced): CCD camera rejects chipped and cracked cores inside sealed blister cavities at 6.2%. Learning goal: Pause feed, purge broken cores, clean optical light hood, and re-calibrate vision.
- Continuous Inkjet / Laser Batch Coder OCR Read Failure (Intermediate): Laser coder lens fogging causes 2D DataMatrix OCR read verification rate to drop to 84.5%. Learning goal: Perform solvent wipe on coder lens aperture, align OCR camera, and verify match.
