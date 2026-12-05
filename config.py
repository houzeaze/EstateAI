"""Environment variables and app-wide constants live here."""
import os

from dotenv import load_dotenv

load_dotenv(override=True)

# ---------- Database ----------
DATABASE_URL = os.environ["DATABASE_URL"]
QUERY_TIMEOUT = "10s"
MAX_RESULT_ROWS = 200

# ---------- Ollama ----------
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3.5:4b")
OLLAMA_TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT", "600"))
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "16384"))

# ---------- CORS ----------
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
]

# ---------- Uploads ----------
ALLOWED_EXTENSIONS = {".pdf", ".csv", ".xlsx"}
MAX_UPLOAD_SIZE = 10 * 1024 * 1024  # 10 MB
MAX_CSV_ROWS = 500
MAX_CSV_CHARACTERS = 100_000

