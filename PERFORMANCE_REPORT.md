# Performance test report

## Test setup

The tests used the existing 8 GB laptop, Ollama with CPU inference, the local
`nomic-embed-text` embedding model, and the existing Chroma collection. No
model was downloaded, and no Chroma rows or source files were changed. The
existing model tags include `qwen2.5:3b`, `qwen2.5:1.5b`, and
`nomic-embed-text`. The local model listing showed sizes of roughly 1.93 GB,
0.99 GB, and 0.27 GB respectively. Ollama's loaded model size estimates were
about 2.09 GB and 1.11 GB for the two Qwen models. They are runtime reports and
can differ from the installed model listing.

The old and new timed tutor checks use the same question set in the full
prompt mode. They ran at separate times, so they are useful indicators and not
a controlled repeatable lab test. The laptop was CPU-bound. Model load time,
embedding model load time, and the operating system's available memory all
affected the first request.

## Measurements

| Question | Before change | Full prompt with streaming, before direct SOP lookup | Direct SOP lookup, cold / repeat |
| --- | ---: | ---: | ---: |
| Booth pressure, 3B | 64.96 s / 9.07 s | 47.21 s / 5.59 s | 3.74 s / 0.08 s |
| Dryer LOD, detailed question, 3B | 101.60 s / 20.86 s | 56.24 s / 20.19 s | 1.95 s / 0.08 s |
| Dryer LOD, short question, 3B | Not measured | 54.47 s | 1.83 s / 0.07 s |
| Blend RSD, 3B | Not measured | 89.59 s | 1.02 s / 0.08 s |

Times show first and repeat requests where both were measured. The direct
answers retrieve the matching SOP section and read its stated limit values.
They skip model generation for the recognized limit question. The full prompt
remains in use for other questions.

On first requests, query embedding took about 0.9 to 1.8 seconds for these
short questions, and retrieval took about 0.02 seconds. Repeated exact-query
embedding took under 0.03 ms. The direct lookup therefore kept the tested
operating-limit questions below four seconds cold and below 100 ms after the
exact-query embedding was cached.

For questions that still need model generation, the full 3B prompt took about
20.2 seconds on a warm long dryer question, 53.8 seconds on the scenario risk
question, and 31.7 seconds on the guided question in one run. The generation
stage dominated those totals. The 10-second target is not met reliably for
open-ended scenario and guided responses. A live API check on the temporary
test server took 1.53 seconds for the direct Practice pressure question. Its
Guided request took 89.10 seconds, including 87.84 seconds of generation.
Runtime varied when the model had been unloaded and while the laptop was under
load.

The browser now receives routing, embedding, retrieval, preparation, and
generation progress events. It still presents the complete processed response
after generation and validation.

## Model and retrieval checks

| Model or setting | Sample result | Decision |
| --- | --- | --- |
| Qwen2.5 3B, full prompt | Pressure question returned the 10–25 Pa range. The long dryer answer incorrectly called the target 1.8–2.0%, although the SOP distinguishes a 1.8% target from an allowed 1.0–2.0% range. | Keep as default and use exact SOP limit lookup for narrowly recognized parameter questions. |
| Qwen2.5 3B, compact prompt | Some runs gave only “at least 10 Pa” and left out the 25 Pa upper bound. | Do not use as the default. |
| Qwen2.5 3B, SOP k=2 and general k=1 | The pressure answer again omitted the upper bound. | Keep existing k=3 and k=2. |
| Qwen2.5 1.5B, full prompt | Warmed benchmarks were faster on some generated responses, but the pressure answer omitted the 25 Pa maximum. | Do not replace the current model. |

The lightweight `patternMatched` and `unsupportedNumbers` checks in the
benchmark are triage signals. They do not calculate a validated answer-quality
or hallucination rate. A small number of hand-reviewed questions cannot
establish a clinical accuracy rate. The long-question example above shows why
numeric presence alone does not prove semantic accuracy.

## Files and commands

Measurements are saved to ignored local files in `data/benchmarks/`. Run a
reproducible read-only benchmark from the project folder

