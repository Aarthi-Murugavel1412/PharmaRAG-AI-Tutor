# JSS Pharma Simulator — Complete Machines, Packing Variants, Compression Presses & QMS Guide (Simple Words)

This guide explains **what each workstation does** and **every control on its screen** for the **Paracetamol 500 mg Tablet (`B-2026-001`)** manufacturing workflow — covering all **10 Manufacturing Machines** (including both compression press models and all 4 packing lines) **plus all 7 QMS Deviation Workstations**. It is written in plain language so students, faculty, and interns can use it directly or feed it into the chatbot knowledge base.

---

## Part 1 — Manufacturing Machines (`VM-DISP` to `VM-MON`)

### Production Flow at a Glance

1. **`VM-DISP`** — Weigh & sift raw powders (keep Magnesium Stearate separate!)
2. **`VM-GRAN`** — Mix dry powders, spray liquid binder, and form wet granules
3. **`VM-DRY`** — Dry wet granules with warm air until moisture passes check
4. **`VM-MILL`** — Crush & size dried granules to uniform particle size
5. **`VM-BLEND`** — Blend granules first, then mix in Magnesium Stearate lubricant
6. **`VM-COMP`** — Compress powder blend into 650 mg core tablets (`RTP-01` Single Rotary or `DRTP-01` Double Rotary)
7. **`VM-COAT`** — Spray protective film coating onto core tablets
8. **`VM-INSP`** — Inspect tablets with cameras and remove defective ones
9. **`VM-PACK`** — Pack finished product using 1 of 4 selectable lines (`BLP-01` Blister, `AAP-01` Alu-Alu, `SCT-01` Sachet, `BTP-01` Bottle)
10. **`VM-MON`** — Watch all 9 machines, cleanroom sensors, alarms, and reports from one control room

### Common Screen Features (Shared Across Machines)
- **Top Bar:** Simulation speed selector (`1x`, `2x`, `5x`, `10x`, `20x`), Tutorial Coach guide, Evidence/Batch Drawer, and Return/Reset buttons.
- **Safety Locks (Interlocks):** Controls stay disabled until the previous safety step passes (for example, closing a lid, inflating a seal, or passing a test piece).
- **Emergency Stop / Stop / Pause:** Halts machine motion safely if something goes out of limit.
- **QA Hold:** If a critical safety step or quality test fails, batch transfer is blocked until resolved in QMS.

---

## 1. `VM-DISP` — Dispensing Booth (RLAF) & Vibro Sifter

### What It Does
Stage 1 is where raw materials (**Paracetamol API, MCC, PVP K-30, SSG, and Magnesium Stearate**) are weighed accurately inside a Reverse Laminar Air Flow (RLAF) dust-containment booth and sifted before granulation.

### Key Target Numbers
- **RLAF Air Pressure (ΔP):** `15–35 Pa` (qualified band `20–35 Pa`)
- **Cleanroom Temp / Humidity:** `20.0–24.0 °C`, `40–55% RH`
- **Magnesium Stearate Rule:** Weigh, seal, and **hold separately** until Stage 5 (`VM-BLEND`). Never send it to granulation.

### Screen Controls
- **Airflow Toggle (RLAF):** Turns on the booth's downward laminar airflow containment.
- **Magnehelic ΔP Gauge:** Shows booth air pressure (`15–35 Pa` safe range).
- **Work Light & UV Clean Toggles:** Turns booth lighting on and runs UV sanitization before/after work.
- **Material Checklist:** Lets you pick which raw ingredient you are weighing next.
- **`TARE ▸ ZERO` Button:** Resets the scale to `0.00` with the empty bag/container on it before adding powder.
- **Dispense Material (Press & Hold Drum):** Scoops powder from the raw drum onto the scale.
- **Return Powder (Hold Bag):** Scoops excess powder back out if you over-weighed.
- **Unit Selector (`KG / G`):** Switches balance display between kilograms and grams.
- **Calibration Button:** Runs the `10 kg` standard test weight check on the balance.
- **Print Slip Button:** Prints the weight verification slip for the container.
- **Seal Bag ▸ Add to Batch Button:** Seals and labels the weighed ingredient bag.
- **BATCH COMPLETE / Transfer to Granulation Button:** Releases the approved base ingredients to Stage 2 (`VM-GRAN`).

