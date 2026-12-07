"""Build a compact, verified description of the live PostgreSQL schema."""


def get_database_schema(db) -> str:
    """Return public tables, columns, keys and only declared foreign keys."""
    column_rows = db.execute("""
        SELECT table_name, column_name, data_type, is_nullable
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name NOT LIKE 'pg_%'
        ORDER BY table_name, ordinal_position
    """).fetchall()

    pk_rows = db.execute("""
        SELECT c.conrelid::regclass::text AS table_name,
               a.attname AS column_name
        FROM pg_constraint c
        JOIN pg_attribute a
          ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey)
        WHERE c.contype = 'p'
          AND c.connamespace = 'public'::regnamespace
    """).fetchall()

    fk_rows = db.execute("""
        SELECT c.conrelid::regclass::text AS table_name,
               a.attname AS column_name,
               c.confrelid::regclass::text AS ref_table,
               af.attname AS ref_column
        FROM pg_constraint c
        JOIN LATERAL unnest(c.conkey, c.confkey) AS k(attnum, fattnum) ON true
        JOIN pg_attribute a
          ON a.attrelid = c.conrelid AND a.attnum = k.attnum
        JOIN pg_attribute af
          ON af.attrelid = c.confrelid AND af.attnum = k.fattnum
        WHERE c.contype = 'f'
          AND c.connamespace = 'public'::regnamespace
    """).fetchall()

    primary_keys = {(r["table_name"], r["column_name"]) for r in pk_rows}
    tables: dict[str, list[str]] = {}
    for row in column_rows:
        table = row["table_name"]
        column = row["column_name"]
        details = f"{column} ({row['data_type']}, {'NULL' if row['is_nullable'] == 'YES' else 'NOT NULL'})"
        if (table, column) in primary_keys:
            details += ", PRIMARY KEY"
        tables.setdefault(table, []).append(details)

    parts = [
        f"Table {name}: " + ", ".join(columns)
        for name, columns in sorted(tables.items())
    ]
    relationships = sorted({
        f"{r['table_name']}.{r['column_name']} = {r['ref_table']}.{r['ref_column']}"
        for r in fk_rows
    })
    parts.append("Verified foreign-key relationships:")
    parts.extend(f"- {relation}" for relation in relationships)
    if not relationships:
        parts.append("- No declared foreign-key relationships were discovered. Do not invent JOINs.")
    return "\n".join(parts) if parts else "No public tables were discovered."