```powershell
$python = '..\jss-pharma-rag-demo\venv\Scripts\python.exe'
& $python scripts\benchmark_tutor.py --model qwen2.5:3b --prompt-style full --measure-ttft --case pressure --case long --repeat 2 --output data\benchmarks\full-3b.jsonl
& $python scripts\benchmark_tutor.py --model qwen2.5:1.5b --prompt-style full --measure-ttft --case pressure --case long --case scenario --case guided --repeat 1 --output data\benchmarks\full-1_5b.jsonl
```

Each command reads from Chroma and saves timing results. It does not write to
the index. Current isolated tests use disposable collections and synthetic
metadata. The previous snapshot comparison found 63 records before and after,
with no missing, changed, or added records.

## Markdown migration audit

The follow-up read-only audit found 9 Markdown SOP files and 9 matching indexed
sources. Their stored source digests match the current files. Chroma contains
46 SOP chunks, 6 scenario chunks, 4 general-control chunks, and 7 unclassified
legacy records, for 63 total. No stale PDF source paths, missing Markdown
sources, or changed Markdown sources were found. The current index therefore
needed no write or backup for this check.

The live Markdown query checker was added but could not finish in this session.
When checked, port 11434 was unused. The installed Ollama process was started
for the read-only query check, but embedding requests timed out and even the
local model-list request did not answer within 10 seconds. The process started
for this check was stopped. Static index digests and chunk counts passed, while
live embedding-based retrieval of the requested inlet-temperature question
remains unverified for this session.

The incremental test run after adding configurable Ollama socket timeouts
passed 20 selected data, indexing, cache, timeout, structured-answer, and
JavaScript checks. The security-focused cases requested in `05_TESTS.md` were
not reviewed or run in this phase.

## 8 GB model comparison

I ran one matched pressure question through the full prompt and forced model
generation for each installed model. Both runs used SOP k=3, general k=2,
streaming, and the same prompt hash (`aa6db93e…f3f870`) and five retrieved chunk
IDs. Both answers cited the same VM-DISP Operating Limits source and passed the
pressure range check. This is a single CPU run per model, so treat it as a
directional comparison rather than a repeatable latency guarantee.

| Model | TTFT | Generation | End-to-end | Output rate | Minimum free system RAM |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen2.5 3B (`think=auto`) | 115.90 s | 116.02 s | 118.52 s | 3.63 tokens/s | about 0.6 MB |
| Qwen3 1.7B (`think=false`) | 22.85 s | 30.25 s | 32.27 s | 8.25 tokens/s | 516 MB |

The 3B test was stopped after this case because the system had almost no
available memory; I did not run its remaining cases. Qwen3 returned the same
pressure limits in about 27% of the 3B end-to-end time and left more available
RAM. Its Ollama model metadata supports the `think` control, the request sent
`think=false`, and the streamed result contained no thinking text. The request
setting and output observation verify the exposed non-thinking mode; they do
not measure any hidden internal reasoning.

The comparison is not perfectly controlled for memory: the 3B run began with
about 894 MB available, while Qwen3 began with about 2.0 GB available after the
3B model was unloaded. Both used the same prompt and retrieved sources, but
this starting-state difference may affect timings.

These results support trying Qwen3 1.7B with `CHAT_MODEL=qwen3:1.7b` and
`OLLAMA_THINK_MODE=false` on this 8 GB machine, then checking the user's own
guided and scenario answers before making it the default. I left the existing
model setting unchanged because this comparison contains only one matched
question. The benchmark JSONL files are ignored local artifacts under
`data/benchmarks/`.

## Validation

Python compilation and the benchmark CLI help check passed. The selected
isolated unittest modules passed 25 tests across admin indexing, the local and
mocked catalog adapters, structured answers, vector search, and performance
settings/streaming. The read-only Markdown audit still reports 9 of 9 Markdown
sources indexed, 46 SOP chunks, and 63 total Chroma records, with no changed,
missing, stale, or untracked source files. No original Chroma records or SOP
files were changed by these checks.
