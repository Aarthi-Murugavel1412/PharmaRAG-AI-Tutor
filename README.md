# JSS Pharma Simulator AI Tutor Service

This is a separate FastAPI service for the JSS Pharma Simulator. It provides machine and scenario retrieval, local Qwen answers, and a browser tutor. The simulator and source documents remain unchanged.

## Current project setup

- Host Python environment: Python 3.12.10 in the existing environment at ../jss-pharma-rag-demo/venv. No second host virtual environment was created.
- Existing ChromaDB: ../jss-pharma-rag-demo/chroma_db, persistent collection `pharma_sop`. This workspace retains its 7 original records, 46 indexed SOP chunks, and the registered scenario chunks. Compose mounts this directory; it does not create a replacement.
- Ollama models already on disk: qwen2.5:3b (3.1B parameters, Q4_K_M) and nomic-embed-text:latest (137M parameters, F16, 768 dimensions). Compose connects to the existing Ollama service; it does not pull models or create another model store.
- FastAPI and pypdf were missing from the existing Python 3.12 environment and have now been added. The other listed packages were already present.
- The nine machine SOPs are drafts. Source documents are read without edits.
- Machine SOP chunks use the existing local Nomic BERT tokenizer and Ollama embeddings; reindexing writes to the existing `pharma_sop` collection and preserves its existing records.
- Scenario registration uses the same collection and embedding model. The service persists full registered scenario JSON in `data/registered_scenarios.json` so registrations survive an API restart.
- Machine registrations are persisted in `data/registered_machines.json`. They override matching source machines for retrieval while the source files remain unchanged.

The supplied source pack is in knowledge_base/. The machine and QMS overview and screenshots are in machine and qms guide/.

## First-time setup in PowerShell

From the workspace root:

~~~powershell
Set-Location C:\projects\unistrix\intern-rag-pack
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
~~~

The local .env uses the already-running host Ollama endpoint. Docker Compose connects to that same Ollama service through host.docker.internal:11434.

This Windows installation uses Avast HTTPS inspection. The Docker build trusts the root certificate already installed in the Windows user trust store so pip can verify PyPI's certificate. The local certs/host-proxy-ca.crt file is excluded from Git. If you create a fresh checkout on this machine, export the same trusted root before building:

~~~powershell
$ca = Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Subject -match 'Avast Web/Mail Shield Root' } | Select-Object -First 1
$pem = "-----BEGIN CERTIFICATE-----" + [Environment]::NewLine + [Convert]::ToBase64String($ca.RawData,[Base64FormattingOptions]::InsertLineBreaks) + [Environment]::NewLine + "-----END CERTIFICATE-----" + [Environment]::NewLine
[System.IO.File]::WriteAllText('certs\host-proxy-ca.crt',$pem,[System.Text.Encoding]::ASCII)
~~~

Reuse the existing Python 3.12 environment to install only missing requirements:

~~~powershell
..\jss-pharma-rag-demo\venv\Scripts\python.exe -m pip install -r requirements.txt
~~~

## Start FastAPI locally

Make sure the installed Ollama app/server is running, then start FastAPI from this directory:

~~~powershell
..\jss-pharma-rag-demo\venv\Scripts\python.exe -m uvicorn service.main:app --host 127.0.0.1 --port 8000
~~~

In another PowerShell window:

~~~powershell
curl.exe --noproxy "*" http://127.0.0.1:8000/health
curl.exe --noproxy "*" http://127.0.0.1:8000/health/ollama
..\jss-pharma-rag-demo\venv\Scripts\python.exe scripts\verify_ollama.py
~~~

GET /health returns exactly {"status":"ok"}. The Ollama health route checks API connectivity and lists available models. The verification script sends one short Qwen prompt and embeds one sample sentence with Nomic; it never downloads models.

## Run the browser tutor

The UI is served by FastAPI at **http://127.0.0.1:8000/**. It uses the existing
ChromaDB directory and the models named in `.env`. There is no separate frontend
build or server.

