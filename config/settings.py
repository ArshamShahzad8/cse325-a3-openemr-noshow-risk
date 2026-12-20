"""Configuration: environment variables for runtime settings, DB table for policy thresholds."""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path = REPO_ROOT / ".env") -> None:
    """Minimal .env reader (KEY=VALUE lines). Existing environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if value:
            os.environ.setdefault(key.strip(), value)


def _env(name: str, default: str) -> str:
    value = os.environ.get(name, "").strip()
    return value or default


@dataclass(frozen=True)
class Settings:
    active_model: str
    db_path: str
    risk_service_url: str
    risk_timeout_ms: int
    log_dir: str
    log_level: str
    model_dir: str
    mock_score: float
    mock_delay_ms: int
    mock_fail: bool
    ai_enabled: bool = True  # feature flag: False -> never call the AI, rule decides
    risk_api_key: str = ""  # shared secret for /score; empty = auth OFF (local dev only)
    eval_dir: str = str(REPO_ROOT / "eval" / "results")  # RQ-08 evaluation manifests (A4)
    allow_mock_model: bool = True  # RQ-08: mock exempt from the gate (set false in production)


def _flag(name: str, default: str) -> bool:
    return _env(name, default).lower() in {"1", "true", "yes", "on"}


def get_settings() -> Settings:
    _load_dotenv()
    return Settings(
        active_model=_env("ACTIVE_MODEL", "mock"),
        db_path=_env("DB_PATH", str(REPO_ROOT / "data" / "openemr_sim.db")),
        risk_service_url=_env("RISK_SERVICE_URL", "http://127.0.0.1:8000"),
        risk_timeout_ms=int(_env("RISK_TIMEOUT_MS", "300")),
        log_dir=_env("LOG_DIR", str(REPO_ROOT / "logs")),
        log_level=_env("LOG_LEVEL", "INFO"),
        model_dir=_env("MODEL_DIR", str(REPO_ROOT / "data" / "models")),
        mock_score=float(_env("MOCK_SCORE", "0.30")),
        mock_delay_ms=int(_env("MOCK_DELAY_MS", "0")),
        mock_fail=_flag("MOCK_FAIL", "false"),
        ai_enabled=_flag("AI_ENABLED", "true"),
        risk_api_key=_env("RISK_API_KEY", ""),
        eval_dir=_env("EVAL_DIR", str(REPO_ROOT / "eval" / "results")),
        allow_mock_model=_flag("ALLOW_MOCK_MODEL", "true"),
    )


@dataclass(frozen=True)
class PolicyThresholds:
    medium: float = 0.20
    high: float = 0.45
    review_margin: float = 0.05
    overbook_min_high: int = 2
    overbook_cap_per_session: int = 1


def load_policy_thresholds(conn: sqlite3.Connection) -> PolicyThresholds:
    """Read thresholds from risk_policy_settings; missing keys fall back to defaults."""
    rows = conn.execute("SELECT setting_key, setting_value FROM risk_policy_settings").fetchall()
    values = {r[0]: float(r[1]) for r in rows}
    d = PolicyThresholds()
    t = PolicyThresholds(
        medium=values.get("medium_threshold", d.medium),
        high=values.get("high_threshold", d.high),
        review_margin=values.get("review_margin", d.review_margin),
        overbook_min_high=int(values.get("overbook_min_high", d.overbook_min_high)),
        overbook_cap_per_session=int(
            values.get("overbook_cap_per_session", d.overbook_cap_per_session)
        ),
    )
    if not (0.0 <= t.medium < t.high <= 1.0):
        raise ValueError("risk_policy_settings: need 0 <= medium_threshold < high_threshold <= 1")
    return t
