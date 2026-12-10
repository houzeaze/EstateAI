
"""Validates and executes read-only SQL with exact counts and pagination."""

import re
from collections.abc import Mapping


import psycopg
import sqlglot
from sqlglot import exp
from fastapi import HTTPException

from config import MAX_RESULT_ROWS, QUERY_TIMEOUT

import logging

logger = logging.getLogger(__name__)


DEFAULT_PAGE_SIZE = 25

FORBIDDEN_SQL = re.compile(
    r"\b(insert|update|delete|merge|drop|alter|create|truncate|grant|revoke|copy"
    r"|vacuum|pg_sleep|pg_read_file|pg_ls_dir|lo_import|lo_export"
    r"|dblink|set_config)\b"
    r"|\bpg_\w+|\binformation_schema\b|--|/\*",
    re.IGNORECASE,
)


def _clean_sql(sql) -> str:
    if not isinstance(sql, str) or not sql.strip():
        raise HTTPException(
            status_code=400,
            detail="Gemini did not generate a valid SQL query.",
        )

    return re.sub(
        r"\A```(?:sql)?\s*|\s*```\Z",
        "",
        sql.strip(),
        flags=re.IGNORECASE,
    ).strip()


def _parse_sql(sql: str) -> exp.Expression:
    """Parse one PostgreSQL SELECT statement."""

    if ";" in sql:
        raise HTTPException(
            status_code=400,
            detail="Multiple SQL statements are not permitted.",
        )

    if FORBIDDEN_SQL.search(sql):
        raise HTTPException(
            status_code=400,
            detail="This query contains operations that are not permitted.",
        )

    try:
        statements = sqlglot.parse(sql, read="postgres")

    except sqlglot.errors.ParseError as error:
        raise HTTPException(
            status_code=400,
            detail="Gemini generated invalid SQL. Please try again.",
        ) from error

    if len(statements) != 1 or statements[0] is None:
        raise HTTPException(
            status_code=400,
            detail="Exactly one SQL statement is permitted.",
        )

    tree = statements[0]

    if not isinstance(tree, exp.Select):
        raise HTTPException(
            status_code=400,
            detail="Only SELECT queries are permitted.",
        )

    if tree.find(exp.Into):
        raise HTTPException(
            status_code=400,
            detail="Creating tables is not permitted.",
        )

    if tree.find(exp.Lock):
        raise HTTPException(
            status_code=400,
            detail="Locking rows is not permitted.",
        )

    # The backend, not Gemini, controls pagination.
    if tree.args.get("limit") is not None or tree.args.get("offset") is not None:
        raise HTTPException(
            status_code=400,
            detail=(
                "SQL must not contain LIMIT or OFFSET. "
                "Pagination is controlled by EstateAI."
            ),
        )

    return tree


def _is_scalar_aggregate(tree: exp.Expression) -> bool:
    """Detect aggregate-only SELECT queries without GROUP BY."""

    if tree.args.get("group") is not None:
        return False

    aggregate_pattern = re.compile(
        r"\b(count|sum|avg|min|max|array_agg|string_agg|"
        r"json_agg|jsonb_agg|bool_and|bool_or|stddev|variance)"
        r"\s*\(",
        re.IGNORECASE,
    )

    sql = tree.sql(dialect="postgres")

    # Window aggregates are not scalar aggregate queries.
    if re.search(r"\bOVER\s*\(", sql, re.IGNORECASE):
        return False

    return bool(aggregate_pattern.search(sql))


def _validate_pagination(page: int, page_size: int) -> None:

    if isinstance(page, bool) or not isinstance(page, int) or page < 1:
        raise HTTPException(
            status_code=400,
            detail="Page must be a positive integer.",
        )

    if (
        isinstance(page_size, bool)
        or not isinstance(page_size, int)
        or not 1 <= page_size <= MAX_RESULT_ROWS
    ):
        raise HTTPException(
            status_code=400,
            detail=f"Page size must be between 1 and {MAX_RESULT_ROWS}.",
        )


def _apply_deterministic_order(tree: exp.Expression) -> None:
    """
    Append selected-column positions as tie-breakers.

    This makes distinct output rows deterministic without guessing
    primary keys or database relationships.
    """

    if not isinstance(tree, exp.Select):
        raise HTTPException(
            status_code=400,
            detail="Unsupported SQL structure for pagination.",
        )

    projections = tree.expressions

    if not projections or any(
        isinstance(projection, exp.Star)
        or projection.find(exp.Star) is not None
        for projection in projections
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "Paginated queries must explicitly select their columns "
                "to support deterministic ordering."
            ),
        )

    order = tree.args.get("order")

    existing = list(order.expressions) if order else []

    # Append all selected columns as deterministic tie-breakers.
    for position in range(1, len(projections) + 1):
        existing.append(
            exp.Ordered(
                this=exp.Literal.number(position),
            )
        )

    if order is None:
        order = exp.Order(expressions=existing)
        tree.set("order", order)

    else:
        order.set("expressions", existing)


def _apply_limit_offset(
    tree: exp.Expression,
    limit: int,
    offset: int,
) -> exp.Expression:

    tree.set(
        "limit",
        exp.Limit(
            expression=exp.Literal.number(limit),
        ),
    )

    if offset:
        tree.set(
            "offset",
            exp.Offset(
                expression=exp.Literal.number(offset),
            ),
        )

    return tree


