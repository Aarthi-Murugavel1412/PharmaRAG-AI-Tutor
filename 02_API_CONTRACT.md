# API contract

Base URL (local): `http://localhost:8000`. All endpoints except `/health` need the header `X-API-Key: <key>`.
All bodies are JSON unless stated.

## Error format (every endpoint)
```json
{ "error": { "code": "VALIDATION_ERROR", "message": "machineCode is required" } }
```
| HTTP | code | When |
|---|---|---|
| 400 | `VALIDATION_ERROR` | missing or invalid field |
| 401 | `UNAUTHORIZED` | missing or wrong API key |
| 404 | `NOT_FOUND` | scenario or machine does not exist |
| 503 | `MODEL_UNAVAILABLE` | the local model is not reachable |
| 504 | `MODEL_TIMEOUT` | the model took too long (suggest 60 seconds) |

---

## GET /health
Response `200`:
```json
{ "status": "ok", "model": "llama3.1:8b", "embedding": "nomic-embed-text", "chunks": 112, "scenarios": 3 }
```

---

## POST /api/rag/register-scenario
Called whenever a scenario is created or edited. Safe to call again with the same `id` (it replaces the old one).

Request:
```json
{
  "id": "disp-alarm-02",
  "machineCode": "VM-DISP",
  "title": "HEPA Differential Pressure Loss (Deviation)",
  "difficulty": "INTERMEDIATE",
  "type": "EQUIPMENT_ALARM",
  "description": "During dispensing, HEPA filter differential pressure drops below the 15 Pa threshold, risking airflow containment.",
  "learningObjective": "Identify the magnehelic alarm, pause dispensing, and re-establish the laminar barrier before resuming.",
  "targetParameter": "Alarm trigger: differential pressure below 15 Pa (limit 15 to 35 Pa)",
  "faultCondition": "Airflow velocity fluctuation at step 2",
  "initialState": { "rlafPressurePa": 12, "rlafAlarm": true, "exposedApiOpen": true },
  "ragGuidance": {
    "socraticHints": ["Check the magnehelic gauge reading ...", "Think about the risk to the operator ..."],
    "scientificRationale": "Reverse Laminar Air Flow relies on a differential pressure barrier ...",
    "expectedDecision": "Stop dispensing immediately, seal the containers, escalate to engineering."
  }
}
```
Required: `id`, `machineCode`, `title`, `difficulty`, `type`, `description`. The rest is optional (a scenario may have no
`ragGuidance`; then there is no Chunk B).
`difficulty`: `BEGINNER` | `INTERMEDIATE` | `ADVANCED`.
`type`: `STANDARD_SOP` | `EQUIPMENT_ALARM` | `QUALITY_FAILURE` | `DEVIATION_HANDLING`.

Response `200`:
```json
{ "status": "indexed", "scenarioId": "disp-alarm-02", "chunks": 2, "replaced": false }
```
(`replaced` is `true` when an older version was removed.)

**The two chunks to store** (readable text, not JSON):
```
# Chunk A  metadata: doc_type=scenario, scenario_id=disp-alarm-02, machine_code=VM-DISP, is_solution=false
Scenario [disp-alarm-02] on VM-DISP: HEPA Differential Pressure Loss (Deviation) (INTERMEDIATE, EQUIPMENT_ALARM).
Situation: During dispensing, HEPA filter differential pressure drops below the 15 Pa threshold ...
Learning objective: Identify the magnehelic alarm, pause dispensing ...
Target parameter: Alarm trigger: differential pressure below 15 Pa (limit 15 to 35 Pa) | Fault condition: Airflow velocity fluctuation at step 2.
Initial sensor state: rlafPressurePa = 12, rlafAlarm = true, exposedApiOpen = true.

# Chunk B  metadata: doc_type=scenario, scenario_id=disp-alarm-02, machine_code=VM-DISP, is_solution=true
Scenario [disp-alarm-02] guidance:
Hints: Check the magnehelic gauge reading ...; Think about the risk to the operator ...
Scientific rationale: Reverse Laminar Air Flow relies on a differential pressure barrier ...
Expected action: Stop dispensing immediately, seal the containers, escalate to engineering.
```

