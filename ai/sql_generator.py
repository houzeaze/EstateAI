
"""Generate PostgreSQL SQL from a natural-language question."""

import json
import re
from datetime import datetime, timedelta, timezone

from ai.client import generate
from ai.prompts import sql_prompt


IST = timezone(timedelta(hours=5, minutes=30))


def _parse_json_response(text: str) -> dict:
    """Parse and validate Ollama's JSON response."""

    if not text or not text.strip():
        raise ValueError("Ollama returned an empty response.")

    cleaned = text.strip()

    # Remove Markdown code fences if Ollama unexpectedly includes them.
    cleaned = re.sub(
        r"^```(?:json)?\s*|\s*```$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip()

    try:
        result = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Ollama returned invalid JSON: {exc.msg}"
        ) from exc

    if not isinstance(result, dict):
        raise ValueError(
            "Ollama response must be a JSON object."
        )

    return result


def generate_sql(question: str, schema: str) -> dict:
    """Generate SQL or request clarification from the user."""

    if not question or not question.strip():
        raise ValueError("Question cannot be empty.")

    if not schema or not schema.strip():
        raise ValueError(
            "Database schema is empty. Cannot generate SQL safely."
        )

    today = datetime.now(IST).date()

    prompt = sql_prompt(
        question.strip(),
        schema,
        today,
    )

    text = generate(
        prompt,
        response_mime_type="application/json",
        temperature=0,
    )

    result = _parse_json_response(text)

    # Handle clarification requests.
    if result.get("needs_clarification") is True:
        clarification = result.get("clarification")

        if not isinstance(clarification, str) or not clarification.strip():
            clarification = (
                "Could you clarify what information you want to see?"
            )

        return {
            "needs_clarification": True,
            "clarification": clarification.strip(),
            "sql": None,
        }

    # Validate generated SQL field.
    sql = result.get("sql")

    if not isinstance(sql, str) or not sql.strip():
        raise ValueError(
            "Ollama did not generate a valid SQL query."
        )

    return {
        "needs_clarification": False,
        "clarification": None,
        "sql": sql.strip(),
    }
