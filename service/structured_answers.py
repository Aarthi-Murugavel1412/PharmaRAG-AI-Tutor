"""Answer unambiguous limit lookups from structured SOP limit lines."""

import re
from decimal import Decimal

LOOKUP = re.compile(
    r"^\s*what (?:is|are) (?:the )?(.+?) (?:limit|limits|range)"
    r"(?: (?:in|for|on) (?:the )?[\w -]+)?\??\s*$", re.IGNORECASE,
)
MAINTAIN_LOOKUP = re.compile(r"^\s*what (.+?) should i maintain\??\s*$", re.I)
EXPLAINED_LOOKUP = re.compile(
    r"\bwhat (?:is|are) (?:the )?(.+?) (?:limit|limits|range)"
    r"(?: (?:in|for|on) (?:the )?[\w -]+)?\s*,?\s+"
    r"and how should i interpret (?:the )?stated operating limit\??\s*$", re.I,
)
BOUND = re.compile(r"^-\s*(.+?)[, ]+?(minimum|maximum)\s*\(([^)]+)\)\s*:\s*([+-]?\d+(?:\.\d+)?)\s*$", re.I)
LIMIT = re.compile(r"^-\s*(.+?)\s+limit\s*\(([^)]+)\)\s*:\s*([+-]?\d+(?:\.\d+)?)\s*$", re.I)


def find_limit_answer(question: str, sections: list[dict]) -> str | None:
    """Return a quoted fact only when one named parameter has clear values."""
    match = (LOOKUP.fullmatch(question) or MAINTAIN_LOOKUP.fullmatch(question)
             or EXPLAINED_LOOKUP.search(question))
    if not match:
        return None
    terms = set(re.findall(r"[a-z0-9]+", match.group(1).lower()))
    if not terms:
        return None
    groups = {}
    for section in sections:
        heading = (section.get("metadata", {}).get("section_heading") or "").lower()
        if "operating limits" not in heading:
            continue
        for line in (section.get("text") or "").splitlines():
            bound, limit = BOUND.fullmatch(line.strip()), LIMIT.fullmatch(line.strip())
            if bound:
                label, kind, unit, value = bound.groups()
            elif limit:
                label, unit, value = limit.groups()
                kind = "limit"
            else:
                continue
            label = label.strip()
            if not terms.issubset(set(re.findall(r"[a-z0-9]+", label.lower()))):
                continue
            key = (label.casefold(), unit.strip())
            group = groups.setdefault(key, {"label": label, "values": {}})
            group["values"].setdefault(kind.lower(), set()).add(value)
    if len(groups) != 1:
        return None
    (_, unit), group = next(iter(groups.items()))
    values = group["values"]
    if any(len(items) != 1 for items in values.values()):
        return None
    values = {kind: next(iter(items)) for kind, items in values.items()}
    suffix = "%" if unit == "%" else " " + unit
    if "minimum" in values and "maximum" in values:
        low, high = values["minimum"], values["maximum"]
        if Decimal(low) > Decimal(high):
            return None
        return f"{group['label']} operating range: {low}–{high}{suffix}."
    if "limit" in values and len(values) == 1:
        return f"{group['label']} limit: {values['limit']}{suffix}."
    return None
