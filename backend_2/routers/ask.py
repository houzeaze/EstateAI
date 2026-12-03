
"""POST /ask: natural-language question -> SQL -> rows."""

from fastapi import APIRouter, Depends, HTTPException

from ai.sql_generator import generate_sql
from database import get_db
from schemas import QuestionRequest
from services.db_schema import get_database_schema
from services.sql_executor import execute_read_only_query
from services.business_terms import get_business_context

router = APIRouter(tags=["ask"])


def format_database_answer(data, truncated=False):
    """Create an answer using only actual PostgreSQL results."""

    if not data:
        return "No matching records were found in your database."

    # A single-column aggregate result, such as COUNT(*).
    if len(data) == 1 and len(data[0]) == 1:
        key, value = next(iter(data[0].items()))

        if isinstance(value, (int, float)) and not isinstance(value, bool):
            formatted_value = f"{value:,}"
        else:
            formatted_value = str(value)

        return (
            f"Your database returned {key}: {formatted_value}."
        )

    # A single result row with multiple calculated values.
    if len(data) == 1:
        return (
            "Your database returned one result row. "
            "See the values below."
        )

    # Multiple actual database rows.
    if truncated:
        return (
            f"Showing the first {len(data):,} result rows. "
            "More matching records may exist."
        )

    return (
        f"Your database returned {len(data):,} matching result rows."
    )


@router.post("/ask")
def ask_question(request: QuestionRequest, db=Depends(get_db)):

    try:
        # Step 1: Verify the connected PostgreSQL database.
        db_info = db.execute("""
            SELECT
                current_database() AS database_name,
                current_schema() AS schema_name
        """).fetchone()

        print("CONNECTED DATABASE:", db_info)

        # Step 2: Retrieve the actual database schema.
        schema = get_database_schema(db)

        # Step 3: Retrieve relevant business terminology.
        business_context = get_business_context(request.question)

        schema_with_context = f"""
DATABASE SCHEMA:
{schema}

BUSINESS TERMINOLOGY:
{business_context}
"""

        # Step 4: Ask Gemini to generate PostgreSQL SQL.
        result = generate_sql(
            request.question,
            schema_with_context
        )

        print("USER QUESTION:", request.question)
        print("GENERATED SQL:", result.get("sql"))

        # Step 5: Handle clarification requests.
        if result.get("needs_clarification"):
            return {
                "answer": (
                    result.get("clarification")
                    or "Please clarify your question."
                ),
                "metrics": {},
                "data": [],
            }

        # Step 6: Execute SQL against PostgreSQL.
        query_result = execute_read_only_query(
            db,
            result.get("sql")
        )

        data = query_result["data"]
        truncated = query_result["truncated"]

        print("DATABASE ROW COUNT:", len(data))
        print("QUERY TRUNCATED:", truncated)

        # Step 7: Generate an answer from actual query results.
        answer = format_database_answer(data, truncated)

        # Step 8: Return the actual PostgreSQL results.
        return {
            "answer": answer,
            "metrics": {
                "records_returned": len(data),
                "truncated": truncated,
            },
            "data": data,
        }

    except HTTPException:
        raise

    except Exception as error:
        print("Analytics error:", repr(error))

        raise HTTPException(
            status_code=500,
            detail="Unable to process the analytics question.",
        )
