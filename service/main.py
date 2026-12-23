"""FastAPI endpoints and browser interface for the pharma tutor."""

from __future__ import annotations

import logging
import json
import os
import queue
import threading
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from service.ollama_client import (
    BASE_URL, CHAT_MODEL, EMBED_MODEL, ModelTimeout, ModelUnavailable,
    installed_models, model_is_installed,
)
from service.tutor import answer_question, tutor_options
from service.mode_store import EXAM_MESSAGE, mode_status
from service.progress import progress_callback
from service.machine_store import MachineValidationError, register_machine, reindex_all

from service.admin_api import router as admin_router
from service.scenario_store import (
    ScenarioNotFoundError,
    ScenarioValidationError,
    delete_scenario as delete_registered_scenario,
    register_scenario as register_scenario_chunks,
)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

app = FastAPI(title="JSS Pharma Simulator AI Tutor Service")
LOGGER = logging.getLogger(__name__)
MODEL_SLOT = threading.BoundedSemaphore(1)
FRONTEND = Path(PROJECT_ROOT) / "frontend"
ADMIN_UI = Path(PROJECT_ROOT) / "admin_dashboard"
app.include_router(admin_router)
app.mount("/assets", StaticFiles(directory=FRONTEND, check_dir=False), name="assets")
app.mount("/admin", StaticFiles(directory=ADMIN_UI, html=True), name="admin")


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(FRONTEND / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ollama")
def ollama_health() -> dict[str, object]:
    """Report Ollama reachability without generating an answer or indexing data."""
    try:
        models = installed_models()
    except (ModelUnavailable, ModelTimeout) as exc:
        return JSONResponse(status_code=503, content={
            "error": {"code": "MODEL_UNAVAILABLE", "message": str(exc)},
        })
    ready = all(model_is_installed(model, models) for model in (CHAT_MODEL, EMBED_MODEL))
    return JSONResponse(status_code=200 if ready else 503, content={
        "status": "ok" if ready else "missing_model", "models": models,
        "chatModel": CHAT_MODEL, "embeddingModel": EMBED_MODEL, "url": BASE_URL,
        **({} if ready else {"error": {"code": "MODEL_UNAVAILABLE", "message": "A configured Ollama model is not installed."}}),
    })


def chat_error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


@app.get("/api/mode")
def current_mode() -> dict[str, Any]:
    """Public global Practice/Exam status for learner session polling."""
    return mode_status()


@app.get("/api/tutor/options")
def options() -> dict[str, Any]:
    status = mode_status()
    result = tutor_options()
    result.update({
        "systemMode": status["mode"],
        "examMode": status["examMode"],
        "examMessage": status["message"],
    })
    return result


@app.post("/api/chat")
def chat(payload: dict[str, Any]) -> Any:
    status = mode_status()
    if status["examMode"]:
        return {
            "answer": EXAM_MESSAGE,
            "answerStyle": "exam_mode",
            "examMode": True,
            "blocked": True,
            "machineUsed": None,
            "machineName": None,
            "scenarioUsed": None,
            "mode": "EXAM",
            "sources": [],
            "retrievalDetails": {"scenario": [], "sopSections": [], "generalControls": []},
            "insufficientInformation": False,
            "routingNote": None,
            "elapsedSeconds": 0.0,
            "timingsMs": {},
        }
    question = payload.get("question")
    machine = payload.get("activeMachine")
    if machine is None:
        machine = ""
    scenario = payload.get("activeScenarioId")
    mode = payload.get("mode")
    if not isinstance(question, str) or not question.strip() or len(question) > 1000:
        return chat_error(400, "VALIDATION_ERROR", "question must contain 1 to 1000 characters.")
    if not isinstance(machine, str):
        return chat_error(400, "VALIDATION_ERROR", "activeMachine must be a string.")
    if scenario is not None and not isinstance(scenario, str):
        return chat_error(400, "VALIDATION_ERROR", "activeScenarioId must be a string.")
    if mode not in ("PRACTICE", "GUIDED"):
        return chat_error(400, "VALIDATION_ERROR", "Select Practice or Guided mode.")
    if not MODEL_SLOT.acquire(blocking=False):
        return chat_error(429, "MODEL_BUSY", "The tutor is answering another question. Please try again shortly.")
    started = time.perf_counter()
    try:
        return answer_question(question.strip(), machine.strip(), scenario, mode)
    except ValueError as exc:
        return chat_error(400, "VALIDATION_ERROR", str(exc))
    except ModelTimeout as exc:
        return chat_error(504, "MODEL_TIMEOUT", str(exc))
    except ModelUnavailable as exc:
        return chat_error(503, "MODEL_UNAVAILABLE", str(exc))
    except Exception:
        LOGGER.exception("Tutor request failed")
        return chat_error(500, "TUTOR_ERROR", "The tutor could not read the index or complete the request.")
    finally:
        MODEL_SLOT.release()
        logging.getLogger("uvicorn.error").info("tutor_request_ms %.2f", (time.perf_counter() - started) * 1000)


@app.post("/api/chat/stream")
def chat_stream(payload: dict[str, Any]) -> StreamingResponse:
    """Stream progress and the completed tutor response as newline-delimited JSON."""
    events = queue.Queue()

    def work():
        token = progress_callback.set(events.put)
        try:
            result = chat(payload)
            if isinstance(result, JSONResponse):
                events.put({"type": "error", "status": result.status_code, "data": json.loads(result.body)})
            else:
                events.put({"type": "result", "data": result})
        except Exception:
            LOGGER.exception("Tutor stream failed")
            events.put({"type": "error", "status": 500, "data": {
                "error": {"code": "TUTOR_ERROR", "message": "The tutor could not complete the request."}
            }})
        finally:
            progress_callback.reset(token)
            events.put(None)

    threading.Thread(target=work, daemon=True).start()

    def lines():
        while True:
            try:
                event = events.get(timeout=10)
            except queue.Empty:
                yield json.dumps({"type": "heartbeat"}) + "\n"
                continue
            if event is None:
                break
            yield json.dumps(event, ensure_ascii=False) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson")


@app.post("/api/rag/register-scenario")
def register_scenario(payload: dict[str, Any]) -> JSONResponse:
    """Validate, persist, and index two scenario chunks."""
    try:
        result = register_scenario_chunks(payload)
    except ScenarioValidationError as exc:
        return chat_error(400, "VALIDATION_ERROR", str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        LOGGER.exception("Scenario registration failed")
        raise HTTPException(status_code=500, detail="Scenario registration failed.") from exc
    status_code = 201 if result["status"] == "registered" else 200
    return JSONResponse(status_code=status_code, content=result)


@app.post("/api/rag/register-machine")
async def register_machine_endpoint(request: Request) -> JSONResponse:
    """Register or replace one machine using JSON or a Markdown file body."""
    try:
        content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if content_type == "application/json":
            payload = await request.json()
            if not isinstance(payload, dict):
                raise MachineValidationError("The request must be a JSON object.")
            markdown = payload.get("markdown")
            code = payload.get("machineCode")
            if code is not None and not isinstance(code, str):
                raise MachineValidationError("machineCode must be a string.")
        elif content_type in ("text/markdown", "text/plain", "application/octet-stream"):
            markdown = (await request.body()).decode("utf-8-sig")
            code = None
        else:
            raise MachineValidationError("Send JSON or a UTF-8 Markdown file body.")
        result = await run_in_threadpool(register_machine, markdown, code)
        return JSONResponse(content=result)
    except (MachineValidationError, UnicodeDecodeError, ValueError) as exc:
        return chat_error(400, "VALIDATION_ERROR", str(exc))
    except (OSError, RuntimeError) as exc:
        return chat_error(503, "INDEX_UNAVAILABLE", str(exc))
    except Exception:
        LOGGER.exception("Machine registration failed")
        return chat_error(500, "INDEX_ERROR", "Machine registration failed.")


@app.post("/api/rag/reindex")
def reindex_endpoint() -> JSONResponse:
    """Refresh managed sources in the existing collection."""
    try:
        return JSONResponse(content=reindex_all())
    except (OSError, RuntimeError, ValueError) as exc:
        return chat_error(503, "INDEX_UNAVAILABLE", str(exc))
    except Exception:
        LOGGER.exception("Reindex failed")
        return chat_error(500, "INDEX_ERROR", "Reindex failed.")


@app.delete("/api/rag/scenario/{scenario_id}")
def delete_scenario(scenario_id: str) -> dict[str, Any]:
    """Remove a registered scenario, its persistent entry, and its chunks."""
    try:
        return delete_registered_scenario(scenario_id)
    except ScenarioNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Scenario '{scenario_id}' is not registered.") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        LOGGER.exception("Scenario deletion failed")
        raise HTTPException(status_code=500, detail="Scenario deletion failed.") from exc

