"""
Centralized configuration for the prospecting agent.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()

WORKSPACE_ROOT = Path(__file__).resolve().parent

def _resolve_data_dir() -> Path:
    """
    Resolve the data directory. Falls back to the workspace data/ folder if the
    configured path can't be created (e.g. DATA_DIR=/data without a mounted disk).
    """
    configured = Path(os.getenv("DATA_DIR", str(WORKSPACE_ROOT / "data")))
    try:
        configured.mkdir(parents=True, exist_ok=True)
        return configured
    except (PermissionError, OSError):
        fallback = WORKSPACE_ROOT / "data"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback

DATA_DIR = _resolve_data_dir()
DRAFTS_DB_PATH = DATA_DIR / "drafts.db"


def require_env(name: str) -> str:
    value = os.getenv(name)
    if value is None or not str(value).strip():
        raise ValueError(f"{name} not set. Put it in `.env` or environment variables.")
    return value


def get_gemini_api_key() -> str:
    return require_env("GEMINI_API_KEY")


def get_groq_api_key() -> str:
    return require_env("GROQ_API_KEY")


def get_database_url() -> str | None:
    """Return PostgreSQL DATABASE_URL if set, else None (falls back to SQLite)."""
    return os.getenv("DATABASE_URL", "").strip() or None


# Groq model — use a model available on your Groq account.
# Run: curl https://api.groq.com/openai/v1/models -H "Authorization: Bearer $GROQ_API_KEY"
# to list available models. Note: llama-3.1-70b-versatile was decommissioned.
GROQ_DEFAULT_MODEL = os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b"


# Gemini model — gemini-2.0-flash
GEMINI_DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")


def get_secret_key() -> str:
    """Secret key for signing session cookies. Must be set in production."""
    return os.getenv("SECRET_KEY", "dev-secret-change-in-production")


def get_app_password() -> str | None:
    """Password required to access the app. If not set, auth is disabled (local dev only)."""
    return os.getenv("APP_PASSWORD", "").strip() or None


# ---------------------------------------------------------------------------
# SMTP (optional) — set these in .env to enable --send
# ---------------------------------------------------------------------------

def get_smtp_config() -> dict | None:
    """Return SMTP settings dict if all required vars are present, else None."""
    host = os.getenv("SMTP_HOST", "").strip()
    user = os.getenv("SMTP_USER", "").strip()
    password = os.getenv("SMTP_PASS", "").strip()
    if not (host and user and password):
        return None
    return {
        "host": host,
        "port": int(os.getenv("SMTP_PORT", "587")),
        "user": user,
        "password": password,
        "from_addr": os.getenv("SMTP_FROM", user),
        "use_tls": os.getenv("SMTP_TLS", "true").lower() != "false",
    }


def get_gmail_config() -> dict | None:
    """Gmail SMTP config using GMAIL_USER + GMAIL_APP_PASSWORD."""
    user = os.getenv("GMAIL_USER", "").strip()
    password = os.getenv("GMAIL_APP_PASSWORD", "").strip()
    if not (user and password):
        return None
    return {
        "host": "smtp.gmail.com",
        "port": 587,
        "user": user,
        "password": password,
        "from_addr": user,
        "use_tls": True,
    }


def get_telegram_token() -> str | None:
    return os.getenv("TELEGRAM_BOT_TOKEN", "").strip() or None


def get_telegram_chat_id() -> str | None:
    return os.getenv("TELEGRAM_CHAT_ID", "").strip() or None


def get_render_url() -> str | None:
    """Public URL of the Render deployment — used to register Telegram webhook."""
    return os.getenv("RENDER_EXTERNAL_URL", "").strip() or None


def get_scheduler_user_id() -> int:
    """user_id used for scheduler-initiated job searches. Defaults to 1."""
    try:
        return int(os.getenv("SCHEDULER_USER_ID", "1"))
    except ValueError:
        return 1


def get_cron_secret() -> str | None:
    """Shared secret required to trigger /tasks/run-search from an external cron."""
    return os.getenv("CRON_SECRET", "").strip() or None


def get_candidate_level() -> str | None:
    """
    Explicit candidate seniority override (entry|junior|mid|senior).
    If unset, the level is derived from the resume's experience_years.
    """
    val = os.getenv("CANDIDATE_LEVEL", "").strip().lower()
    return val if val in ("entry", "junior", "mid", "senior") else None


def is_seniority_strict() -> bool:
    """Whether to drop over-level roles entirely (default True)."""
    return os.getenv("SENIORITY_STRICT", "true").strip().lower() != "false"


def get_job_locations() -> list[str]:
    """
    Locations to search, in priority order. Semicolon-separated JOB_LOCATIONS
    env override (semicolons, since a location like 'Bengaluru, India' contains
    a comma); defaults to Bengaluru first, then the rest of India.
    """
    raw = os.getenv("JOB_LOCATIONS", "").strip()
    if raw:
        locs = [x.strip() for x in raw.split(";") if x.strip()]
        if locs:
            return locs
    return ["Bengaluru, India", "India"]


def get_job_hours_old() -> int:
    """Hard maximum recency window in hours — never widen past this (default 24)."""
    try:
        return max(1, int(os.getenv("JOB_HOURS_OLD", "24")))
    except ValueError:
        return 24


def get_job_hours_fresh() -> int:
    """
    Preferred (tight) recency window in hours — a 'couple of hours'. Searched
    first; if it yields nothing, the run widens to get_job_hours_old().
    """
    try:
        return max(1, int(os.getenv("JOB_HOURS_FRESH", "3")))
    except ValueError:
        return 3


def get_extra_job_keywords() -> list[str]:
    """
    Extra job-type keywords to search alongside the main role query (for entry/
    junior candidates). Semicolon-separated JOB_EXTRA_KEYWORDS env override;
    defaults to internships and apprenticeships. Empty string disables them.
    """
    raw = os.getenv("JOB_EXTRA_KEYWORDS")
    if raw is not None:
        return [x.strip() for x in raw.split(";") if x.strip()]
    return ["internship", "apprenticeship"]


def get_blocked_companies() -> list[str]:
    """
    Companies to always exclude from job digests, regardless of match score.
    Semicolon-separated BLOCKED_COMPANIES env override; case-insensitive
    substring match against the listing's company name (so "Nexal IIT" also
    catches "Nexal IIT Pvt Ltd").
    """
    raw = os.getenv("BLOCKED_COMPANIES", "").strip()
    if raw:
        return [x.strip() for x in raw.split(";") if x.strip()]
    return ["Rocksync", "Nexal IIT", "Internmo", "Quick Hire", "Your Friendly HR"]


def get_block_internships() -> bool:
    """Whether to hard-exclude internship roles from job digests (default True)."""
    return os.getenv("BLOCK_INTERNSHIPS", "true").strip().lower() != "false"


def resolve_min_score(level: str | None = None, override=None) -> tuple[int, str]:
    """
    Effective minimum LLM match score (0-100) for a job to enter the queue,
    plus where it came from (logged on every run).

    Precedence: saved /minscore override > env var > default. Entry/junior use
    MIN_MATCH_SCORE_ENTRY (default 60) and deliberately ignore the generic
    MIN_MATCH_SCORE, which used to leak in and lower their bar. Others use
    MIN_MATCH_SCORE (default 55).
    """
    if override is not None:
        try:
            return max(0, min(100, int(override))), "saved /minscore preference"
        except (TypeError, ValueError):
            pass
    if level in ("entry", "junior"):
        name, default = "MIN_MATCH_SCORE_ENTRY", 60
    else:
        name, default = "MIN_MATCH_SCORE", 55
    raw = os.getenv(name, "").strip()
    if raw:
        try:
            return max(0, min(100, int(raw))), f"env {name}"
        except ValueError:
            pass
    return default, f"default ({level or 'any'})"


def get_min_match_score(level: str | None = None) -> int:
    return resolve_min_score(level)[0]


def _env_list(name: str, default: list[str]) -> list[str]:
    raw = os.getenv(name)
    if raw is None:
        return default
    return [x.strip() for x in raw.split(";") if x.strip()]


def get_preferred_locations() -> list[str]:
    """Cities a job must be in (semicolon-separated PREFERRED_LOCATIONS env)."""
    return _env_list("PREFERRED_LOCATIONS", [
        "bengaluru", "bangalore", "hyderabad", "pune", "chennai",
        "gurugram", "gurgaon", "noida", "delhi", "mumbai",
    ])


def allow_remote_india() -> bool:
    """Also keep remote roles that are explicitly India-based (default True)."""
    return os.getenv("ALLOW_REMOTE_INDIA", "true").strip().lower() != "false"


def get_avoid_skills() -> list[str]:
    """Skills a job must not require (semicolon-separated AVOID_SKILLS env)."""
    return _env_list("AVOID_SKILLS", [
        ".net", "c#", "azure", "workato", "salesforce", "sap", "embedded c",
        "firmware", "plc", "matlab", "simulink", "power bi", "tableau", "alteryx",
    ])


def get_avoid_domains() -> list[str]:
    """Role domains to skip (semicolon-separated AVOID_DOMAINS env)."""
    return _env_list("AVOID_DOMAINS", ["data analyst", "bi analyst", "business analyst"])


def get_default_experience_years() -> float:
    """Fallback when neither the resume nor a /experience override gives years."""
    try:
        return float(os.getenv("CANDIDATE_EXPERIENCE_YEARS", "1.5"))
    except ValueError:
        return 1.5