If Ollama is not already running at the URL in `.env`, start the installed
server in a separate PowerShell window. The current configuration uses port
11434.

~~~powershell
$env:OLLAMA_HOST = '127.0.0.1:11434'
$env:OLLAMA_NUM_PARALLEL = '1'
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" serve
~~~

Leave that window open. In a second PowerShell window, start the tutor.

~~~powershell
Set-Location C:\projects\unistrix\intern-rag-pack
$python = '..\jss-pharma-rag-demo\venv\Scripts\python.exe'
& $python scripts\verify_ollama.py
& $python -m uvicorn service.main:app --host 127.0.0.1 --port 8000
~~~

Open the URL above. Select a machine, choose an optional registered scenario,
and enter a question. Enter sends the question and Shift+Enter adds a line.
Expand **Sources and retrieval details** under the answer to see the sections
used. A machine named in the question takes priority over the selection.
Click the connection indicator to check the service and Ollama again.

The current index includes four general-control sections. To refresh those
sections in the existing collection, run the following command. Repeating it
upserts the same IDs.

~~~powershell
& $python scripts\index_general_controls.py
~~~

### Chat API

~~~powershell
$body = @{
  question = 'What is the LOD limit in the dryer?'
  activeMachine = 'VM-DISP'
  mode = 'PRACTICE'
} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/chat -ContentType 'application/json' -Body $body
~~~

The response includes `answer`, `machineUsed`, `scenarioUsed`, `sources`,
`retrievalDetails`, `insufficientInformation`, `answerStyle`, and `elapsedSeconds`.
The tutor can use a cited source hint or fact when a generated answer omits a
required pre-start check or gives an inconsistent scenario comparison.
The UI labels these answers as source hints or source facts.
Set `activeScenarioId` to a registered scenario ID to include its context.
`GET /api/tutor/options` lists available machines and scenarios.
Unknown scenario IDs are ignored. Practice and Guided modes are available.
Exam and Challenge modes and their documented restrictions are unavailable.

### Functional checks

With Ollama and the tutor running, use a third PowerShell window.

~~~powershell
Set-Location C:\projects\unistrix\intern-rag-pack
$python = '..\jss-pharma-rag-demo\venv\Scripts\python.exe'
& $python scripts\check_tutor.py
& $python scripts\check_tutor.py --case A2 --case B1
& $python -m unittest discover -s tests -v
& $python scripts\check_scenario_lifecycle.py
& $python scripts\search_knowledge_base.py --query 'dryer heater airflow fault' --record-type scenario_chunk --chunk-type safe_context --top-k 2
& $python scripts\search_knowledge_base.py --query 'dryer heater airflow fault' --record-type scenario_chunk --chunk-type solution --top-k 2
~~~

The full chat check makes several local model requests and can take minutes
on an 8 GB laptop. It prints the actual answers, source sections, and timings.
The lifecycle check creates a uniquely named temporary scenario, updates it,
then removes only that test scenario.
It also checks invalid questions and unknown machines. To compare existing
records before and after an indexing operation, save and compare fingerprints.
The comparison permits new records and reports changed or missing prior ones.

~~~powershell
& $python scripts\check_tutor.py --snapshot data\tutor-records-before.json
& $python scripts\index_general_controls.py
& $python scripts\check_tutor.py --compare data\tutor-records-before.json
~~~

If Ollama cannot be reached, check that its server is running at
`OLLAMA_BASE_URL` in `.env` and that the configured models appear in
`/health/ollama`. The tutor reports model connection and timeout errors
without generating placeholder answers.

### Local verification results

- The routing and chat checks passed after targeted reruns for the mill
  pre-start guidance and scenario threshold comparison. The initial full run
  exposed those two answer-quality issues.
- The temporary scenario registration, update, deletion, and immediate
  retrieval checks passed. Registration took 3.22 seconds on the test host.