---

## 2. `VM-GRAN` — Rapid Mixer Granulator (RMG)

### What It Does
Stage 2 mixes the dry base powders together (`5:00 min`), sprays liquid **Povidone (PVP)** binder onto the moving bed, and kneads everything (`3:30 min`) with a high-speed chopper blade to turn fine powder into damp, uniform granules, then sifts them wet.

### Key Target Numbers
- **Impeller Speed:** `250 RPM` (slow/fast modes) | **Chopper Speed:** `1,500 RPM`
- **Binder Spray Rate:** `250 g/min` (approved `220–280 g/min`)
- **Wet Massing Endpoint Current / Power:** `20.0 A` (`18.0–22.0 A` window) / `2.8–3.2 kW`
- **Sifter Screen:** `#20 mesh / 850 µm`

### Screen Controls
- **Material Pouches (Left Rack):** Click each dispensed bag to charge powders into the granulator bowl *(never charge Magnesium Stearate here)*.
- **Bowl Lid `LOCKED` Button:** Pneumatically clamps and seals the vessel lid *(drives will not start until locked)*.
- **Impeller Buttons (`SLOW` / `FAST` / `STOP`):** Starts main mixing blade (`5:00 min` dry mix, `SLOW` required for safe discharge).
- **Chopper Buttons (`SLOW` / `FAST` / `STOP`):** Turns on side chopper blades to break wet lumps during wet massing.
- **Binder Pump `▶ START` / `STOP`:** Sprays liquid binder onto the powder bed *(locked unless impeller is running)*.
- **Discharge Valve (`OPEN` / `CLOSE`):** Releases wet granules out of the bowl *(only opens when impeller is on `SLOW`)*.
- **Sifter Vibration (`ON` / `OFF`) & Screen Size Dropdown:** Runs the inline wet Vibro Sifter (`#20 / 850 µm`) to trap oversized lumps.
- **COMPLETE GRANULATION & SEND TO DRYING Button:** Locks the valve and sends sifted wet granules to Stage 3 (`VM-DRY`).

---

## 3. `VM-DRY` — Fluid Bed Dryer (FBD)

### What It Does
Stage 3 blows heated filtered air upward through the wet granules so they float ("fluidize") and dry evenly. After drying, a moisture sample (**LOD**) is tested and the batch is cooled before unloading.

### Key Target Numbers
- **Bowl Seal Pressure:** `≥ 0.30 bar` minimum (target `0.40–0.50 bar`)
- **Blower Airflow:** `450 CFM` (level 4/5) | **Inlet Air Temp:** `60.0 °C`
- **Drying Timer:** `35:00 min` (starts once inlet reaches `50.0 °C`)
- **Moisture Limit (LOD):** `≤ 2.0%` (target `1.8%`) | **Safe Unload Temp:** `≤ 35.0 °C`

### Screen Controls
- **Wet Granule Trolley (Click to Load):** Transfers wet granules into the FBD product bowl *(seal must stay deflated while loading)*.
- **Bowl Seal `INFLATE` / `DEFLATE` Buttons:** Inflates the rubber gasket to seal the bowl airtight against the dryer chamber before startup, and deflates it for unloading.
- **Blower Speed `−` / `+` Buttons:** Steps fluidisation airflow up or down (`CFM` bar graph).
- **Heater `ON` / `OFF` Button:** Turns on electric air heating coils *(interlocked — trips off automatically if airflow drops below `50 CFM`)*.
- **Halogen Moisture Analyzer:** Pulls a sample to test **LOD %** (`≤ 2.0%` = PASS; if FAIL, drying extends by `5 min`).
- **COOLING MODE Button:** Shuts off heat and blows room-temperature air (`25.0 °C`) until granules cool to `≤ 35.0 °C`.
- **Send Dried Granules to Milling Button:** Releases the cooled dried drum (`~66.20 kg`) to Stage 4 (`VM-MILL`).

---

## 4. `VM-MILL` — Milling & Particle Sizing (Multi-Mill / Co-Mill)

### What It Does
Stage 4 passes dried granules through spinning blades and a perforated metal screen to break apart large chunks so all granules are the same size before blending and tablet compression.