## DELETE /api/rag/scenario/{id}
Response `200`: `{ "status": "deleted", "scenarioId": "disp-alarm-02" }`. Unknown id gives `404 NOT_FOUND`.

---

## POST /api/rag/register-machine
Adds or replaces the SOP of one machine, so a new machine needs no redeploy.
Request: `{ "machineCode": "VM-TEST", "markdown": "---\ndoc_type: \"machine\" ...\n---\n# VM-TEST ..." }`
(the markdown must start with the same YAML header as the files in `knowledge_base/machines/`).
Response `200`: `{ "status": "indexed", "machineCode": "VM-TEST", "chunks": 6, "aliases": ["test"] }`

## POST /api/rag/reindex
Rebuilds the whole index from `knowledge_base/`. Response `200`: `{ "status": "ok", "machines": 9, "scenarios": 3, "chunks": 112 }`

---

## POST /api/chat
Request:
```json
{
  "question": "My gauge shows 12 Pa and the alarm is red. Why is that dangerous?",
  "activeMachine": "VM-DISP",
  "activeScenarioId": "disp-alarm-02",
  "mode": "PRACTICE"
}
```
- `question` (required, text, up to 1000 characters).
- `activeMachine` (required, a machine code).
- `activeScenarioId` (optional). If it is not known, ignore it and answer from the machine files.
- `mode` (required): `PRACTICE`, `GUIDED`, `CHALLENGE` or `EXAM`. If the mode is missing or unknown, **treat it as `EXAM`** (the safe choice).

Response `200`:
```json
{
  "answer": "string",
  "sources": [ { "type": "scenario", "id": "disp-alarm-02" }, { "type": "machine", "id": "VM-DISP" } ],
  "machineUsed": "VM-DISP",
  "scenarioUsed": "disp-alarm-02",
  "mode": "PRACTICE"
}
```
`sources` lists only what was actually given to the model. It is empty when nothing relevant was found.

### Sample 1 - Practice mode (hint first)
Question above returns:
```json
{
  "answer": "12 Pa is below the 15 to 35 Pa band, so the air barrier that keeps API dust inside the booth is weakened. Before I tell you the action: what should happen to open containers when containment is lost?",
  "sources": [ { "type": "scenario", "id": "disp-alarm-02" }, { "type": "machine", "id": "VM-DISP" } ],
  "machineUsed": "VM-DISP", "scenarioUsed": "disp-alarm-02", "mode": "PRACTICE"
}
```

### Sample 2 - same question in Exam mode
Only `"mode": "EXAM"` changes:
```json
{
  "answer": "12 Pa is outside the qualified RLAF band, which puts containment at risk. I can't suggest the corrective action in exam mode. Use the readings and your SOP knowledge to decide.",
  "sources": [ { "type": "scenario", "id": "disp-alarm-02" }, { "type": "machine", "id": "VM-DISP" } ],
  "machineUsed": "VM-DISP", "scenarioUsed": "disp-alarm-02", "mode": "EXAM"
}
```
The hints and expected decision were never given to the model in this mode.

### Sample 3 - another machine named
```json
{ "question": "What is the LOD limit in the dryer?", "activeMachine": "VM-DISP", "mode": "PRACTICE" }
```
returns an answer taken from `machine_VM-DRY.md` (LOD at or below 2.0 %) with `"machineUsed": "VM-DRY"`.

### Sample 4 - controls help
```json
{ "question": "Why is my Start button locked?", "activeMachine": "VM-MILL", "mode": "PRACTICE" }
```
returns an answer from the controls guide (line clearance, calibration, interlocks) and, for the mill, mentions that the
screen check must be verified first. `machineUsed` is `VM-MILL`.

### Sample 5 - not in the documents
```json
{ "question": "What is the tablet press turret speed in RPM?", "activeMachine": "VM-DISP", "mode": "PRACTICE" }
```
The router finds "tablet press" and uses `VM-COMP`. If the answer is in that file, answer from it. If it is not, reply:
```json
{ "answer": "That isn't in the SOPs I have for the tablet press.", "sources": [ { "type": "machine", "id": "VM-COMP" } ], "machineUsed": "VM-COMP", "scenarioUsed": null, "mode": "PRACTICE" }
```
Never fill the gap with a guess.