- Restarting FastAPI retained the three registered scenarios. The 59 original
  Chroma records retained their document, metadata, and embedding fingerprints.
  Four general-control records were added, for a total of 63.
- The browser displayed answers, source details, scenario selection, and a
  readable service-unavailable error. Ten unit tests and Python and JavaScript
  syntax checks passed.
- Responses took roughly 18–83 seconds in the broader run. The 15-second
  target was not met. The test host reported an AMD Ryzen 3 7320U, 8 logical
  processors, and about 7.8 GB of physical memory. Ollama reported CPU inference.
- Exam and Challenge checks were not run because those modes are unavailable.
  The timeout response was checked with a unit test using a simulated timeout.

## Start with Docker Compose

Docker Compose starts FastAPI and connects it to the already-installed Windows Ollama service through host.docker.internal:11434. This reuses the existing models and avoids a second Ollama service or model store. The existing ChromaDB directory remains the persistent store. Export the installed Nomic tokenizer before starting Compose. The API reads this small file through the existing data mount.

~~~powershell
..\jss-pharma-rag-demo\venv\Scripts\python.exe scripts\chunk_documents.py --export-tokenizer data\nomic_tokenizer.json
docker desktop start
docker info
docker compose config
docker compose up --build -d
docker compose ps
curl.exe --noproxy "*" http://127.0.0.1:8000/health
curl.exe --noproxy "*" http://127.0.0.1:8000/health/ollama
docker compose logs -f
~~~

Stop the API container with docker compose down. To release Docker Desktop's memory for local model inference, stop it with docker desktop stop. The host Ollama service and existing ChromaDB files remain in place.

On this host, Qwen returned an out-of-memory error with Docker Desktop active and passed again after Docker Desktop stopped. Compose startup and its Ollama connectivity check passed. Keep Docker Desktop stopped while testing Qwen on this machine unless more memory is available.

## Load and inspect the knowledge base

Run from this directory:

~~~powershell
..\jss-pharma-rag-demo\venv\Scripts\python.exe scripts\load_knowledge_base.py
~~~

The script discovers machine Markdown, the general controls Markdown, and scenario JSON files; validates YAML metadata and scenario structure; and writes data/knowledge_base_inventory.json. It also records PDF text-extraction coverage, the machine/QMS guide, and screenshot filenames. It does not rewrite the supplied documents, create chunks, generate embeddings, or index data.

## Chunk, index, and search machine SOPs

Run from this directory in PowerShell. Ollama must be running with the configured `nomic-embed-text` model already installed. Chunking reads the tokenizer vocabulary from that local Ollama GGUF; it does not download a tokenizer or model. Only Markdown files under `knowledge_base/machines/` are indexed. YAML front matter is parsed for each file, then the document is split at `##` headings.

~~~powershell
..\jss-pharma-rag-demo\venv\Scripts\python.exe scripts\chunk_documents.py --output data\chunks.jsonl --chunk-tokens 400 --overlap 50
~~~

The default target is 400 tokens, capped at 450, with 50-token overlap. Source sections below 300 tokens remain in their own heading-bounded chunks; an unavoidable short tail can also occur when a long section's exact 50-token overlap leaves fewer than 300 tokens. Chunks are not padded or merged across `##` headings. The optional JSONL output is ignored by Git and can be regenerated at any time.

Reindex the existing collection with an automatic compressed backup before any collection changes:

~~~powershell
..\jss-pharma-rag-demo\venv\Scripts\python.exe scripts\reindex_knowledge_base.py --chunk-tokens 400 --overlap 50
~~~

Backups are written under `data/chroma_backups/` and include every prior record, its metadata, document text, and embedding. SOP chunk IDs are stable; reruns upsert the same records and remove only stale records created by this SOP indexer. The original collection records are retained.

Search the indexed chunks with an exact machine-code filter:

~~~powershell
..\jss-pharma-rag-demo\venv\Scripts\python.exe scripts\search_knowledge_base.py --query "inlet air temperature" --machine-code VM-DRY --top-k 5
~~~

Search embeds the query with the configured Nomic model and returns the nearest SOP chunks, including their source section and metadata. The section `Critical Process Parameters & Operating Limits` should rank first for this check.

## Register and index scenarios

The API validates every scenario before it changes storage. Required fields are `id`, `machineCode`, `title`, `description`, `learningObjective`, `initialState` (object), `faultCondition`, `targetParameter`, and `ragGuidance` with non-empty `socraticHints`, `expectedDecision`, and `scientificRationale`.

Each registered scenario creates two records in `pharma_sop`:

- `safe_context` (`is_solution: false`) contains the title, description, learning objective, initial state, fault condition, and target parameter.
- `solution` (`is_solution: true`) contains the hints, expected decision, and scientific rationale.

The chunk ID is stable per scenario and chunk type. Re-registering an ID upserts those two chunks and removes any stale chunks for that scenario. Deletion removes both the indexed chunks and the entry in `data/registered_scenarios.json`; SOP records and other scenarios remain in the collection.

### Register endpoint

`POST /api/rag/register-scenario` accepts the scenario JSON object used by the files in `knowledge_base/scenarios/`. `source_filename` is optional; for a matching checked-in scenario the service resolves it from the source directory.

~~~powershell
$scenario = Get-Content knowledge_base\scenarios\scenario_disp-alarm-02.json -Raw
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/rag/register-scenario -ContentType 'application/json' -Body $scenario
~~~

First registration returns HTTP 201, for example:

~~~json
{
  "status": "registered",
  "scenarioId": "disp-alarm-02",
  "sourceFilename": "scenario_disp-alarm-02.json",
  "chunkCount": 2,
  "chunkIds": [
    "scenario:4e0c301b655886dd658622c0781d3a28",
    "scenario:b6a4c3353f3324d333e4edc861914543"
  ]
}
~~~

An update returns HTTP 200 with `"status": "updated"` and the same two stable chunk IDs.

### Delete endpoint

`DELETE /api/rag/scenario/{scenario_id}` removes a registered scenario and its Chroma records. For example:

~~~powershell
Invoke-RestMethod -Method Delete -Uri http://127.0.0.1:8000/api/rag/scenario/para-mill-screen-01
~~~

Response:

~~~json
{"status":"deleted","scenarioId":"para-mill-screen-01","deletedChunkCount":2}
~~~

### Scenario search

The search script can filter safe context and solution records separately. Results include `scenario_id`, `chunk_type`, and `is_solution` so callers can apply their own reveal policy.

~~~powershell
..\jss-pharma-rag-demo\venv\Scripts\python.exe scripts\search_knowledge_base.py --query "dryer heater airflow fault" --record-type scenario_chunk --chunk-type safe_context --top-k 5
..\jss-pharma-rag-demo\venv\Scripts\python.exe scripts\search_knowledge_base.py --query "dryer heater airflow fault" --record-type scenario_chunk --chunk-type solution --top-k 5
~~~

### Task 4 lifecycle checks

Run from the project directory with Ollama and FastAPI running. The registration script validates all files before posting any of them:

~~~powershell
..\jss-pharma-rag-demo\venv\Scripts\python.exe scripts\register_scenarios.py
..\jss-pharma-rag-demo\venv\Scripts\python.exe scripts\inspect_scenario_index.py --expected-scenarios 3 --expected-chunks 6
~~~

Update one scenario through the endpoint without editing its source file:

~~~powershell
$scenario = Get-Content knowledge_base\scenarios\scenario_para-dry-heater-02.json -Raw | ConvertFrom-Json -AsHashtable
$scenario.description = "$($scenario.description) [temporary update check]"
$scenario.source_filename = 'scenario_para-dry-heater-02.json'
$updated = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/rag/register-scenario -ContentType 'application/json' -Body ($scenario | ConvertTo-Json -Depth 20)
$updated | ConvertTo-Json -Depth 5
..\jss-pharma-rag-demo\venv\Scripts\python.exe scripts\inspect_scenario_index.py --scenario-id para-dry-heater-02 --expected-chunks 2
~~~