### Key Target Numbers
- **Screen Size:** `1.0 mm` (`#18 mesh`) | **Blade Mode:** `IMPACT` (flat edge)
- **Rotor Speed:** `1,500 RPM` (level 4/5; approved `1,200–1,500 RPM`)
- **Motor Overload Trip:** `> 8.0 A` (normal load `~6.4 A`)
- **Particle Size Acceptance (`D50`):** `300–500 µm` (target `~420 µm`)

### Screen Controls
- **`SCREEN CHECK` Button:** Verifies the `1.0 mm` screen is intact and correctly fitted *(must run with rotor stopped; rotor stays locked until verified)*.
- **`BLADE MODE` Buttons (`KNIFE` / `IMPACT`):** Chooses flat (`IMPACT`) vs. sharp (`KNIFE`) blade edge *(can only be switched at standstill)*.
- **`ROTOR SPEED` `−` / `+` Buttons:** Starts and adjusts mill rotor speed (`RPM`).
- **`FEED GATE` `OPEN` / `CLOSED` Buttons:** Controls granule flow from the hopper into the mill *(locked until rotor is spinning; must be closed before stopping rotor)*.
- **Sieve Size Analyzer:** Samples output granules and measures `D50` particle size (`PASS` / `FAIL`).
- **Send Milled Granules to Blending Button:** Transfers milled granules (`~65.80 kg`) to Stage 5 (`VM-BLEND`).

---

## 5. `VM-BLEND` — Octagonal Blender & Lubrication

### What It Does
Stage 5 tumbles the milled granules first (`15:00 min`) so the drug is spread evenly, then adds the segregated **Magnesium Stearate (`1.00 kg`)** for a short `3:00 min` final lubrication mix. *(Adding Magnesium Stearate too early ruins tablet strength and dissolution!)*

### Key Target Numbers
- **Blender Speed:** `12 RPM`
- **Pre-Blend Time:** `15:00 min` | **Lubrication Mix Time:** `03:00 min`
- **Blend Uniformity (RSD):** `≤ 2.0%` (typical `1.2%`)

### Screen Controls
- **`INCH / JOG −` and `JOG +` Buttons:** Slowly turns the blender shell to align it at the **`HOME` (`0°`)** position for loading or unloading.
- **Milled Granules Drum (Click to Charge):** Vacuum-transfers milled granules (`65.80 kg`) into the blender *(only at `HOME`)*.
- **`PRE-BLEND` `START` / `STOP` Buttons:** Rotates the blender at `12 RPM` for the `15:00 min` pre-blend *(safety guard locks while spinning)*.
- **Magnesium Stearate Bag (Click to Charge):** Adds `1.00 kg` lubricant *(only valid after pre-blend finishes!)*.
- **`ADD LUBRICANT & MIX` `START` / `STOP` Buttons:** Mixes the lubricant for `03:00 min` and stops automatically.
- **QC – Blend Uniformity Panel:** Takes thief samples from top, middle, and bottom and displays `RSD %`.
- **`BUTTERFLY VALVE` `OPEN` / `CLOSE` Buttons:** Unloads the finished lubricated blend (`~66.70 kg`) into the output drum.
- **SEND LUBRICATED BLEND TO COMPRESSION Button:** Releases the batch to Stage 6 (`VM-COMP`).

---

## 6. `VM-COMP` — Rotary Tablet Press + De-Duster & Metal Detector (`RTP-01` & `DRTP-01`)

### What It Does
Stage 6 presses the lubricated blend into Paracetamol 500 mg core tablets using upper and lower punches, brushes off loose surface dust through a spiral de-duster, and checks every tablet through a metal detector. Out-of-weight tablets are automatically kicked into a reject bin.

### Two Compression Machines You Can Select
Both models share the same HMI layout and controls; you select the machine before starting:
1. **`RTP-01` — Single Rotary Tablet Press:**
   - **1 compression station per turn**, single force feeder, **`45 RPM`** turret speed, **`~95,000 tablets/hr`**, `240 sec` run duration.
2. **`DRTP-01` — Double Rotary Tablet Press:**
   - **2 compression stations per turn (Die Tables A and B)** with **dual force feeders**, **`45 RPM`** turret speed, **double output rate (`~190,000 tablets/hr`)**, half the run time (`120 sec`).

