"""Business-language hints for EstateAI.
These hints help interpret employee questions.
The live PostgreSQL schema remains the source of truth.
"""

import re

BUSINESS_TERMS = [
    {
        "model": "ManualLead",
        "aliases": [
            "calling data",
            "calling records",
            "manual entries",
            "manual leads",
        ],
        "description": "Manually captured lead records.",
    },
    {
        "model": "LeadCallLog",
        "aliases": [
            "call history",
            "call logs",
            "calling history",
            "call activity",
        ],
        "description": "Individual call activity and call outcomes.",
    },
    {
        "model": "Lead",
        "aliases": [
            "lead information",
            "lead details",
            "customer leads",
            "lead records",
            "lead conversion",
            "conversion trend",
            "converted leads",
        ],
        "description": (
            "Main lead records (verify status/booking columns in the live "
            "schema before defining conversion or booking metrics)."
        ),
    },
    {
        "model": "BookedLog",
        "aliases": [
            "booking",
            "bookings",
            "booked",
            "booking amount",
            "bookings count",
        ],
        "description": (
            "Candidate booking log table; verify exact columns, status, and "
            "duplicate/cancellation rules in the live schema."
        ),
    },
    {
        "model": "FunnelLog",
        "aliases": [
            "funnel",
            "funnel stage",
            "stage progression",
            "lead funnel",
        ],
        "description": "Lead funnel activity and stage history records.",
    },
    {
        "model": "User",
        "aliases": [
            "employee details",
            "staff information",
            "user details",
            "employees",
            "employee performance",
            "sales executives",
        ],
        "description": "Company user and employee information.",
    },
    {
        "model": "Project",
        "aliases": [
            "project information",
            "property projects",
            "project details",
            "projects",
        ],
        "description": "Real-estate project information.",
    },
]


def _normalise_text(value: str) -> str:
    """Normalise whitespace to make phrase matching more reliable."""
    return re.sub(r"\s+", " ", value.strip().lower())


def _alias_pattern(alias: str) -> re.Pattern:
    """Match a complete phrase, allowing flexible whitespace."""
    words = _normalise_text(alias).split()
    phrase = r"\s+".join(re.escape(word) for word in words)

    return re.compile(
        rf"(?<!\w){phrase}(?!\w)",
        re.IGNORECASE,
    )


def get_business_context(question: str) -> str:
    """Return relevant business terminology hints for the AI prompt."""

    normalised_question = _normalise_text(question)
    matched_models = {}

    for item in BUSINESS_TERMS:
        matched_aliases = []

        for alias in item["aliases"]:
            if _alias_pattern(alias).search(normalised_question):
                matched_aliases.append(alias)

        if matched_aliases:
            model = item["model"]

            if model not in matched_models:
                matched_models[model] = {
                    "aliases": [],
                    "description": item["description"],
                }

            matched_models[model]["aliases"].extend(matched_aliases)

    if not matched_models:
        return (
            "No specific business terminology was matched. "
            "Use the live PostgreSQL schema to interpret the question."
        )

    context_parts = [
        "BUSINESS TERMINOLOGY HINTS:",
        (
            "The following are possible business concepts and candidate "
            "tables based on the employee's wording."
        ),
        (
            "These hints are NOT a replacement for the live database schema. "
            "Use only tables, columns and relationships that actually exist "
            "in the supplied PostgreSQL schema."
        ),
    ]

    for model, details in matched_models.items():
        aliases = ", ".join(sorted(set(details["aliases"])))

        context_parts.append(
            f"- Employee terms: {aliases}\n"
            f"  Candidate table: {model}\n"
            f"  Meaning: {details['description']}"
        )

    return "\n".join(context_parts)