Delete one scenario and check its two chunks are gone:

~~~powershell
Invoke-RestMethod -Method Delete -Uri http://127.0.0.1:8000/api/rag/scenario/para-mill-screen-01
..\jss-pharma-rag-demo\venv\Scripts\python.exe scripts\inspect_scenario_index.py --expected-scenarios 2 --expected-chunks 4
~~~

Restart Uvicorn with the command in “Start FastAPI locally”, then run the same inspection command to confirm the two remaining registrations and four chunks persisted. Re-register the checked-in scenarios to restore the full sample set and original test content:

~~~powershell
..\jss-pharma-rag-demo\venv\Scripts\python.exe scripts\register_scenarios.py
..\jss-pharma-rag-demo\venv\Scripts\python.exe scripts\inspect_scenario_index.py --expected-scenarios 3 --expected-chunks 6
~~~

## Register and reindex machine SOPs

`POST /api/rag/register-machine` accepts a UTF-8 Markdown body with
`Content-Type: text/markdown`, or JSON containing `machineCode` and `markdown`.
The YAML front matter requires `doc_type: machine`, `scope: machine_specific`,
`machine_code`, `machine_name`, and an `aliases` list. The document needs a
title and at least one non-empty, uniquely named `##` section. When supplied,
`machineCode` must match the YAML code.

This example registers a training machine. Use your own machine code
and SOP content for a real registration.

~~~powershell
$python = '..\jss-pharma-rag-demo\venv\Scripts\python.exe'
$md = @'
---
doc_type: machine
scope: machine_specific
machine_code: VM-EXAMPLE
machine_name: Example Widget
aliases: [example widget]
---
# Example Widget

## Operating Limits
The widget target limit is 17 units.
'@
$body = @{ machineCode = 'VM-EXAMPLE'; markdown = $md } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/rag/register-machine -ContentType 'application/json' -Body $body
~~~

For an existing Markdown file, send its contents directly.

~~~powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/rag/register-machine -ContentType 'text/markdown' -InFile .\machine.md
~~~

A successful response includes the machine code, chunk count, aliases, source
filename, and whether an earlier registration was replaced. For the first example
the response has this shape.

~~~json
{
  "status": "indexed",
  "machineCode": "VM-EXAMPLE",
  "chunks": 1,
  "aliases": ["example widget"],
  "sourceFilename": "machines/machine_VM-EXAMPLE.md",
  "replaced": false,
  "removedChunks": 0
}
~~~

Post the same code again to update it. Stable chunk IDs prevent duplicates,
and obsolete chunks for that machine are removed. Validation errors return HTTP
400. Index or Ollama unavailability returns HTTP 503. The browser refreshes
machine and scenario options when the tab regains focus or when **Refresh
context** is selected. New aliases also participate in tutor routing immediately.
Registrations survive restarts through the persistent machine registry.

Search the newly registered machine, then reindex managed sources if needed.
The reindex endpoint backs up the existing collection before writing. It
preserves unrelated records and applies registered machine overrides.

~~~powershell
& $python scripts\search_knowledge_base.py --query 'widget target limit' --machine-code VM-EXAMPLE --top-k 5
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/rag/reindex
~~~

Small filtered searches rank stored embeddings directly. If a separate local
Chroma client cannot read a newly updated vector segment, the search recreates
the filtered document embeddings with the configured Nomic model.

### Task 8 lifecycle checks

With Ollama and the API running, exercise validation, registration, update,
search, reindexing, and preservation of the original records.
The test uses `VM-TEST` and refuses to run if that code already exists.

~~~powershell
& $python scripts\check_machine_lifecycle.py exercise
~~~

