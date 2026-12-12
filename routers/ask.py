
"""POST /ask + conversation history endpoints for EstateAI."""

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException

from ai.sql_generator import generate_sql
from database import get_db, get_history_db
from schemas import QuestionRequest

from services.chat_history import (
    delete_conversation,
    ensure_conversation,
    get_conversation_messages,
    get_recent_history,
    list_conversations,
    save_message,
)

from services.db_schema import get_database_schema
from services.sql_executor import execute_read_only_query


router = APIRouter(tags=["ask"])
logger = logging.getLogger(__name__)


def _answer_from_rows(data: list[dict], metrics: dict) -> str:
    total_records = metrics.get("total_records", len(data))

    if total_records == 0 or not data:
        return (
            "I couldn't find matching records in the CRM for that question. "
            "You can try a different date range or wording."
        )

    if total_records == 1 and len(data) == 1 and len(data[0]) == 1:
        key, value = next(iter(data[0].items()))
        return f"The result is **{value}** ({key.replace('_', ' ')})."

    page = metrics.get("page", 1)
    total_pages = metrics.get("total_pages", 1)
    message = (
        f"I found {total_records} matching record"
        f"{'s' if total_records != 1 else ''}."
    )
    if total_pages > 1:
        message += f" Showing page {page} of {total_pages}."

    return message + " I've included the database results below."


@router.post("/ask")
def ask_question(
    request: QuestionRequest,
    db=Depends(get_db),
    write_db=Depends(get_history_db),
):

    conversation_id = request.conversation_id or str(uuid.uuid4())

    ensure_conversation(
        write_db,
        conversation_id,
        request.question,
    )

    db_history = get_recent_history(
        write_db,
        conversation_id,
        limit=8,
    )

    history = db_history or [
        item.model_dump() for item in request.history
    ]

    save_message(
        write_db,
        conversation_id,
        "user",
        request.question,
    )

    try:
        # Existing PostgreSQL + Gemini analytics pipeline
        schema = get_database_schema(db)

        print("\n========== VISIT-RELATED SCHEMA ==========")

        for line in schema.splitlines():
             if any(word in line.lower() for word in [
                "visit", "date", "leadcalllog", "manuallead"
    ]):
                print(line)

        print("==========================================\n")

        plan = generate_sql(
            request.question,
            schema,
            history=history,
        )

        print("\n========== ESTATEAI GENERATED SQL ==========")
        print(plan.get("sql"))
        print("============================================\n")

        logger.info("ESTATEAI GENERATED SQL:\n%s", plan.get("sql"))
        logger.info("ESTATEAI REQUESTED PAGE: %s", request.page)
        logger.info("ESTATEAI PAGE SIZE: %s", request.page_size)

        

        if plan.get("needs_clarification"):

            answer_text = plan["clarification"]

            metrics = {
                "records_returned": 0,
                "truncated": False,
            }

            save_message(
                write_db,
                conversation_id,
                "assistant",
                answer_text,
                data=[],
                metrics=metrics,
            )

            return {
                "conversation_id": conversation_id,
                "answer": answer_text,
                "metrics": metrics,
                "data": [],
                "intent": "clarification",
            }

        query_result = execute_read_only_query(
    db,
    plan["sql"],
    page=request.page,
    page_size=request.page_size,
    result_limit=plan.get("result_limit"),
)

        data = query_result["data"]
        metrics = query_result["metrics"]
        answer_text = _answer_from_rows(data, metrics)

        save_message(
            write_db,
            conversation_id,
            "assistant",
            answer_text,
            data=data,
            metrics=metrics,
        )

        return {
            "conversation_id": conversation_id,
            "answer": answer_text,
            "metrics": metrics,
            "data": data,
            "intent": "analytics_query",
        }

    except HTTPException:
        raise

    except Exception as error:

        logger.exception("EstateAI analytics request failed.")
        

        message = (
            "EstateAI couldn't complete that request right now. "
            "Please try again in a moment."
        )

        error_text = str(error).lower()

        if "api key" in error_text or "api_key_invalid" in error_text:
            message = (
                "EstateAI's AI service is not configured correctly. "
                "Please contact your administrator."
            )

        raise HTTPException(
            status_code=503,
            detail=message,
        ) from error


# -----------------------------------------
# Conversation history endpoints
# -----------------------------------------

@router.get("/conversations")
def get_conversations(
    user_id: str | None = None,
    write_db=Depends(get_history_db),
):

    return {
        "conversations": list_conversations(
            write_db,
            user_id=user_id,
        )
    }


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: str,
    write_db=Depends(get_history_db),
):

    return {
        "conversation_id": conversation_id,
        "messages": get_conversation_messages(
            write_db,
            conversation_id,
        ),
    }


@router.delete("/conversations/{conversation_id}")
def remove_conversation(
    conversation_id: str,
    write_db=Depends(get_history_db),
):

    delete_conversation(
        write_db,
        conversation_id,
    )

    return {
        "deleted": True,
        "conversation_id": conversation_id,
    }
