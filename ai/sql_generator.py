
"""Natural-language question + context -> validated SQL plan."""

import json
import re
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from ai.client import generate
from ai.prompts import sql_prompt
from config import MAX_RESULT_ROWS
from services.business_terms import get_business_context

IST = timezone(timedelta(hours=5, minutes=30))


def _parse_json_response(text: str) -> dict:
    cleaned = text.strip()

    cleaned = re.sub(
        r"\A```(?:json)?\s*|\s*```\Z",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip()

    try:
        result = json.loads(cleaned)

    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")

        if start < 0 or end <= start:
            raise ValueError(
                "Gemini returned invalid JSON for the SQL plan."
            )

        result = json.loads(cleaned[start:end + 1])

    if not isinstance(result, dict):
        raise ValueError("Gemini returned an invalid SQL plan.")

    return result


def generate_sql(
    question: str,
    schema: str,
    history: list[dict] | None = None,
) -> dict:

    today = datetime.now(IST).date()

    business_context = get_business_context(question)

    prompt = sql_prompt(
        question=question,
        schema=schema,
        today=today,
        business_context=business_context,
        history=history or [],
    )

    result = _parse_json_response(
        generate(
            prompt,
            response_mime_type="application/json",
            temperature=0,
        )
    )

    if result.get("needs_clarification") is True:
        return {
            "needs_clarification": True,
            "clarification": str(
                result.get("clarification")
                or "What would you like me to clarify?"
            ),
            "sql": None,
            "result_limit": None,
        }

    sql = result.get("sql")

    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("Gemini did not generate a SQL query.")

    result_limit = result.get("result_limit")

    if result_limit is not None:
        if (
            type(result_limit) is not int
            or result_limit < 1
            or result_limit > MAX_RESULT_ROWS
        ):
            raise ValueError(
                "Gemini returned an invalid business result limit."
            )

    return {
        "needs_clarification": False,
        "clarification": None,
        "sql": sql.strip(),
        "result_limit": result_limit,
    }
