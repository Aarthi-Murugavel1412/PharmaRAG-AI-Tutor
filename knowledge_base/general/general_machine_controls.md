---
doc_type: "general_controls"
scope: "general_controls"
machine_code: "ALL"
status: "DRAFT - taken from the project owner's specification; check state names against the app"
---
# Simulator Machine Controls & Cleanroom HMI Guide

## Standard Machine Operating Lifecycle
Every workstation is sequential. Controls unlock only after the previous safety gate passes:
1. Line clearance: confirm the previous batch's material and labels are removed.
2. Pre-check: verify calibration status, cleanliness tags and physical safety interlocks.
3. Ready: when all interlocks pass, recipe loading and the Start command unlock. Overdue calibration puts the unit on maintenance hold.
4. Running or paused: run the process parameters and watch the live gauges. The operator may pause safely.
5. Completed: only when the process end point is met and the batch mass is reconciled, before transfer to the next stage.

## Decision Controls (three options)
At critical decision points the operator picks from a dropdown. Each option is one of three classes:
- Fully correct: follows cGMP and the SOP limits, full points.
- Partially correct: an acceptable workaround with a minor compliance risk, a warning and partial points.
- Wrong: breaks a safety or quality rule, triggers a quality hold and logs a deviation.

## Alarms, Quality Hold & Interlocks
- A control is disabled (interlocked) when line clearance is incomplete, calibration is expired, a lid or door seal interlock is open, or the upstream batch has an unresolved hold.
- Quality hold is triggered by a critical parameter excursion or a wrong decision. The machine cannot resume until the deviation is resolved through the QMS workflow: Monitor, QA, Investigation, SME, QC, Maintenance, CAPA.
- Emergency stop halts the machine immediately. Release it before continuing.

## Learning Modes
- Guided / Practice: shows target ranges, step explanations and the reason an interlock blocked an action.
- Challenge / Exam: the same interlocks apply, but hints and target answers are hidden.
