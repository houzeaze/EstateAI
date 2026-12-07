"""Environment variables and app-wide constants live here."""
import os

from dotenv import load_dotenv

load_dotenv()

# ---------- Database ----------
DATABASE_URL = os.environ["DATABASE_URL"]
QUERY_TIMEOUT = os.getenv("QUERY_TIMEOUT", "8s")
MAX_RESULT_ROWS = int(os.getenv("MAX_RESULT_ROWS", "200"))

# ---------- Gemini ----------
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
GEMINI_TIMEOUT_SECONDS = int(os.getenv("GEMINI_TIMEOUT_SECONDS", "20"))
GEMINI_MAX_RETRIES = int(os.getenv("GEMINI_MAX_RETRIES", "1"))

# ---------- CORS ----------
# ---------- CORS ----------
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]

# ---------- Uploads ----------
ALLOWED_EXTENSIONS = {".pdf", ".csv", ".xlsx"}
MAX_UPLOAD_SIZE = 10 * 1024 * 1024  # 10 MB
MAX_CSV_ROWS = 500
MAX_CSV_CHARACTERS = 100_000