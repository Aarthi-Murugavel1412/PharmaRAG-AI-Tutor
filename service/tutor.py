"""Machine selection, retrieval, and grounded Practice and Guided tutoring."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import yaml

from service.ollama_client import BASE_URL, EMBED_MODEL, embed_query, generate_answer
from service.embedding_cache import document_embeddings
from service.progress import notify
from service.machine_store import registered_machine_metadata
from service.knowledge_catalog import local_records
from service.structured_answers import find_limit_answer
from service.scenario_store import _resolve_path, existing_collection, registry_path
from service.vector_search import query_collection

PROJECT_ROOT = Path(__file__).resolve().parents[1]
KB_ROOT = _resolve_path(os.getenv("KB_DIR", "./knowledge_base"), PROJECT_ROOT / "knowledge_base")
FRONT = re.compile(r"\A(?:\ufeff)?---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.DOTALL)
WORDS = re.compile(r"\w+|[^\w\s]", re.UNICODE)
ACTION_REQUEST = re.compile(
    r"\b(stuck|troubleshoot(?:ing)?|corrective action|expected (?:action|decision|steps?)|"
    r"what (?:is|are) the (?:expected )?(?:action|decision|steps?)|"
    r"give me (?:the )?(?:action|answer|solution|steps?|decision)|"
    r"tell me (?:the )?(?:action|answer|solution|steps?|decision)|"
    r"how (?:do|can) i (?:fix|resolve|troubleshoot))\b",
    re.IGNORECASE,
)
GUIDANCE_QUESTION = re.compile(r"\bwhat (?:should|do) (?:i|we) do\b", re.IGNORECASE)
MACHINE_CLARIFICATION = (
    "Please select a machine from the Machine list, or name the machine in your question "
    "(for example, VM-DRY or the fluid bed dryer), so I can look up the relevant SOP."
)
COMMON_WORDS = frozenset(
    "what when where which why how should could would does this that from have with "
    "about into your their there tell please need want does make give".split()
)
SOP_K = max(1, min(8, int(os.getenv("TUTOR_SOP_K", "3"))))
GENERAL_K = max(1, min(4, int(os.getenv("TUTOR_GENERAL_K", "2"))))
PROMPT_STYLE = os.getenv("TUTOR_PROMPT_STYLE", "full")
PERF_LOG = logging.getLogger("uvicorn.error")


@dataclass(frozen=True)
class Machine:
    code: str
    name: str
    aliases: tuple[str, ...]


def machine_catalog() -> dict[str, Machine]:
    machines = {}
    for path in sorted((KB_ROOT / "machines").rglob("*.md")):
        match = FRONT.match(path.read_text(encoding="utf-8-sig"))
        if not match:
            raise ValueError(f"Missing machine metadata in {path.name}.")
        meta = yaml.safe_load(match.group(1))
        code, name = meta["machine_code"], meta["machine_name"]
        machines[code] = Machine(code, name, tuple(meta.get("aliases", [])))
    for code, meta in registered_machine_metadata().items():
        machines[code] = Machine(code, meta["name"], tuple(meta["aliases"]))
    for item in local_records("machines"):
        if item.get("status") == "inactive":
            machines.pop(item["code"], None)
        else:
            machines[item["code"]] = Machine(item["code"], item["name"], tuple(item.get("aliases", [])))
    return machines


def scenario_options() -> list[dict[str, str]]:
    path = registry_path()
    if not path.exists():
        return []
    registry = json.loads(path.read_text(encoding="utf-8"))
    return [
        {"id": key, "title": item["scenario"]["title"], "machineCode": item["scenario"]["machineCode"]}
        for key, item in sorted(registry["scenarios"].items())
    ]


def tutor_options() -> dict[str, Any]:
    return {
        "machines": [{"code": m.code, "name": m.name} for m in machine_catalog().values()],
        "scenarios": scenario_options(),
        "modes": ["PRACTICE", "GUIDED"],
    }


def _machine_matches(question: str, catalog: dict[str, Machine]) -> list[tuple[int, int, str]]:
    matches: list[tuple[int, int, str]] = []
    for machine in catalog.values():
        short_name = machine.name.split(" (", 1)[0]
        for term in {machine.code, machine.name, short_name, *machine.aliases}:
            if not term:
                continue
            match = re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", question, re.IGNORECASE)
            if match:
                matches.append((match.start(), -len(term), machine.code))
    matches.sort()
    return matches


def route_machine(question: str, active: str, catalog: dict[str, Machine]) -> tuple[Machine | None, bool]:
    active = (active or "").strip()
    if active and active not in catalog:
        raise ValueError(f"Unknown activeMachine '{active}'. Choose a listed machine code.")
    matches = _machine_matches(question, catalog)
    if not matches:
        return (catalog[active], False) if active else (None, False)
    return catalog[matches[0][2]], len({item[2] for item in matches}) > 1


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", (text or "").lower())).strip()


def _scenario_mentions(question: str, scenarios: list[dict[str, str]]) -> list[dict[str, str]]:
    haystack = f" {_normalize_text(question)} "
    found: dict[str, dict[str, str]] = {}
    for item in scenarios:
        title = item["title"]
        base_title = re.split(r"\s*[(\-–:]\s*", title, maxsplit=1)[0]
        for term in (item["id"], title, base_title):
            needle = _normalize_text(term)
            if len(needle) < 3:
                continue
            if re.search(r"(?<!\w)" + re.escape(needle) + r"(?!\w)", haystack):
                found[item["id"]] = item
                break
    return list(found.values())


def _resolve_scenario(
    question: str,
    active_scenario: str | None,
    scenarios: list[dict[str, str]],
    machine: Machine | None,
) -> tuple[dict[str, str] | None, str | None]:
    known = {item["id"] for item in scenarios}
    mentioned = _scenario_mentions(question, scenarios)
    if len(mentioned) == 1:
        return mentioned[0], None
    if len(mentioned) > 1:
        labels = "; ".join(f"'{item['title']}' ({item['id']})" for item in mentioned)
        return None, (
            f"Your question mentions more than one scenario ({labels}). "
            "Which scenario should I use? Select it under Active scenario or include its title."
        )
    if active_scenario and active_scenario in known:
        return next(item for item in scenarios if item["id"] == active_scenario), None
    if re.search(r"\bscenario\b", question, re.IGNORECASE):
        candidates = [
            item for item in scenarios if not machine or item["machineCode"] == machine.code
        ]
        if len(candidates) == 1:
            return candidates[0], None
        if len(candidates) > 1:
            labels = "; ".join(f"'{item['title']}' ({item['id']})" for item in candidates)
            return None, (
                f"Which scenario are you asking about? Available scenarios: {labels}. "
                "Select one under Active scenario or include its title in your question."
            )
        if machine:
            return None, (
                f"There are no scenarios available for {machine.code}. "
                "Select a scenario under Active scenario or ask a machine SOP question."
            )
        return None, (
            "Please select a scenario under Active scenario, or include the scenario title "
            "in your question."
        )
    return None, None


def _collection():
    return existing_collection()


def _matches(collection, vector: list[float], where: dict, count: int) -> list[dict]:
    available = len(collection.get(where=where, include=["metadatas"])["ids"])
    if not available:
        return []
    result = query_collection(
        collection, vector, where, min(count, available),
        lambda texts: document_embeddings.embed(texts, BASE_URL, EMBED_MODEL),
    )
    return [
        {"id": key, "text": doc, "metadata": meta, "distance": distance}
        for key, doc, meta, distance in zip(
            result["ids"][0], result["documents"][0], result["metadatas"][0], result["distances"][0]
        )
    ]


def _scenario_pieces(collection, scenario_id: str | None) -> list[dict]:
    if not scenario_id:
        return []
    result = collection.get(
        where={"$and": [
            {"record_type": "scenario_chunk"}, {"scenario_id": scenario_id},
        ]},
        include=["documents", "metadatas"],
    )
    pieces = [
        {"id": key, "text": doc, "metadata": meta}
        for key, doc, meta in zip(result["ids"], result["documents"], result["metadatas"])
    ]
    return sorted(pieces, key=lambda piece: piece["metadata"].get("chunk_type") != "safe_context")


def _clarification(
    message: str,
    mode: str,
    started: float,
    *,
    machine: Machine | None = None,
    needs_machine: bool = False,
    needs_scenario: bool = False,
) -> dict[str, Any]:
    return {
        "answer": message,
        "answerStyle": "clarification",
        "machineUsed": machine.code if machine else None,
        "machineName": machine.name if machine else None,
        "scenarioUsed": None,
        "mode": mode,
        "sources": [],
        "retrievalDetails": {"scenario": [], "sopSections": [], "generalControls": []},
        "insufficientInformation": False,
        "routingNote": None,
        "needsClarification": True,
        "needsMachineSelection": needs_machine,
        "needsScenarioSelection": needs_scenario,
        "elapsedSeconds": round(time.monotonic() - started, 2),
        "timingsMs": {},
    }


def _source(piece: dict, kind: str, source_id: str) -> dict:
    meta = piece["metadata"]
    return {
        "type": kind,
        "id": source_id,
        "sourceFilename": meta.get("source_filename"),
        "sectionHeading": meta.get("section_heading"),
        "chunkId": piece["id"],
    }


def _context_piece(piece: dict, limit: int) -> str:
    text = piece["text"] or ""
    tokens = list(WORDS.finditer(text))
    if len(tokens) <= limit:
        return text
    return text[:tokens[limit - 1].end()] if limit > 0 else ""


def _terms(text: str) -> set[str]:
    words = {word.lower() for word in re.findall(r"\w+", text)}
    interlocks = {"locked", "lock", "unlock", "unlocks", "interlocked", "interlocks"}
    if words & interlocks:
        words.add("interlock")
    return {word for word in words if len(word) >= 3 and word not in COMMON_WORDS}


def _focused_piece(piece: dict, limit: int, question: str) -> str:
    """Keep the most relevant passages from a retrieved section within its budget."""
    text = piece["text"] or ""
    passages = [
        sentence.strip()
        for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])", line.strip())
        if sentence.strip()
    ]
    if len(WORDS.findall(" ".join(passages))) <= limit:
        return " ".join(passages)
    terms = _terms(question)
    ranked = sorted(
        enumerate(passages),
        key=lambda item: (-len(terms & _terms(item[1])), item[0]),
    )
    selected, remaining = [], limit
    for index, passage in ranked:
        size = len(WORDS.findall(passage))
        if size <= remaining:
            selected.append((index, passage))
            remaining -= size
        elif not selected:
            selected.append((index, _context_piece({"text": passage}, remaining)))
            break
        if remaining < 12:
            break
    return "\n".join(passage for _, passage in sorted(selected))


def _number_values(text: str) -> set[str]:
    values = set()
    for match in re.findall(r"(?<!\w)\d+(?:\.\d+)?", text):
        try:
            values.add(str(Decimal(match).normalize()))
        except InvalidOperation:
            pass
    return values


def _scenario_comparison(pieces: list[dict]) -> str | None:
    safe = next((p["text"] for p in pieces if p["metadata"].get("chunk_type") == "safe_context"), "")
    target = re.search(
        r"(?m)^Target parameter:.*?\b(?:below|above|less than|greater than)\s+"
        r"(\d+(?:\.\d+)?)\s*(%|°?\s*[A-Za-z]+)", safe, re.IGNORECASE,
    )
    state = re.search(r"(?m)^Initial state: (.+)$", safe)
    if not target or not state:
        return None
    try:
        values = json.loads(state.group(1))
    except ValueError:
        return None
    if not isinstance(values, dict):
        return None
    unit = target.group(2).replace(" ", "")
    threshold = Decimal(target.group(1))
    for key, value in values.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not key.lower().endswith(unit.lower()):
            continue
        reading = Decimal(str(value))
        comparison = "below" if reading < threshold else "above" if reading > threshold else "equal to"
        return (
            f"The scenario reading is {value} {unit}, which is {comparison} "
            f"the scenario threshold of {target.group(1)} {unit}."
        )
    return None


def _comparisons_are_consistent(text: str, scenario_fact: str | None = None) -> bool:
    pattern = (
        r"(?<![\w.])(\d+(?:\.\d+)?)\s*(?:[A-Za-z°%µ]+)?\s+"
        r"(?:is\s+|was\s+|are\s+)?(below|above|less than|greater than|lower than|higher than)"
        r"[^\d\n]{0,40}?(\d+(?:\.\d+)?)"
    )
    values = re.findall(r"\d+(?:\.\d+)?", scenario_fact or "")
    expected = tuple(Decimal(value) for value in values[:2]) if len(values) >= 2 else None
    for left, relation, right in re.findall(pattern, text, re.IGNORECASE):
        a, b = Decimal(left), Decimal(right)
        if expected and a == expected[0] and b != expected[1]:
            return False
        if relation.lower() in ("below", "less than", "lower than") and not a < b:
            return False
        if relation.lower() in ("above", "greater than", "higher than") and not a > b:
            return False
    return True


def _prestart_check(question: str, sections: list[dict], controls: list[dict]) -> tuple[str, str] | None:
    if not re.search(r"\b(start|button)\b", question, re.IGNORECASE) or not re.search(
        r"\b(locked|interlocked|disabled|unlock|unavailable)\b", question, re.IGNORECASE
    ):
        return None
    for section in sections:
        for line in section["text"].splitlines():
            named_check = re.search(r"\b(?:Run|Verify|Perform|Complete)\s+([A-Z][A-Z0-9 ]+ (?:CHECK|TEST))\b", line)
            if named_check and re.search(r"\binterlocked\b", line, re.IGNORECASE):
                instruction = re.sub(r"^\s*\d+\.\s*", "", line).strip()
                ready = next((
                    re.sub(r"^\s*\d+\.\s*", "", row).strip()
                    for item in controls for row in item["text"].splitlines()
                    if "Start command unlock" in row
                ), "")
                return named_check.group(1).split()[0].lower(), (instruction + " " + ready).strip()
    return None


def compact_prompt(machine: Machine, context: str, action_requested: bool, scenario: bool, question: str) -> str:
    rules = [
        f"Teach pharmaceutical simulation for {machine.code}, {machine.name}.",
        "Use only the supplied context. Answer in plain language in at most four sentences.",
        "Include both ends of stated ranges. Prefer the requested parameter's operating limits over examples.",
        "General controls cannot supply machine-specific values. Keep acronyms as written.",
        "If unsupported, set sufficient to false. For unrelated topics set inScope to false.",
    ]
    if re.search(r"\b(start|button|locked|interlocked|disabled|unlock)\b", question, re.I):
        rules.append("Explain the machine prerequisite and relevant general prerequisites. Do not assume a failed check.")
    if scenario:
        rules.extend([
            "Use the scenario's reading and threshold for comparisons. Do not assume an unstated fault.",
            "For a first action question give a guiding hint. Give the action only when explicitly requested.",
            "For a risk question explain the risk without adding a corrective action unless requested.",
        ])
    rules.append('Return JSON with answer (string), sufficient (boolean), and inScope (boolean).')
    return "\n".join(rules) + f"\naction_requested: {str(action_requested).lower()}\nCONTEXT:\n{context}"


def answer_question(question: str, active_machine: str, scenario_id: str | None, mode: str) -> dict[str, Any]:
    started = time.monotonic()
    clock = time.perf_counter()
    notify("routing")
    catalog = machine_catalog()
    machine, multiple = route_machine(question, (active_machine or "").strip(), catalog)
    scenarios = scenario_options()
    resolved_scenario, scenario_clarification = _resolve_scenario(
        question, scenario_id, scenarios, machine
    )
    if scenario_clarification:
        return _clarification(
            scenario_clarification, mode, started, machine=machine, needs_scenario=True
        )
    if machine is None and resolved_scenario:
        machine = catalog.get(resolved_scenario["machineCode"]) or Machine(
            resolved_scenario["machineCode"], resolved_scenario["machineCode"], ()
        )
    if machine is None:
        return _clarification(
            MACHINE_CLARIFICATION, mode, started, needs_machine=True
        )
    resolved_scenario_id = resolved_scenario["id"] if resolved_scenario else None
    notify("embedding")
    stamp = time.perf_counter()
    vector = embed_query(question)
    embedding_ms = (time.perf_counter() - stamp) * 1000
    notify("retrieving")
    stamp = time.perf_counter()
    collection = _collection()
    scenario = _scenario_pieces(collection, resolved_scenario_id)
    comparison = _scenario_comparison(scenario)
    action_requested = bool(ACTION_REQUEST.search(question))
    guidance_requested = bool(scenario and GUIDANCE_QUESTION.search(question) and not action_requested)
    sop = _matches(collection, vector, {"$and": [
        {"record_type": "sop_chunk"}, {"machine_code": machine.code},
    ]}, SOP_K)
    controls = _matches(collection, vector, {"$and": [
        {"record_type": "general_chunk"}, {"machine_code": "ALL"},
    ]}, GENERAL_K)
    retrieval_ms = (time.perf_counter() - stamp) * 1000
    notify("preparing")
    stamp = time.perf_counter()
    entries = (
        [(p, "scenario", resolved_scenario_id or "") for p in scenario]
        + [(p, "machine", machine.code) for p in sop]
        + [(p, "general", "ALL") for p in controls]
    )
    sources, context_parts = [], []
    remaining = 1500
    for index, (piece, kind, source_id) in enumerate(entries):
        # Reserve room for the remaining retrieved sections.
        slots = len(entries) - index
        limit = min(remaining, max(100, remaining // slots))
        context_piece = piece
        if kind == "scenario" and piece["metadata"].get("chunk_type") == "solution" and not action_requested:
            # A first response uses the authored hints and rationale for teaching.
            context_piece = {**piece, "text": re.sub(
                r"(?m)^Expected decision:.*(?:\n|$)", "", piece["text"]
            )}
        if kind in ("machine", "general"):
            excerpt_limit = min(limit, 110 if kind == "machine" else 75)
            content = _focused_piece(context_piece, excerpt_limit, question)
        else:
            content = _context_piece(context_piece, limit)
        if not content:
            continue
        remaining -= len(WORDS.findall(content))
        source = _source(piece, kind, source_id)
        sources.append(source)
        label = source["sectionHeading"] or piece["metadata"].get("chunk_type") or kind
        context_parts.append(f"[{kind}: {source['sourceFilename']} | {label}]\n{content}")
    context = "\n\n".join(context_parts)
    if comparison:
        context = f"[Scenario comparison] {comparison}\n\n" + context
    system = f"""You are a pharmaceutical manufacturing tutor for {machine.code}, {machine.name}.
