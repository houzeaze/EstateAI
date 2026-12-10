
"""SQLite-based conversation history for EstateAI."""

import json
import json
import uuid


def _make_title(question: str, max_len: int = 60) -> str:
    clean = " ".join(question.strip().split())
    return clean if len(clean) <= max_len else clean[:max_len - 1] + "…"


def ensure_conversation(
    db,
    conversation_id: str,
    first_question: str,
    user_id: str | None = None,
) -> None:
    db.execute(
        """
        INSERT INTO ai_conversations (id, user_id, title)
        VALUES (?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            updated_at = strftime(
                '%Y-%m-%d %H:%M:%f', 'now', '+5 hours', '+30 minutes'
            )
        """,
        (conversation_id, user_id, _make_title(first_question)),
    )


def save_message(
    db,
    conversation_id: str,
    role: str,
    content: str,
    data: list[dict] | None = None,
    metrics: dict | None = None,
) -> None:

    db.execute(
        """
        INSERT INTO ai_messages (
            conversation_id, role, content, data, metrics
        )
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            conversation_id,
            role,
            content,
            json.dumps(data, default=str) if data is not None else None,
            json.dumps(metrics, default=str) if metrics is not None else None,
        ),
    )

    db.execute(
        """
        UPDATE ai_conversations
        SET updated_at = strftime(
            '%Y-%m-%d %H:%M:%f', 'now', '+5 hours', '+30 minutes'
        )
        WHERE id = ?
        """,
        (conversation_id,),
    )


def get_recent_history(
    db,
    conversation_id: str,
    limit: int = 8,
) -> list[dict]:

    rows = db.execute(
        """
        SELECT role, content
        FROM ai_messages
        WHERE conversation_id = ?
        ORDER BY id DESC
        LIMIT ?
        """,
        (conversation_id, limit),
    ).fetchall()

    return [
        {"role": row["role"], "content": row["content"]}
        for row in reversed(rows)
    ]


def list_conversations(
    db,
    user_id: str | None = None,
    limit: int = 30,
) -> list[dict]:

    if user_id:
        rows = db.execute(
            """
            SELECT id, title, created_at, updated_at
            FROM ai_conversations
            WHERE user_id = ?
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()

    else:
        rows = db.execute(
            """
            SELECT id, title, created_at, updated_at
            FROM ai_conversations
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return [dict(row) for row in rows]


def get_conversation_messages(
    db,
    conversation_id: str,
) -> list[dict]:

    rows = db.execute(
        """
        SELECT id, role, content, data, metrics, created_at
        FROM ai_messages
        WHERE conversation_id = ?
        ORDER BY id ASC
        """,
        (conversation_id,),
    ).fetchall()

    messages = []

    for row in rows:
        message = dict(row)

        message["data"] = (
            json.loads(message["data"])
            if message["data"] is not None
            else None
        )

        message["metrics"] = (
            json.loads(message["metrics"])
            if message["metrics"] is not None
            else None
        )

        messages.append(message)

    return messages


def delete_conversation(db, conversation_id: str) -> None:
    db.execute(
        "DELETE FROM ai_conversations WHERE id = ?",
        (conversation_id,),
    )



def delete_expired_query_sessions(db) -> None:
    """Remove expired pagination sessions."""
    db.execute(
        """
        DELETE FROM ai_query_sessions
        WHERE expires_at <= strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
        """
    )


def create_query_session(
    db,
    conversation_id: str,
    sql_query: str,
    user_id: str | None = None,
    ttl_minutes: int = 30,
) -> str:
    """Save a validated SQL query for subsequent pagination requests."""

    if not isinstance(sql_query, str) or not sql_query.strip():
        raise ValueError("A valid SQL query is required.")

    if not isinstance(ttl_minutes, int) or not 1 <= ttl_minutes <= 120:
        raise ValueError("Query-session lifetime must be between 1 and 120 minutes.")

    delete_expired_query_sessions(db)

    query_id = str(uuid.uuid4())

    db.execute(
        """
        INSERT INTO ai_query_sessions (
            id,
            conversation_id,
            user_id,
            sql_query,
            expires_at
        )
        VALUES (
            ?, ?, ?, ?,
            strftime('%Y-%m-%dT%H:%M:%fZ', 'now', ?)
        )
        """,
        (
            query_id,
            conversation_id,
            user_id,
            sql_query.strip(),
            f"+{ttl_minutes} minutes",
        ),
    )

    return query_id


def get_query_session(
    db,
    query_id: str,
    conversation_id: str,
    user_id: str | None = None,
) -> dict | None:
    """Retrieve a query session belonging to the requested conversation."""

    row = db.execute(
        """
        SELECT
            id,
            conversation_id,
            user_id,
            sql_query,
            created_at,
            expires_at
        FROM ai_query_sessions
        WHERE id = ?
          AND conversation_id = ?
          AND user_id IS ?
          AND expires_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
        """,
        (query_id, conversation_id, user_id),
    ).fetchone()

    return dict(row) if row else None


