# Admin and performance guide

## Status

The dashboard is a standalone browser preview using sample data. Its overview,
SOP, machine and scenario sections demonstrate the available controls. Changes
made in the preview stay in the browser tab. There is no live administrative
HTTP interface or connected dashboard adapter in this phase. Authentication,
authorization, and Exam/Challenge protections have not been implemented or
assessed. The application currently offers Practice and Guided modes.

The internal `AdminWorkspace` coordinates versioned files, machine metadata,
scenario management, indexing and archiving. `ChromaAdminIndex` uses the
existing chunker, embedding configuration and collection. Managed replacements
target their own chunk IDs, with a collection backup before changes. Original
source files stay in place. Existing reference and general-control files are
read-only in this workflow. Indexing currently reports state rather than a
percentage. Uploaded PDFs need extractable text.

## Local use

Run the service and open the preview using the commands in [README.md](README.md).
The preview's **Upload SOPs**, **Replace**, **Index**, **Archive**, and machine
and scenario controls only change sample state. For actual local inventory,
use the read-only inspector in `scripts/inspect_admin_catalog.py`. Source files
without recorded upload timestamps display as unknown.

The internal local catalog defaults to `data/admin_catalog.sqlite3`. Set
`ADMIN_CATALOG_PATH` in `.env` to change it. File versions and metadata are kept
there separately from Chroma. Local retrieval uses Chroma and does not contact
Firebase for each question. The original SOP and scenario source files are not
rewritten by this catalog.

## Firebase data integration

The optional data adapter uses Cloud Storage for files and Firestore for
metadata. It is **not connected** in this environment. To install the optional
data-client dependency into the existing environment

```powershell
$python = '..\jss-pharma-rag-demo\venv\Scripts\python.exe'
& $python -m pip install -r requirements-firebase.txt
```

The deployment needs an existing Firebase project with a Storage bucket and a
Firestore database, and must supply an initialized Firebase application to the
Python host. Set `FIREBASE_STORAGE_BUCKET` to the bucket's name in `.env`, or
pass the bucket name explicitly to `FirebaseCatalog.from_app`. No credential
values belong in the browser. Firebase Authentication and access-control setup
are outside the implemented scope.

The host can construct the data workflow using its initialized application

```python
from service.admin_index import ChromaAdminIndex
from service.admin_workspace import AdminWorkspace
from service.knowledge_catalog import FirebaseCatalog, LocalCatalog, MirroredCatalog, local_catalog_path

local = LocalCatalog(local_catalog_path())
remote = FirebaseCatalog.from_app(initialized_app)
catalog = MirroredCatalog(local, remote)
workspace = AdminWorkspace(catalog, ChromaAdminIndex())
```

This is a data-layer example. It does not create a browser connection. Metadata
is stored in `rag_documents` and `rag_machines`. Files use versioned paths
under `knowledge-base/machines/<machine-code>/` or `knowledge-base/scenarios/`.
The catalog keeps previous file versions. Archiving removes the associated
indexed chunks while retaining file history and metadata.

The workflow stages a file and metadata, records indexing state, chunks and
embeds the file, then updates only the associated Chroma records. Failed cloud
writes are retained in the local synchronization queue. The host can call
`catalog.retry_sync()` after connectivity returns and `workspace.retry(id)` for
failed indexing or archiving. `catalog.hydrate()` explicitly imports cloud
metadata and missing file versions into the local mirror. It does not index
them automatically. Synchronization is explicit and requires host orchestration.
An interrupted operation may need retrying before the catalog and index agree.

## Performance settings

The existing model remains `qwen2.5:3b` unless `CHAT_MODEL` is changed. The
embedding model remains `nomic-embed-text`. The new settings are optional

