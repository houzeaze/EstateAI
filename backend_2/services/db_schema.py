
"""Dynamically discover the PostgreSQL database schema.

No manually maintained table or relationship mappings.
PostgreSQL is the source of truth.
Sensitive columns are excluded from the AI-visible schema.
"""


# These columns are not required for business analytics.
# They are excluded only from the schema sent to Gemini.
SENSITIVE_COLUMN_NAMES = {
    "password",
    "token",
    "bearer_token",
    "refresh_token",
    "access_token",
    "secret",
    "api_key",
    "private_key",
}


def get_database_schema(db) -> str:
    """Discover tables, columns, primary keys and foreign keys."""

    # 1. Discover actual tables and columns.
    column_rows = db.execute("""
        SELECT
            table_name,
            column_name,
            data_type,
            is_nullable,
            column_default
        FROM information_schema.columns
        WHERE table_schema = 'public'
        ORDER BY table_name, ordinal_position
    """).fetchall()

    # 2. Discover actual primary keys.
    pk_rows = db.execute("""
        SELECT
            t.relname AS table_name,
            array_agg(
                a.attname ORDER BY k.ordinality
            ) AS columns
        FROM pg_constraint c
        JOIN pg_class t
            ON t.oid = c.conrelid
        CROSS JOIN LATERAL
            unnest(c.conkey) WITH ORDINALITY
            AS k(attnum, ordinality)
        JOIN pg_attribute a
            ON a.attrelid = c.conrelid
            AND a.attnum = k.attnum
        WHERE c.contype = 'p'
          AND c.connamespace = 'public'::regnamespace
        GROUP BY t.relname
    """).fetchall()

    # 3. Discover actual foreign keys.
    fk_rows = db.execute("""
        SELECT
            c.conrelid::regclass::text AS table_name,
            c.confrelid::regclass::text AS referenced_table,
            string_agg(
                format(
                    '%I = %I',
                    local_col.attname,
                    referenced_col.attname
                ),
                ', ' ORDER BY key_pair.ordinality
            ) AS column_pairs
        FROM pg_constraint c
        CROSS JOIN LATERAL
            unnest(c.conkey, c.confkey)
            WITH ORDINALITY
            AS key_pair(
                local_attnum,
                referenced_attnum,
                ordinality
            )
        JOIN pg_attribute local_col
            ON local_col.attrelid = c.conrelid
            AND local_col.attnum = key_pair.local_attnum
        JOIN pg_attribute referenced_col
            ON referenced_col.attrelid = c.confrelid
            AND referenced_col.attnum = key_pair.referenced_attnum
        WHERE c.contype = 'f'
          AND c.connamespace = 'public'::regnamespace
        GROUP BY c.conrelid, c.confrelid, c.oid
        ORDER BY table_name, referenced_table
    """).fetchall()

    # 4. Organise primary keys.
    primary_keys = {
        row["table_name"]: row["columns"]
        for row in pk_rows
    }

    # 5. Organise columns by actual PostgreSQL table name.
    tables = {}

    for row in column_rows:
        table_name = row["table_name"]

        column_name = row["column_name"]

        # Exclude sensitive columns from Gemini's schema context.
        if column_name.lower() in SENSITIVE_COLUMN_NAMES:
            continue

        tables.setdefault(table_name, []).append(row)

    # 6. Build schema description.
    schema_parts = [
        "LIVE POSTGRESQL DATABASE SCHEMA",
        "Schema source: PostgreSQL catalog metadata.",
        "Only discovered identifiers are listed below.",
        "Sensitive columns are intentionally excluded.",
        "",
        "TABLES AND COLUMNS:",
    ]

    for table_name, columns in sorted(tables.items()):
        schema_parts.append(f"\nTABLE: {table_name}")

        for column in columns:
            name = column["column_name"]

            details = [
                f"TYPE: {column['data_type']}",
                f"NULLABLE: {column['is_nullable']}",
            ]

            if name in primary_keys.get(table_name, []):
                details.append("PRIMARY KEY")

            if column["column_default"]:
                details.append(
                    f"DEFAULT: {column['column_default']}"
                )

            schema_parts.append(
                f"- {name} ({'; '.join(details)})"
            )

    # 7. Build verified relationship descriptions.
    schema_parts.append("\nDECLARED FOREIGN KEY RELATIONSHIPS:")

    if fk_rows:
        for relationship in fk_rows:
            schema_parts.append(
                f"- {relationship['table_name']} "
                f"({relationship['column_pairs']}) -> "
                f"{relationship['referenced_table']}"
            )
    else:
        schema_parts.append(
            "- No declared foreign keys were discovered."
        )

    return "\n".join(schema_parts)
