"""Shared Gemini client with bounded retries and clear failure handling."""
import logging
import time

from google import genai
from google.genai import types

from config import GEMINI_API_KEY, GEMINI_MODEL, GEMINI_TIMEOUT_SECONDS, GEMINI_MAX_RETRIES

logger = logging.getLogger(__name__)

if not GEMINI_API_KEY:
    # Fail at request time with a useful message rather than at module import.
    _client = None
else:
    _client = genai.Client(
        api_key=GEMINI_API_KEY,
        http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_SECONDS * 1000),
    )

_TRANSIENT_STATUS_CODES = {408, 429, 500, 502, 503, 504}


def _is_transient_error(error: Exception) -> bool:
    status = getattr(error, "status_code", None) or getattr(error, "code", None)
    if status in _TRANSIENT_STATUS_CODES:
        return True
    if isinstance(error, (TimeoutError, ConnectionError)):
        return True
    message = str(error).lower()
    return any(term in message for term in (
        "timed out", "timeout", "temporarily unavailable",
        "connection reset", "connection aborted", "service unavailable",
        "internal server error", "resource exhausted", "empty response",
    ))


def generate(contents, **config) -> str:
    """Generate text, retrying only transient provider/network failures.

    Retries are deliberately bounded so a failing provider cannot leave a CRM
    request hanging indefinitely. Invalid keys and malformed requests are not
    retried.
    """
    if _client is None:
        raise RuntimeError("Gemini is not configured. Set GEMINI_API_KEY on the backend.")

    last_error = None
    for attempt in range(GEMINI_MAX_RETRIES + 1):
        try:
            response = _client.models.generate_content(
                model=GEMINI_MODEL,
                contents=contents,
                config=config or None,
            )
            text = (response.text or "").strip()
            if not text:
                raise RuntimeError("Gemini returned an empty response.")
            return text
        except Exception as error:
            last_error = error
            if attempt >= GEMINI_MAX_RETRIES or not _is_transient_error(error):
                logger.exception("Gemini request failed (attempt %s).", attempt + 1)
                raise
            delay = min(0.75 * (2 ** attempt), 3.0)
            logger.warning(
                "Transient Gemini failure; retrying in %.2fs (attempt %s/%s).",
                delay, attempt + 1, GEMINI_MAX_RETRIES,
            )
            time.sleep(delay)

    raise RuntimeError("Gemini request failed after retries.") from last_error
