"""Semantic real-estate vocabulary hints grounded by the live database schema.

These matches help Gemini interpret employee wording. They are NOT business
rules and must never be treated as proof that a particular table defines a
metric. Candidate tables are explicitly labelled as candidates to verify.
"""
import re
from difflib import SequenceMatcher

# Keep table candidates only where the existing project already has a known
# candidate. Concepts such as sales, revenue and site visits deliberately do
# not point to a table because their definitions must be verified in PostgreSQL.
BUSINESS_TERMS = [
    {
        "concept": "lead_records",
        "model": "Lead",
        "aliases": [
            "lead", "leads", "lead information", "lead details",
            "customer leads", "lead records", "leeds", "leadss", "prospect", "prospects",
            "enquiry", "enquiries", "inquiry", "inquiries",
        ],
        "description": (
            "Main lead records. Verify the correct lead status, date field, "
            "and distinct-count definition in the live schema."
        ),
    },
    {
        "concept": "booking_records",
        "model": "BookedLog",
        "aliases": [
            "booking", "bookings", "booked", "booking amount",
            "bookings count", "units booked", "deal booked", "deals booked",
        ],
        "description": (
            "Candidate booking log. Verify exact columns, duplicate events, "
            "cancellations and the meaning of a completed booking."
        ),
    },
    {
        "concept": "call_activity",
        "model": "LeadCallLog",
        "aliases": [
            "call", "calls", "call history", "call logs", "calling history",
            "call activity", "follow up calls", "followup calls",
            "telecalling", "telecaller calls",
        ],
        "description": "Individual call activity and call outcomes; verify available call fields.",
    },
    {
        "concept": "manual_lead_records",
        "model": "ManualLead",
        "aliases": [
            "calling data", "calling records", "manual entries", "manual leads",
        ],
        "description": "Candidate manually captured lead records; verify their relationship to Lead.",
    },
    {
        "concept": "lead_funnel_activity",
        "model": "FunnelLog",
        "aliases": [
            "funnel", "funnel stage", "stage progression", "lead funnel",
            "lead stages",
        ],
        "description": "Lead funnel activity and stage history; do not assume each row is a unique lead.",
    },
    {
        "concept": "employee_entities",
        "model": "User",
        "aliases": [
            "employee", "employees", "staff", "team member", "team members",
            "employee details", "staff information", "user details",
            "employee performance", "staff performance", "team performance",
            "telecaller", "telecallers", "sales executive", "sales executives",
        ],
        "description": "Candidate company user/employee records; resolve names using actual database values.",
    },
    {
        "concept": "project_entities",
        "model": "Project",
        "aliases": [
            "project", "projects", "project information", "property projects",
            "project details", "real estate project",
        ],
        "description": "Candidate real-estate project records; resolve names using actual database values.",
    },
    {
        "concept": "sales_or_revenue_metric",
        "aliases": [
            "sales", "sale", "revenue", "sales amount", "total sold",
            "business generated", "sales kitni hui", "kitni sale hui",
        ],
        "description": (
            "Sales/revenue is a requested business metric, not a table name. "
            "Determine its definition from verified schema and business rules; "
            "do not automatically equate it with booking count or booking amount."
        ),
    },
    {
        "concept": "site_visit_metric",
        "aliases": [
            "site visit", "site visits", "property visit", "property visits",
            "site visit count", "visits scheduled", "visits completed",
        ],
        "description": (
            "Site visits are a requested activity/metric. Discover the actual "
            "source and distinguish scheduled from completed visits if supported."
        ),
    },
    {
        "concept": "conversion_metric",
        "aliases": [
            "conversion", "conversions", "conversion rate", "lead conversion",
            "converted leads", "conversion percentage",
        ],
        "description": (
            "Conversion is a derived metric. Verify numerator, denominator, "
            "date basis and status definition before calculating it."
        ),
    },
    {
        "concept": "lead_source_dimension",
        "aliases": [
            "lead source", "lead sources", "source of leads", "where leads came from",
            "marketing source", "campaign source",
        ],
        "description": "Lead source is a requested dimension; identify its actual column and valid values from the live schema.",
    },
    {
        "concept": "performance_analysis",
        "aliases": [
            "performance", "performing", "best performing", "doing best",
            "best chal raha", "best chal rahi", "performance report",
        ],
        "description": (
            "The user is asking for a performance analysis. Identify the "
            "entity and requested metric from the question, conversation and schema; "
            "do not assume what 'best' means."
        ),
    },

    {
        "concept": "next_call_date_dimension",
        "aliases": [
            "next call date", "next call", "next follow up", "next followup",
            "next follow up date", "next followup date", "follow up date", "followup date", "next call schedule", "next call scheduled","followups"
        ],
        "description": (
            "Next call date is a requested dimension; identify its actual column "
            "and valid values from the live schema."
            "does not assume what 'next call date' means."
            "use the next call date column from the lead table to find the next call date."
            "when the user asks about the today's total followups, it means the total followups for today with current date ."
        ),
    }
]


def _normalise_text(value: str) -> str:
    """Normalize punctuation and spacing without changing the user's source text."""
    value = value.lower().replace("'", "")
    return re.sub(r"[^\w]+", " ", value, flags=re.UNICODE).strip()


def _alias_similarity(question_words: list[str], alias: str) -> float:
    alias_words = _normalise_text(alias).split()
    if not alias_words or len(question_words) < len(alias_words):
        return 0.0

    target = " ".join(alias_words)
    best = 0.0
    width = len(alias_words)
    for start in range(len(question_words) - width + 1):
        candidate = " ".join(question_words[start:start + width])
        score = SequenceMatcher(None, candidate, target).ratio()
        best = max(best, score)
        if score == 1.0:
            break

    # A slightly stricter threshold for phrases reduces accidental matches.
    threshold = 0.84 if width == 1 else 0.86
    return best if best >= threshold else 0.0


def find_business_term_matches(question: str) -> list[dict]:
    """Return semantic hints and text-similarity scores, never factual claims."""
    words = _normalise_text(question).split()
    matches = []

    for item in BUSINESS_TERMS:
        matched_aliases = []
        best_score = 0.0
        for alias in item["aliases"]:
            score = _alias_similarity(words, alias)
            if score:
                matched_aliases.append(alias)
                best_score = max(best_score, score)

        if matched_aliases:
            matches.append({
                "concept": item["concept"],
                "model": item.get("model"),
                "matched_aliases": matched_aliases,
                "similarity_score": round(best_score, 3),
                "description": item["description"],
            })

    return sorted(matches, key=lambda match: match["similarity_score"], reverse=True)


def get_business_context(question: str) -> str:
    """Build cautious terminology context for the existing Gemini SQL prompt."""
    matches = find_business_term_matches(question)
    if not matches:
        return (
            "No direct business-term match. Interpret the wording using "
            "conversation context and the live schema; do not guess a metric or table."
        )

    lines = [
        "Possible semantic business-concept matches (hints only; not verified facts):"
    ]
    for match in matches:
        line = (
            f"- Concept: {match['concept']}; matched wording: "
            f"{', '.join(match['matched_aliases'])}; meaning: {match['description']}"
        )
        if match["model"]:
            line += (
                f" Candidate table to verify against the live schema: {match['model']}."
            )
        else:
            line += " No table is preselected; discover the source from the live schema."
        lines.append(line)

    lines.append(
        "Do not treat text-similarity scores or terminology matches as proof "
        "of entity identity, metric definitions, table relationships or business rules."
    )
    return "\n".join(lines)