### Key Target Numbers (Both Models)
- **Tablet Weight Target:** `650 mg` (in-process limit `630–670 mg`)
- **Hardness:** `10–14 kp` (target `12.4 kp` at `~18.5 kN` main force) | **Thickness:** `5.0–5.4 mm`
- **Start-up Waste:** First `0.30 kg` of start-up tablets go automatically to the reject bin.

### Screen Controls
- **Press Model Switcher (`RTP-01` Single Rotary / `DRTP-01` Double Rotary):** Selects single vs. double rotary press before starting.
- **Metal Detector `RUN TEST` Button:** Passes certified metal test pieces through to verify automatic rejection (`PASS` required before starting press and after any Emergency Stop).
- **`FILL DEPTH / WEIGHT` `−` / `+` Buttons:** Adjusts how much powder enters each die (controls tablet weight in `mg`).
- **`MAIN FORCE / HARDNESS` `−` / `+` Buttons:** Adjusts punch compression force (controls tablet hardness in `kp` and thickness in `mm`).
- **`FORCE FEEDER` (or `FORCE FEEDERS` on `DRTP-01`) `ON` / `OFF` Button:** Starts powder feeding and rotary compression.
- **IPQC Bar & Force Trend Chart:** Live weight/hardness/thickness pass/fail status; if a reading goes red, stop/adjust `−` / `+` to fix it.
- **SEND CORE TABLETS TO COATING Button:** Reconciles output (`~65.50 kg` core tablets + rejects) and sends batch to Stage 7 (`VM-COAT`).

---

## 7. `VM-COAT` — Automatic Perforated Coating Pan

### What It Does
Stage 7 tumbles core tablets inside a perforated drum (`AC-01`), warms them up (**Preheat**), sprays a thin blue polymer film onto them (**Spray**), dries off the moisture (**Dry**), and cools them down (**Cool**) before discharge.

### Key Target Numbers
- **Pan Speed:** `3–5 RPM` for loading/unloading; `8 RPM` during coating
- **Preheat Gate:** Exhaust temp `≥ 40.0 °C` before Spray unlocks
- **Atomizing Air:** `≥ 2.0 bar` (target `2.2 bar`) | **Spray Rate:** `120 g/min`
- **Target Weight Gain:** `+2.9%` (acceptable `+2.7%` to `+3.1%`)
- **Drying Gate:** `5 min` dry until exhaust `≥ 55.0 °C` | **Unload Temp:** `≤ 35.0 °C`

### Screen Controls
- **Core Tablet Drum (Click to Load):** Charges `65.50 kg` of core tablets into the pan *(chute gate must be closed)*.
- **Pan Speed `−` / `+` Buttons:** Sets rotation speed (`3–5 RPM` required for safe unloading).
- **Phase Buttons (`PREHEAT`, `SPRAY`, `DRY`, `COOL`):** Moves the coater through the 4 required stages in strict order *(interlocks prevent spraying cold tablets)*.
- **`SPRAY PUMP` `ON` / `OFF` Buttons:** Starts/stops polymer spray through the 3 nozzles *(locked until exhaust `≥ 40.0 °C` and atomizing air `≥ 2.0 bar`)*.
- **`DISCHARGE CHUTE` `OPEN` / `CLOSE` Buttons:** Opens the chute to empty coated tablets into the output drum (`~67.40 kg`) *(only opens when cool `≤ 35.0 °C` and speed is `3–5 RPM`)*.
- **SEND COATED TABLETS TO INSPECTION Button:** Checks final IPQC (weight gain + smooth appearance) and hands off to Stage 8 (`VM-INSP`).

---

## 8. `VM-INSP` — Optical Vision & Roller Inspection

### What It Does
Stage 8 rolls coated tablets across spinning rollers under **3 high-speed strobe cameras**. Cameras spot chipped, cracked, or stained tablets and blow them into a reject bin with compressed air. Operators can also zoom in (`Top View`) to double-check borderline tablets manually.