Use only the supplied context to answer the question. Do not use outside facts or invent numbers,
limits, procedures, scenario facts, or GMP rules. Answer only for {machine.code}. General controls can explain
general behavior, but cannot supply machine-specific values. Use plain words, at most four sentences.
For a limit or range, include both the minimum and maximum when the SOP gives them.
Prefer the named parameter's operating limits over values in example deviations. Do not
substitute a related parameter when the requested one is not specified.
Keep acronyms as written unless their full forms appear in the context. Do not claim a
specific fault is present unless the scenario gives that state.
For a locked control, mention the machine-specific prerequisite when the SOP gives one,
along with relevant general prerequisites. Do not assume which prerequisite failed unless
the scenario states it.
For a scenario reading, use the threshold and units stated in that scenario's target parameter.
Use the scenario description, initial state, hints, rationale, and expected decision when answering
scenario questions. Do not invent scenario or SOP facts that are not in the context.
Check the comparison carefully. Machine SOP limits may describe a different condition.
When a student asks what to do without requesting the action explicitly, ask a guiding
question from the scenario hints. Do not give the corrective action in that first reply.
When asked why a reading is dangerous, explain its meaning and risk. Do not add a
corrective action unless the student asks for it.
If an answer is not directly supported, set sufficient to false. If the question is outside
manufacturing training, set inScope to false. In Practice and Guided mode, when a student asks
what to do in an active scenario, give a guiding question or hint first. Give the corrective
action only when action_requested is true. Do not give medical advice.
Return a JSON object with keys answer (string), sufficient (boolean), and inScope (boolean).
action_requested: {str(action_requested).lower()}
CONTEXT:
{context or '(No relevant context available.)'}"""
    if PROMPT_STYLE == "compact":
        system = compact_prompt(machine, context, action_requested, bool(scenario), question)
    context_ms = (time.perf_counter() - stamp) * 1000
    direct_answer = find_limit_answer(question, sop) if context else None
    stamp = time.perf_counter()
    if direct_answer:
        notify("answering_from_sop")
        generated = {"answer": direct_answer, "sufficient": True, "inScope": True}
    elif context:
        notify("generating", updates=0)
        generated = generate_answer(system, question)
    else:
        generated = {"answer": "", "sufficient": False, "inScope": True}
    generation_ms = (time.perf_counter() - stamp) * 1000
    answer = generated.get("answer", "").strip()
    answer_style = "source_fact" if direct_answer else "model"
    asks_about_reading = bool(re.search(r"\b(reading|gauge)\b", question, re.IGNORECASE))
    missing_comparison = bool(comparison and asks_about_reading and
                              not _number_values(comparison).issubset(_number_values(answer)))
    if comparison and (missing_comparison or not _comparisons_are_consistent(answer, comparison)):
        answer = comparison
        if re.search(r"\b(why|risk|dangerous|danger|mean)\b", question, re.IGNORECASE):
            solution = next((p for p in scenario if p["metadata"].get("chunk_type") == "solution"), None)
            rationale = re.search(r"(?m)^Scientific rationale: (.+)$", solution["text"]) if solution else None
            if rationale:
                answer += " " + rationale.group(1)
        answer_style = "source_fact"
        generated = {**generated, "sufficient": True}
    if guidance_requested and "?" not in answer:
        solution = next((p for p in scenario if p["metadata"].get("chunk_type") == "solution"), None)
        hint = re.search(r"(?m)^- (.+)$", solution["text"]) if solution else None
        if hint:
            answer = hint.group(1)
            answer_style = "source_hint"
            generated = {**generated, "sufficient": True}
    prestart = _prestart_check(question, sop, controls)
    if prestart and prestart[0] not in answer.lower():
        answer = prestart[1]
        answer_style = "source_fact"
        generated = {**generated, "sufficient": True}
    answer = re.sub(
        r"\b([A-Z]{2,6})\s*\(([^)]+)\)",
        lambda match: match.group(0) if match.group(2).lower() in context.lower() else match.group(1),
        answer,
    )
    sufficient = generated.get("sufficient") is True and bool(answer)
    if sufficient and not _number_values(answer).issubset(_number_values(context)):
        sufficient = False
    question_terms = {word.lower() for word in re.findall(r"\w+", question)
                      if len(word) >= 4 and word.lower() not in COMMON_WORDS}
    context_terms = {word.lower() for word in re.findall(r"\w+", context)}
    has_training_context = bool(scenario or question_terms & context_terms)
    # Small local models can mark a correct, grounded answer as out of scope.
    # Use the model's scope flag only when it also lacks an answer and topical evidence.
    if not has_training_context and (generated.get("inScope") is False or question_terms):
        answer = "I can only help with manufacturing training in the simulator."
        sufficient = False
    elif not sufficient:
        answer = f"That isn't in the SOPs I have for {machine.name.split(' (', 1)[0].lower()}."
    scenario_used = resolved_scenario_id if scenario else None
    total_ms = (time.perf_counter() - clock) * 1000
    timings = {key: round(value, 2) for key, value in {
        "embeddingMs": embedding_ms, "retrievalMs": retrieval_ms, "contextMs": context_ms,
        "generationMs": generation_ms, "totalMs": total_ms,
        "requestProcessingMs": max(0, total_ms - embedding_ms - retrieval_ms - context_ms - generation_ms),
    }.items()}
    PERF_LOG.info("tutor_performance %s", json.dumps({"timings": timings, "sopK": SOP_K,
                                                     "generalK": GENERAL_K, "promptStyle": PROMPT_STYLE}))
    return {
        "answer": answer,
        "answerStyle": answer_style,
        "machineUsed": machine.code,
        "machineName": machine.name,
        "scenarioUsed": scenario_used,
        "mode": mode,
        "sources": sources,
        "retrievalDetails": {
            "scenario": [s for s in sources if s["type"] == "scenario"],
            "sopSections": [s for s in sources if s["type"] == "machine"],
            "generalControls": [s for s in sources if s["type"] == "general"],
        },
        "insufficientInformation": not sufficient,
        "routingNote": f"Answered for {machine.code}, the first machine named." if multiple else None,
        "elapsedSeconds": round(time.monotonic() - started, 2),
        "timingsMs": timings,
    }
