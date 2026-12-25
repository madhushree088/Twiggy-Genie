import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL


load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def database_url() -> str | URL:
    """Build the PostgreSQL URL from the environment, safely escaping credentials."""
    explicit_url = os.getenv("DATABASE_URL")
    if explicit_url:
        return explicit_url
    return URL.create(
        drivername="postgresql+psycopg",
        username=os.getenv("DB_USER", "twiggy"),
        password=os.getenv("DB_PASSWORD", ""),
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=os.getenv("DB_NAME", "twiggy_genie"),
    )


DATABASE_URL = database_url()
TOKEN_SECRET = os.getenv("TOKEN_SECRET", "development-only-change-this-secret")
MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://127.0.0.1:8000/mcp")
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def groq_model() -> str:
    """Resolve the configured Groq model, preserving environment overrides."""
    return os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL)


def cors_origins() -> list[str]:
    """Resolve exact allowed browser origins while retaining local development."""
    configured_origins = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "").split(",")
        if origin.strip()
    ]
    if "*" in configured_origins:
        raise ValueError("CORS_ORIGINS must list exact origins; '*' is not allowed.")
    return list(dict.fromkeys((*DEFAULT_CORS_ORIGINS, *configured_origins)))


GROQ_MODEL = groq_model()