### Key Target Numbers
- **Roller Speed:** `50–60 RPM` (up to `120,000 tablets/hr` rating)
- **Camera Challenge Test:** Must detect & eject `10/10` seeded defect tablets (`PASS`)
- **Batch Mass Balance:** `66.90 kg` accepted + `0.50 kg` rejected = `67.40 kg`

### Screen Controls
- **`Calibrate camera` Button:** Sweeps optical laser calibration across all 3 cameras before starting.
- **Speed Stepper `[−]` `[+]` Buttons:** Sets roller rotation speed (`50–60 RPM` ideal window).
- **`Start inspection` Button (`Space` key):** Starts the roller lanes and overhead camera strobes.
- **`Run test (sample)` Button:** Feeds `10` known defective tablets to prove the air rejector catches `10/10`.
- **`Top view (T)` Tab (`T` key):** Switches camera view directly above the rollers; click any tablet to freeze it under a `×3` magnifier.
- **`Accept` (`A` key) & `Reject` (`R` key) Buttons:** Manually approves false-alarm good tablets or ejects confirmed bad tablets.
- **Send to Packaging Button:** Reconciles good vs. rejected weight and transfers approved tablets to Stage 9 (`VM-PACK`).

---

## 9. `VM-PACK` — Automatic Packaging & Cartoning (4 Selectable Lines)

### What It Does
Stage 9 puts finished doses into primary packs, checks fill/seal/print quality automatically, rejects defective packs, and cartons finished units for release to `VM-MON`. Using the **Machine Selector** on screen *(before starting or after resetting a batch)*, you can switch between **4 packing lines**:

### The 4 Packing Line Types

#### A. `BLP-01` — PVC Blister Packing & Cartoning Line *(Default)*
- **How it works:** Heats PVC film to form pockets (`135 °C`), fills `10` tablets/blister, heat-seals aluminum lidding foil, prints batch/expiry via OCR, tests blister leaks in a dye bath, and packs cartons.
- **Key targets:** `180 blisters/min` | Sealing Temp **`175 °C`** (`170–180 °C`) | Vacuum Dye Leak Test (`-0.8 bar` for `5 min`, `PASS` required) | First `500` tablets (`50` blisters) start-up waste | Output: **`9,850` cartons** (`98,500` tablets).
- **Controls:** `FILL & OCR CAMERAS` `CALIBRATE`, `SEALING TEMP` `−`/`+`, `WEB FEED` `START`/`STOP`, `RUN VACUUM LEAK TEST`, Emergency Stop, `COMPLETE BATCH & VIEW MONITORING`.

#### B. `AAP-01` — Alu-Alu Cold-Forming Packing & Cartoning Line
- **How it works:** Cold-forms opaque `60 µm` aluminum pockets using pneumatic pressure (no forming heat), fills `10` tablets/pack, heat-seals `20 µm` lidding foil, punches, prints, check-weighs, and cartons.
- **Key targets:** `150 packs/min` | Sealing Temp **`180 °C`** (`175–185 °C`, seal strength `≥ 7.0 N`) | Forming Pressure **`0.35 MPa`** (`0.30–0.40 MPa`) | First `500` tablets (`50` packs) start-up waste | Output: **`9,850` cartons** (`98,500` tablets).
- **Controls:** `FILL & VISION INSPECTION` `CALIBRATE`, `SEALING TEMP` `−`/`+`, `FORMING PRESSURE` `−`/`+`, `WEB FEED` `START`/`STOP`, IPQC & Check-Weigher, `COMPLETE BATCH & VIEW MONITORING`.

#### C. `SCT-01` — Sachet Packing & Cartoning Line *(Powder / Granules)*
- **How it works:** Unwinds film around a forming funnel, auger-doses **`5.00 g`** of powder/granules per `60 × 80 mm` pouch, heat-seals, cuts, prints, check-weighs, and packs `20` sachets/carton.
- **Key targets:** `300 sachets/min` | Sealing Temp **`170 °C`** (`165–175 °C`, seal strength `≥ 6.0 N`) | Fill Weight **`5.00 g`** (`4.75–5.25 g`, `±5%`) | First `100` sachets start-up waste | Output: **`659` cartons** (`13,180` good sachets).
- **Controls:** `FILL & SEAL CAMERAS` `CALIBRATE`, `SEALING TEMP` `−`/`+`, `FILL WEIGHT` `−`/`+`, `WEB FEED` `START`/`STOP`, IPQC & Check-Weigher, `COMPLETE BATCH & VIEW MONITORING`.

