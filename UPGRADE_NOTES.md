# EstateAI backend upgrade — first pass

This package contains the updated `backend_2` source only. It intentionally excludes `.env`, virtual environments, Git metadata, caches, and local test scripts.

## What changed

- Gemini calls now have a bounded timeout and one configurable retry for transient failures. Invalid credentials and other non-transient errors are not repeatedly retried.
- Business terminology hints are now passed into the SQL-generation prompt. Common single-word real-estate terms and minor spelling variations are matched more flexibly.
- The SQL prompt now receives up to eight recent conversation messages, handles follow-up language, and explicitly forbids invented joins and business definitions.
- The live schema includes nullability and primary-key information. Only actual PostgreSQL foreign-key constraints are presented as verified relationships; hardcoded legacy joins were removed.
- SQL response parsing tolerates a JSON code fence or a short preamble while still requiring a JSON object.
- SQL execution additionally rejects row-locking clauses and sequence mutation functions.
- `/ask` accepts optional `conversation_id` and up to eight `history` messages. The response echoes the conversation ID.
- Result responses are more useful and distinguish empty results, scalar aggregate results, and tabular results.
- Error details returned to CRM users are generic; internal exceptions are logged without returning SQL/schema/provider details to the browser.
- `.env.example` contains placeholders only.

## Important current limitation

This first backend pass supports conversation context **when the frontend sends recent history**. It does not yet persist conversations on the server, and it does not yet authenticate or authorize the employee identity. Persistent employee-specific history requires integrating the CRM's actual authentication mechanism and selecting an approved writable conversation store. The CRM analytics database connection in this project is intentionally read-only, so chat history must not be written through it.

## API request shape

```json
{
  "question": "what about last month?",
  "conversation_id": "a-client-generated-or-previously-returned-id",
  "history": [
    {"role": "user", "content": "Show me leads this month"},
    {"role": "assistant", "content": "I found 248 matching results."}
  ]
}
```

Only send the most recent eight messages. The backend treats this history as context, not as a source of business facts; every answer still comes from the live PostgreSQL query.

## Configuration

Set these variables in the backend deployment environment. Do not commit a real `.env` file:

- `DATABASE_URL`
- `GEMINI_API_KEY`
- `GEMINI_MODEL`
- `GEMINI_TIMEOUT_SECONDS` (default 20)
- `GEMINI_MAX_RETRIES` (default 1)
- `QUERY_TIMEOUT` (default `8s`)
- `MAX_RESULT_ROWS` (default 200)
- `CORS_ORIGINS` (include the exact deployed CRM frontend origin)

## Apply

Back up the currently deployed backend, then replace the matching source files with this package. Keep your private deployment `.env` outside the archive. Restart the FastAPI service after deployment.

Run `python -m compileall .` from the backend directory as a basic syntax check. Then test `/ask` with a simple count, a typo-containing question, a follow-up question that includes history, an ambiguous question, and a question that should return no records.

## EstateAI 2.0 — semantic terminology pass

This incremental pass improves the existing semantic layer without adding a
second Gemini request or introducing another model/service:

- Expanded terminology hints for leads, bookings, call activity, employees,
  projects, sales/revenue, site visits, conversion and lead sources.
- Added common Hinglish phrasing and typo variants, including `leeds`,
  `kitne bookings hue`, and `sales kitni hui`.
- Added cautious concept hints for metrics whose source table is not known.
  Sales/revenue and site visits intentionally do not map to a hardcoded table.
- Raised the general single-word fuzzy-match threshold and explicitly listed
  the known `leeds` typo to avoid accidental matches such as `project` to
  `prospect`.
- Strengthened the existing SQL-generation prompt to distinguish metrics,
  resolve pronouns from history, avoid changing proper names, and clarify
  genuinely ambiguous requests.
- Added nine offline regression tests under `tests/test_business_terms.py`.

The semantic matches are hints only. They do not verify that a metric exists,
prove an employee/project identity, or establish a table relationship. Gemini
must still ground SQL in the live schema and the SQL executor must validate it.

### Verify this pass

```bash
python -m unittest discover -s tests -v
python -m compileall -q ai routers services tests *.py
```

These checks validate local matching behavior and Python syntax. They do not
replace end-to-end testing against the company's PostgreSQL database and the
configured Gemini model.
