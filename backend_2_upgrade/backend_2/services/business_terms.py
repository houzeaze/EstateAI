"""Real-estate vocabulary hints; live PostgreSQL schema remains authoritative."""
import re
from difflib import SequenceMatcher

BUSINESS_TERMS = [
    {"model": "ManualLead", "aliases": ["calling data", "calling records", "manual entries", "manual leads"], "description": "Manually captured lead records."},
    {"model": "LeadCallLog", "aliases": ["call history", "call logs", "calling history", "call activity"], "description": "Individual call activity and call outcomes."},
    {"model": "Lead", "aliases": ["lead", "leads", "lead information", "lead details", "customer leads", "lead records", "lead conversion", "conversion trend", "converted leads"], "description": "Main lead records; verify status and booking definitions in the live schema."},
    {"model": "BookedLog", "aliases": ["booking", "bookings", "booked", "booking amount", "bookings count"], "description": "Candidate booking log; verify exact columns and duplicate/cancellation rules."},
    {"model": "FunnelLog", "aliases": ["funnel", "funnel stage", "stage progression", "lead funnel"], "description": "Lead funnel activity and stage history records."},
    {"model": "User", "aliases": ["employee", "employees", "staff", "employee details", "staff information", "user details", "employees", "employee performance", "sales executives"], "description": "Company user and employee information."},
    {"model": "Project", "aliases": ["project", "projects", "project information", "property projects", "project details", "projects"], "description": "Real-estate project information."},
]


def _normalise_text(value: str) -> str:
    value = value.lower().replace("'", "")
    return re.sub(r"[^\w]+", " ", value, flags=re.UNICODE).strip()


def _fuzzy_phrase_present(question: str, alias: str) -> bool:
    q_words = _normalise_text(question).split()
    a_words = _normalise_text(alias).split()
    if not a_words or len(q_words) < len(a_words):
        return False
    width = len(a_words)
    for start in range(len(q_words) - width + 1):
        candidate = " ".join(q_words[start:start + width])
        target = " ".join(a_words)
        ratio = SequenceMatcher(None, candidate, target).ratio()
        threshold = 0.78 if len(a_words) == 1 else 0.86
        if candidate == target or ratio >= threshold:
            return True
    return False


def get_business_context(question: str) -> str:
    matched = []
    for item in BUSINESS_TERMS:
        aliases = [alias for alias in item["aliases"] if _fuzzy_phrase_present(question, alias)]
        if aliases:
            matched.append((item, aliases))
    if not matched:
        return "No direct business-term match. Interpret the wording using conversation context and the live schema."

    lines = [
        "Possible business terminology matches (hints only; verify against live schema):"
    ]
    for item, aliases in matched:
        lines.append(
            f"- Candidate table: {item['model']}; matched terms: {', '.join(aliases)}; meaning: {item['description']}"
        )
    return "\n".join(lines)