#### D. `BTP-01` — Bottle Packing & Cartoning Line *(Counting & Capping)*
- **How it works:** Unscrambles plastic bottles, electronically counts `10` tablets per bottle, caps them to set torque, induction-seals the liner, wraps labels, checks weight/metal, and packs 1 bottle per carton.
- **Key targets:** `200 bottles/min` (validated `160–220/min`) | Capping Torque **`1.20 N·cm`** (`0.80–1.50 N·cm`) | First `500` tablets (`50` bottles) start-up waste | Output: **`9,850` cartons** (`98,500` tablets).
- **Controls:** `METAL DETECTOR` `RUN TEST`, `FILLING COUNT` `−`/`+`, `CAPPING TORQUE` `−`/`+`, `WEB FEED` `START`/`STOP`, IPQC & Check-Weigher, `COMPLETE BATCH & VIEW MONITORING`.

---

## 10. `VM-MON` — Supervisory SCADA / MES Control Center

### What It Does
`VM-MON` does **not** process tablets itself — it is the plant control room watching all 9 stages (`VM-DISP` through `VM-PACK`) at once. Supervisors track plant performance (**OEE**), cleanroom air conditions (**EMS**), live alarms, and export shift reports.

### Key Target Numbers
- **Machines Online:** `9/9` | **Benchmark OEE:** `> 85%` (nominal `~91.4–91.8%`)
- **Cleanroom EMS (ISO Class 7 / 8):** Temp `21.5 °C`, RH `45%`, Room ΔP `12.5 Pa` (`10–20 Pa` positive)

### Screen Controls
- **View Switcher (`Grid View` / `Process Flow`):** Toggles between a `3×3` summary grid of all 9 machines and an animated end-to-end production flow diagram.
- **Machine Cards (Click to Drill Down):** Inspects sensor sparkline graphs, speed/temp limits, and opens any workstation directly.
- **EMS Environmental Monitoring Panel:** Displays live cleanroom temperature, humidity, differential pressure, and particle counts.
- **SCADA Alerts & Alarms Panel:** Lists Critical / Warning / Info alerts with acknowledgement controls.
- **Batch Progress & Mass Balance Bar:** Tracks progress toward finished cartons (`10,000` / `9,850` target) and overall yield.
- **`Settings` → `Simulate Dryer Excursion`:** Stress-test button that spikes dryer temperature (`> 62.5 °C`) so students can practice handling a live alarm.
- **`Reports` Panel:** Exports telemetry snapshots, chronological alarm logs, and shift compliance reports as CSV/printouts.

---

## Part 2 — QMS Deviation Workstations (`QMS-MON` to `QMS-CAPA`)

When a parameter goes out of limit or a student picks a `WRONG` safety choice, the simulator triggers a **Quality Hold** and routes the problem through **7 sequential QMS roles** *(default training case: `DEV-2026-014`)* before manufacturing can resume.