| Setting | Default | Purpose |
| --- | --- | --- |
| `TUTOR_SOP_K` | `3` | Machine SOP results |
| `TUTOR_GENERAL_K` | `2` | General-control results |
| `TUTOR_QUERY_CACHE_SIZE` | `128` | Exact query embedding cache entries |
| `TUTOR_PROMPT_STYLE` | `full` | `compact` is available for evaluation |
| `OLLAMA_CHAT_KEEP_ALIVE` | `2m` | Generation model residency |
| `OLLAMA_EMBED_KEEP_ALIVE` | `0` | Release the embedding model after use |
| `OLLAMA_NUM_PREDICT` | `120` | Generation token cap |
| `OLLAMA_NUM_CTX` | `2048` | Generation context window, bounded to 512–8192 |
| `OLLAMA_THINK_MODE` | `auto` | Thinking control: `auto`, `false`, `true`, or a supported level |
| `OLLAMA_CONNECTION_TIMEOUT_SECONDS` | `10` | Default socket timeout |
| `OLLAMA_EMBED_TIMEOUT_SECONDS` | `120` | Embedding request socket timeout |
| `OLLAMA_CHAT_TIMEOUT_SECONDS` | `120` | Generation request socket timeout |
| `OLLAMA_TAGS_TIMEOUT_SECONDS` | `5` | Model-list request socket timeout |

The learner interface receives progress events while Ollama generates. The
completed response is shown after the existing tutor processing finishes.
Only one generation request runs at a time. Query embeddings are cached by
exact text and configured model, and fallback document embeddings have a
bounded cache keyed by text and model. Restart the service after changing
settings or replacing a model under the same name.

Python's URL client applies these values to socket operations. They limit time
waiting for a connection or response data and do not set a strict total wall
clock deadline for a streamed response.

Direct operating-limit questions can use a source extractor after retrieval.
It answers only when an Operating Limits section has one clear value or a
matching minimum and maximum for the named parameter. If the source has missing
or ambiguous values, the full tutor answer path remains in use. This keeps
exact limit answers tied to the SOP text.

## Benchmarks

The benchmark reads the existing index and saves JSON Lines results. It does
not index, update, or delete knowledge-base records. Model comparisons run
sequentially and can take several minutes on a CPU laptop.

```powershell
$python = '..\jss-pharma-rag-demo\venv\Scripts\python.exe'
& $python scripts\benchmark_tutor.py --model qwen2.5:3b --prompt-style full --measure-ttft --case pressure --case long --repeat 2 --output data\benchmarks\full-3b.jsonl
& $python scripts\benchmark_tutor.py --model qwen2.5:3b --prompt-style full --measure-ttft --sop-k 2 --general-k 1 --case pressure --case long --repeat 1 --output data\benchmarks\topk-2-1.jsonl
& $python scripts\benchmark_tutor.py --model qwen2.5:1.5b --prompt-style full --measure-ttft --repeat 1 --output data\benchmarks\full-1_5b.jsonl
```

`timeToFirstTokenMs` measures the first Ollama JSON token after the generation
request begins. Total time also includes embedding and retrieval. Model sizes
reported by `/api/ps` are Ollama's loaded-model estimates. The `patternMatched`
and `unsupportedNumbers` fields are quick checks, not a clinical accuracy or
hallucination assessment. Inspect the actual answers as well. See
[PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md) for this machine's measurements.

For a same-question model comparison, force generation so the direct SOP limit
shortcut cannot bypass the model. Run the model commands sequentially and stop
the first model before starting the second to reduce peak RAM use. `think=false`
is sent as Ollama's top-level thinking control for Qwen3; `auto` leaves models
without that setting unchanged.

```powershell
$python = '..\jss-pharma-rag-demo\venv\Scripts\python.exe'
& $python scripts\benchmark_tutor.py --model qwen2.5:3b --think auto --prompt-style full --measure-ttft --force-generation --case pressure --repeat 1 --output data\benchmarks\compare-qwen25-3b.jsonl
ollama stop qwen2.5:3b
& $python scripts\benchmark_tutor.py --model qwen3:1.7b --think false --prompt-style full --measure-ttft --force-generation --case pressure --repeat 1 --output data\benchmarks\compare-qwen3-1.7b.jsonl
```

Compare `promptSha256`, `retrievedChunkIds`, answer text, timings, and memory
fields in the JSONL files. The same hash and chunk IDs confirm both models saw
the same generated prompt and retrieved source set. Ollama's supported thinking
control is described in its [thinking documentation](https://github.com/ollama/ollama/blob/main/docs/capabilities/thinking.mdx).