def _get_first_value(row):
    if isinstance(row, Mapping):
        return next(iter(row.values()))

    return row[0]


def _get_metrics(total_records: int, page: int, page_size: int) -> dict:

    total_pages = (
        (total_records + page_size - 1) // page_size
        if total_records
        else 0
    )

    records_returned = min(
        page_size,
        max(0, total_records - ((page - 1) * page_size)),
    )

    return {
        "total_records": total_records,
        "records_returned": records_returned,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "has_more": page < total_pages,
    }


def execute_read_only_query(
    db,
    sql,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    result_limit: int | None = None,
) -> dict:
    """
    Execute read-only PostgreSQL analytics SQL.

    Scalar aggregates:
        Execute completely without pagination.

    Detail and grouped queries:
        Count matching output rows and retrieve one page.

    Top-N queries:
        Apply result_limit separately from page_size.
    """

    sql = _clean_sql(sql)

    _validate_pagination(page, page_size)

    if result_limit is not None:
        if (
            isinstance(result_limit, bool)
            or not isinstance(result_limit, int)
            or not 1 <= result_limit <= MAX_RESULT_ROWS
        ):
            raise HTTPException(
                status_code=400,
                detail="Invalid business result limit.",
            )

    tree = _parse_sql(sql)

    try:
        # Configure timeout for this transaction only.
        db.execute(
            "SELECT set_config('statement_timeout', %s, true)",
            (QUERY_TIMEOUT,),
        )

        db.execute("SET LOCAL TIME ZONE 'Asia/Kolkata'")

        # Scalar aggregates must not be paginated.
        if _is_scalar_aggregate(tree):

            if result_limit is not None:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "A scalar aggregate cannot have a top-N "
                        "business result limit."
                    ),
                )

            rows = db.execute(sql).fetchall()

            return {
                "data": rows,
                "truncated": False,
                "metrics": {
                    "total_records": len(rows),
                    "records_returned": len(rows),
                    "page": 1,
                    "page_size": page_size,
                    "total_pages": 1 if rows else 0,
                    "has_more": False,
                },
            }

        # # Preserve the original query for counting.
        # count_tree = tree.copy()

        # # Ordering is unnecessary for counting.
        # count_tree.set("order", None)

        # # Apply top-N to the logical result set, not to its source rows.
        # if result_limit is not None:
        #     count_tree.set(
        #         "limit",
        #         exp.Limit(
        #             expression=exp.Literal.number(result_limit),
        #         ),
        #     )

        # Count every row matching the original query.
        # Pagination must never restrict the total count.
        count_tree = tree.copy()

        # Ordering is unnecessary for counting.
        count_tree.set("order", None)

        # Count every row matching the original query.
        # Pagination must never restrict the total count.
        count_tree = tree.copy()
        count_tree.set("order", None)

        count_sql = (
            "SELECT COUNT(*) "
            f"FROM ({count_tree.sql(dialect='postgres')}) "
            "AS estateai_count"
        )

        count_row = db.execute(count_sql).fetchone()
        logger.info("ESTATEAI COUNT SQL:\n%s", count_sql)

        raw_total_records = int(_get_first_value(count_row))
        total_records = (
            min(raw_total_records, result_limit)
            if result_limit is not None
            else raw_total_records
        )

        # Prepare the page query independently.
        page_tree = tree.copy()
        _apply_deterministic_order(page_tree)

        offset = (page - 1) * page_size
        effective_limit = page_size

        # Respect explicit top-N only when requested.
        if result_limit is not None:
            effective_limit = min(
                page_size,
                max(0, result_limit - offset),
            )

        if effective_limit == 0 or offset >= total_records:
            rows = []
        else:
            _apply_limit_offset(
                page_tree,
                effective_limit,
                offset,
            )
            page_sql = page_tree.sql(dialect="postgres")
            rows = db.execute(page_sql).fetchall()

        metrics = _get_metrics(
            total_records,
            page,
            page_size,
        )
        metrics["records_returned"] = len(rows)

        return {
            "data": rows,
            "truncated": metrics["has_more"],
            "metrics": metrics,
        }

        count_sql = (
            "SELECT COUNT(*) "
            f"FROM ({count_tree.sql(dialect='postgres')}) "
            "AS estateai_count"
        )

        count_row = db.execute(count_sql).fetchone()

        logger.info("ESTATEAI COUNT SQL:\n%s", count_sql)

        total_records = int(_get_first_value(count_row))

        # Prepare the page query independently.
        page_tree = tree.copy()

        _apply_deterministic_order(page_tree)

        offset = (page - 1) * page_size

        effective_limit = page_size

        # Respect top-N while allowing normal page sizes.
        if result_limit is not None:
            effective_limit = min(
                page_size,
                max(0, result_limit - offset),
            )

        if effective_limit == 0:
            rows = []

        else:
            _apply_limit_offset(
                page_tree,
                effective_limit,
                offset,
            )

            page_sql = page_tree.sql(dialect="postgres")

            rows = db.execute(page_sql).fetchall()

        metrics = _get_metrics(
            total_records,
            page,
            page_size,
        )

        metrics["records_returned"] = len(rows)

        return {
            "data": rows,
            "truncated": metrics["has_more"],
            "metrics": metrics,
        }

    except psycopg.errors.QueryCanceled as error:
        raise HTTPException(
            status_code=400,
            detail=(
                "The query took too long. "
                "Try a more specific question."
            ),
        ) from error