### Shared QMS Screen Controls
- **Mode Toggle (`GUIDED` / `CHALLENGE` or `EXAM`):** Shows feedback/explanations in Guided mode; hides answers in Exam/Challenge mode.
- **Stage Stepper Bar (`QMS-MON` → `QMS-CAPA`):** Shows which stages are locked, active, or completed.
- **Submit & Route Next / E-Signature Row:** Signs off your decisions electronically and unlocks the next QMS stage *(or shows a Lock Notice if the earlier stage isn't finished yet)*.

---

### 1. `QMS-MON` — Detection, Snapshot & Containment
- **What it does:** Spots the alarm first, takes an electronic snapshot of live SCADA evidence, stops the faulty machine, and isolates affected drums so bad tablets don't move forward.
- **Screen controls:**
  - **Capture Evidence Snapshot Button:** Freezes live machine telemetry/trends as proof.
  - **Containment Toggles:** Halt machine, quarantine suspect drum/lot, and lock downstream transfer.
  - **Dropdown Selectors:** Identify *what triggered the alarm* and *what type of deviation* occurred.

### 2. `QMS-QA` — QA Triage & Quality Hold
- **What it does:** Quality Assurance grades how serious the problem is, decides which drums must be held, checks initial review items, and routes the case to specialists.
- **Screen controls:**
  - **Severity Choice Cards (`MINOR` / `MAJOR` / `CRITICAL`):** Classifies batch/patient risk level.
  - **Drum Disposition Segmented Controls:** Places individual drums on Hold / Conditional Hold / Release.
  - **Review Confirm Rows & Specialist Routing Toggles:** Checks off QA review steps and enables routing to Investigation/QC/Maintenance.
  - **Electronic Signature Row:** Signs QA triage approval.

### 3. `QMS-INV` — Root Cause Investigation (`6M` & `5-Whys`)
- **What it does:** Investigates *why* the failure happened using structured pharma root-cause analysis tools instead of guessing.
- **Screen controls:**
  - **Evidence Checklist Confirm Rows:** Reviews logs, calibration records, and batch history.
  - **Interactive `6M` Fishbone Diagram:** Labels each category (*Man, Machine, Material, Method, Measurement, Milieu*) as `RULED OUT`, `POSSIBLE`, or `PROBABLE`.
  - **`5-Whys` Step-by-Step Chain Dropdowns:** Unlocks Why 2 → Why 5 sequentially based on evidence.
  - **Root Cause Conclusion Box:** Selects the final confirmed root cause.

### 4. `QMS-SME` — Engineering Plausibility & Material Disposition
- **What it does:** Subject Matter Expert checks whether the `5-Whys` root cause makes engineering sense, judges product risk, and sends testing/repair instructions to QC and Maintenance.
- **Screen controls:**
  - **Machine Photo / Trend Callouts & Causal Flow Viewer:** Visualizes equipment mechanics and excursion trends.
  - **Plausibility & Downstream Quality Risk Selectors:** Evaluates dissolution, strength, and physics plausibility.
  - **Drum Disposition Controls & Validation Confirm Row:** Recommends Rework / Hold / Release per drum.
  - **QC & Maintenance Directive Toggles:** Dispatches testing and repair tasks onward.

### 5. `QMS-QC` — Confirmatory Lab Testing
- **What it does:** Quality Control runs simulated lab tests on sampled tablets from the held drums and decides whether the material passes or fails specifications.
- **Screen controls:**
  - **Calibration Confirm Check & Lab Instrument `RUN TEST` Buttons:** Runs simulated lab instruments and populates Pass/Fail sample tables.
  - **Drum Verdict Segmented Controls & Batch Impact Selector:** Marks each drum `PASS`/`FAIL` and assesses overall batch impact.
  - **QC Checklist Confirm Rows:** Signs off sampling and lab review checks.

### 6. `QMS-MNT` — LOTO, Repair & Post-Repair Verification
- **What it does:** Maintenance safely locks out power/air (**LOTO — Lockout/Tagout**), fixes the faulty mechanical part, verifies machine readings, and clears the equipment back to safe operation.
- **Screen controls:**
  - **Energy Isolation / `LOTO` Padlock Controls (`ELECTRICAL`, `PNEUMATIC`, `MECHANICAL`):** Must lock out zero-energy sources before selecting repairs.
  - **Before/After Part Visual + Repair Choice Selector:** Chooses the proper mechanical repair.
  - **Post-Repair Check `RUN TEST` Cards & Clear `LOTO` Button:** Verifies restored readings, removes padlocks, and selects final equipment release.

### 7. `QMS-CAPA` — CAPA Plan & Final Batch Closure
- **What it does:** Verifies every previous fix worked, defines how to prevent the failure from happening again (**CAPA**), reviews the audit trail, and gives final QA sign-off to lift the Quality Hold.
- **Screen controls:**
  - **Action Verification Confirm Rows:** Confirms QA, Investigation, SME, QC, and Maintenance steps are all complete.
  - **CAPA Effectiveness Criteria Selector:** Sets follow-up monitoring rules (e.g., verify next batches stay within limits).
  - **Final Drum Disposition Segmented Controls & Audit Checklist:** Decides final fate of held drums and checks ALCOA+ audit completeness.
  - **Final QA Electronic Signature Row:** Closes the deviation and unlocks the held manufacturing machine.
