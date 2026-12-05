"""POST /ask: conversational question -> Gemini SQL plan -> read-only rows."""
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException

from ai.sql_generator import generate_sql
from database import get_db
from schemas import QuestionRequest
from services.db_schema import get_database_schema
from services.sql_executor import execute_read_only_query

router = APIRouter(tags=["ask"])
logger = logging.getLogger(__name__)


def _answer_from_rows(data: list[dict], truncated: bool) -> str:
    if not data:
        return "I couldn't find matching records in the CRM for that question. You can try a different date range or wording."
    if len(data) == 1 and len(data[0]) == 1:
        key, value = next(iter(data[0].items()))
        return f"The result is **{value}** ({key.replace('_', ' ')})."
    message = f"I found {len(data)} matching result{'s' if len(data) != 1 else ''}."
    if truncated:
        message += " The result set was capped, so there may be more records."
    return message + " I've included the database results below."


@router.post("/ask")
def ask_question(request: QuestionRequest, db=Depends(get_db)):
    conversation_id = request.conversation_id or str(uuid.uuid4())
    history = [item.model_dump() for item in request.history]

    try:
        schema = get_database_schema(db)
        plan = generate_sql(request.question, schema, history=history)

        if plan.get("needs_clarification"):
            return {
                "conversation_id": conversation_id,
                "answer": plan["clarification"],
                "metrics": {"records_returned": 0, "truncated": False},
                "data": [],
                "intent": "clarification",
            }

        query_result = execute_read_only_query(db, plan["sql"])
        data = query_result["data"]
        return {
            "conversation_id": conversation_id,
            "answer": _answer_from_rows(data, query_result["truncated"]),
            "metrics": {
                "records_returned": len(data),
                "truncated": query_result["truncated"],
            },
            "data": data,
            "intent": "analytics_query",
        }

    except HTTPException:
        raise
    except Exception as error:
        # Log only the exception class; provider/DB exception text can contain
        # connection details and must not be copied into application logs.
        logger.error("EstateAI analytics request failed (%s).", type(error).__name__)
        # Do not expose provider internals, SQL, schema or credentials to CRM users.
        message = "EstateAI couldn't complete that request right now. Please try again in a moment."
        if "api key" in str(error).lower() or "api_key_invalid" in str(error).lower():
            message = "EstateAI's AI service is not configured correctly. Please contact your administrator."
        raise HTTPException(status_code=503, detail=message) from error
