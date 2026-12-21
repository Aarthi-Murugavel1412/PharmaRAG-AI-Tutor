---
doc_type: "machine"
scope: "machine_specific"
machine_code: "VM-INSP"
machine_name: "Tablet Inspection (VIS-01)"
stage_number: 8
aliases: ["inspection", "vision", "camera", "defect", "rejects"]
status: "DRAFT - generated from the simulator recipe; needs subject-expert review"
---
# VM-INSP - Tablet Inspection (VIS-01)

## Overview & Purpose
VM-INSP is stage 8 of 9 in the Paracetamol 500 mg film-coated tablet batch (68.50 kg recipe).
Optical roller camera inspection; audit flagged tablets in Top View to minimize false rejects.

Input: 68.9 kg film-coated Paracetamol tablets (~97,900 tablets at ~705 mg coated).
Expected output: Approved coated tablets released to Stage 9 Blister Line

## Standard Operating Steps
1. Run camera reference Calibration & Challenge Test (10 known-defect tablets)
2. Start roller inspection & monitor chipped/crack/speck rejections
3. Switch to Top View (T) to audit false-rejected tablets & use Accept/Reject
4. Ensure defect rate ≤ 8% and pass approved drum to Blister Packing

## Critical Process Parameters & Operating Limits
- Maximum defect rate (%): 8.0
- Max Defect Rate: target 6.0 %, allowed 0 to 8.0 %, alarm limit 8.0. Check Top View & Over-Rejection mode if rejects spike.

## Mandatory Safety Interlocks & GMP Rules
1. Calibrate the cameras before inspection.
2. The challenge test runs 10 known-defect tablets. All 10 must be rejected.
3. Over-rejection mode flags good tablets for manual check. Use the Top View to verify each flagged tablet and choose Accept or Reject.
4. If the defect rate rises above the limit, check the Top View and over-rejection mode before continuing.

## Common Operational Deviations
- Optical Camera Strobe Illumination Failure (< 400 lux) (Intermediate): Strobe array luminescence drops below 400 lux mid-inspection, invalidating vision camera calibration. Learning goal: Acknowledge buzzer, reset LED strobe unit, recalibrate optical sensors, and resume screening.
- Elevated Defect Rate & False-Reject Spike (> 5.0%) (Advanced): Surface defects and camera false alarms surge past 5.0% threshold, demanding Top View audit. Learning goal: Audit flagged tablets in Top View (T), prevent false rejects, and calibrate vision classifier.
- Inspection Roller Bed Conveyor VFD Stall (0 RPM) (Intermediate): Conveyor roller drive belt slips, stalling roller bed tumble motion at 0 RPM. Learning goal: Clear roller pinch points, reset conveyor drive VFD, and restore 60 RPM inspection cascade.
- Pneumatic High-Speed Reject Air Pressure Drop (< 3.5 bar) (Intermediate): Instrument air supply drops to 2.1 bar, weakening pneumatic reject diverter jets. Learning goal: Re-pressurize reject air manifold to 5.0 bar and confirm crisp defect diversion.
- Top View Telecentric Lens Dust Obscuration (Beginner): Coating powder fines accumulate on camera window, reducing transmittance to 72%. Learning goal: Perform cleanroom lint-free lens wipe with 70% IPA, recalibrate white balance, and resume.
- Optical Inspection Hood Safety Interlock Breach (Beginner): Polycarbonate front inspection hood opened mid-run, triggering emergency conveyor stop. Learning goal: Clear tooling zone, latch polycarbonate door securely, and re-arm safety interlock.
- Defect Reject Collector Bin High Level Sensor Trip (100% Full) (Beginner): Rejection collection chamber reaches 100% capacity, interlocking feed. Learning goal: Tare and replace locked reject collection liner, verify clear optical path, and resume.