Stop the API with Ctrl+C, start it again using the command in “Start FastAPI
locally,” then verify persistence and clean up the test registration.

~~~powershell
& $python scripts\check_machine_lifecycle.py verify
& $python scripts\check_machine_lifecycle.py cleanup
~~~

Run `cleanup` even if verification fails. The test removes only its own
marked registration and chunks. To run the existing checks as well.

~~~powershell
& $python scripts\check_tutor.py
& $python scripts\check_scenario_lifecycle.py
& $python -m unittest discover -s tests -v
~~~

## Current document review

- 9 machine Markdown files, 1 general controls Markdown, and 3 scenario JSON files were found.
- ScheduleM.pdf covers GMP and requirements for pharmaceutical premises, plant, and equipment (76 pages). Good Manufacturing Practices and Inspection is a 413-page WHO quality-assurance compendium volume on GMP and inspection. The 418-page Good Manufacturing Practices for Pharmaceuticals book has selectable text on 402 pages.
- Text is extractable from every page in Schedule M and the WHO compendium. The 418-page book has 16 pages without extractable text; pages with images and all pages without text need visual review or OCR if their content is needed.
- The machine/QMS guide describes machine stages, HMI controls and parameters, a supervisory VM-MON screen, and the seven-role QMS deviation workflow. Its 22 PNG screenshots contain labels and displayed values that are not present in the Markdown text, so visual inspection or OCR is needed for screenshot-specific facts.
- Draft inconsistencies and questions for the company are listed in DOCUMENT_ISSUES.md.

## Scope

The browser tutor supports Practice and Guided modes. Exam and Challenge modes are unavailable. The documented exam restrictions and later tasks remain outside this implementation.

## Knowledge administration and performance

The separate dashboard in `admin_dashboard/` opens in **Preview mode** with
sample data. It includes overview cards, document filtering, upload and version
dialogs, machine and scenario forms, and indexing status views. Preview changes
last only for the current browser tab. Live administrative HTTP operations and
Firebase Authentication are not implemented in this phase. See
[Admin and performance guide](ADMIN_AND_PERFORMANCE.md) for the integration
status and limitations.

Run locally from PowerShell with the existing environment

```powershell
Set-Location C:\projects\unistrix\intern-rag-pack
$python = '..\jss-pharma-rag-demo\venv\Scripts\python.exe'
& $python -m uvicorn service.main:app --host 127.0.0.1 --port 8000
```

If port 8000 is already in use, stop the earlier server with Ctrl+C or choose
another port. Open the dashboard preview in a second PowerShell window

```powershell
Set-Location C:\projects\unistrix\intern-rag-pack
Start-Process .\admin_dashboard\index.html
```

Inspect the actual local catalog read-only, run isolated unit tests, and
benchmark the configured model with the existing index

```powershell
Set-Location C:\projects\unistrix\intern-rag-pack
$python = '..\jss-pharma-rag-demo\venv\Scripts\python.exe'
& $python scripts\inspect_admin_catalog.py
& $python scripts\inspect_admin_catalog.py --list documents
& $python scripts\inspect_admin_catalog.py --list machines
& $python scripts\audit_markdown_index.py
& $python scripts\check_markdown_queries.py
& $python -m unittest discover -s tests -v
& $python scripts\check_tutor_stream.py --base-url http://127.0.0.1:8000
& $python scripts\benchmark_tutor.py --model qwen2.5:3b --prompt-style full --measure-ttft --case pressure --case long --repeat 2 --output data\benchmarks\local-3b.jsonl
```

The stream check requires the service running at the specified address. It
sends one Practice and one Guided request and does not change indexed data.
The Markdown index audit is read-only and does not need Ollama. The query
check needs Ollama and the configured embedding model, and only reads Chroma.

The older lifecycle scripts elsewhere in this README write to the configured
index. Use the isolated unit tests above when the real knowledge base must
remain unchanged. Benchmarking reads the index and writes only its result file.
