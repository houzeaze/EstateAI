
"""PostgreSQL analytics + SQLite chat history."""

import sqlite3
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from config import DATABASE_URL


# -----------------------------------------
# PostgreSQL: Company analytics (READ ONLY)
# -----------------------------------------

def get_db():
    """Read-only connection to the company's PostgreSQL database."""
    connection = psycopg.connect(
        DATABASE_URL,
        row_factory=dict_row
    )
    connection.read_only = True

    try:
        connection.execute("SET TIME ZONE 'Asia/Kolkata'")
        yield connection
    finally:
        connection.close()


# -----------------------------------------
# SQLite: EstateAI chat history
# -----------------------------------------

HISTORY_DB_PATH = Path(__file__).resolve().parent / "estateai_history.db"


def create_history_connection():
    """Create a SQLite connection for conversation storage."""

    connection = sqlite3.connect(
        str(HISTORY_DB_PATH),
        timeout=30
    )

    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")

    return connection


def init_history_db():
    """Initialize chat history tables automatically."""

    connection = create_history_connection()

    try:
        connection.execute("PRAGMA journal_mode = WAL")

        connection.executescript("""
            CREATE TABLE IF NOT EXISTS ai_conversations (
                id TEXT PRIMARY KEY,
                user_id TEXT,
                title TEXT NOT NULL DEFAULT 'New Chat',
                created_at TEXT NOT NULL DEFAULT (
                    strftime('%Y-%m-%d %H:%M:%f', 'now', '+5 hours', '+30 minutes')
                ),
                updated_at TEXT NOT NULL DEFAULT (
                    strftime('%Y-%m-%d %H:%M:%f', 'now', '+5 hours', '+30 minutes')
                )
            );

            CREATE TABLE IF NOT EXISTS ai_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                data TEXT,
                metrics TEXT,
                created_at TEXT NOT NULL DEFAULT (
                    strftime('%Y-%m-%d %H:%M:%f', 'now', '+5 hours', '+30 minutes')
                ),
                FOREIGN KEY (conversation_id)
                    REFERENCES ai_conversations(id)
                    ON DELETE CASCADE
            );


CREATE TABLE IF NOT EXISTS ai_query_sessions (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    user_id TEXT,
    sql_query TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
    ),
    expires_at TEXT NOT NULL,
    FOREIGN KEY (conversation_id)
        REFERENCES ai_conversations(id)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_ai_query_sessions_conversation
ON ai_query_sessions(conversation_id);

CREATE INDEX IF NOT EXISTS idx_ai_query_sessions_expiry
ON ai_query_sessions(expires_at);


            CREATE INDEX IF NOT EXISTS idx_ai_conversations_user
            ON ai_conversations(user_id);

            CREATE INDEX IF NOT EXISTS idx_ai_conversations_updated
            ON ai_conversations(updated_at);

            CREATE INDEX IF NOT EXISTS idx_ai_messages_conversation
            ON ai_messages(conversation_id);
        """)

        connection.commit()

    finally:
        connection.close()


def get_history_db():
    """FastAPI dependency for SQLite chat-history operations."""

    connection = create_history_connection()

    try:
        yield connection
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

