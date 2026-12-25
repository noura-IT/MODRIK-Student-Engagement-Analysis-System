"""Runtime settings, read from environment variables with safe defaults.

MODRIK_DATABASE_URL    SQLAlchemy URL. Default: the SQLite file data/modrik.db inside the project.
MODRIK_ENV             "production" (DEFAULT), "development" or "test". Anything else is rejected.
MODRIK_AUTH_MODE       "session" (default): login with username and password, server-side sessions.
                       "dev_header": acting user taken from the X-Dev-User header, no password. It can ONLY be
                       enabled when MODRIK_ENV is "development" or "test"; in production (the default
                       environment) the application refuses to start with it.
MODRIK_COOKIE_SECURE   "auto" (default): the Secure flag is set whenever the request arrived over HTTPS
                       (directly, or through a trusted proxy). "always": always set it.
MODRIK_TRUST_PROXY     "1" to honour X-Forwarded-Proto from a reverse proxy that you control (default: off).
"""
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATASET_SHA256 = "2AE5CDD58DAF9193B6E649044EB3642A25A69E64C032BB28CF11BB9EA48EB76E"
ROLES = ("administrator", "instructor", "academic_advisor", "department_coordinator")
ENVIRONMENTS = ("production", "development", "test")
AUTH_MODES = ("session", "dev_header")
NON_PRODUCTION = ("development", "test")


@dataclass(frozen=True)
class Settings:
    database_url: str
    auth_mode: str = "session"
    env: str = "production"
    cookie_secure: str = "auto"
    trust_proxy: bool = False

    def __post_init__(self):
        if self.env not in ENVIRONMENTS:
            raise ValueError(f"MODRIK_ENV must be one of {ENVIRONMENTS}, not {self.env!r}")
        if self.auth_mode not in AUTH_MODES:
            raise ValueError(f"MODRIK_AUTH_MODE must be one of {AUTH_MODES}, not {self.auth_mode!r}")
        if self.cookie_secure not in ("auto", "always"):
            raise ValueError("MODRIK_COOKIE_SECURE must be 'auto' or 'always'")
        if self.auth_mode == "dev_header" and self.env not in NON_PRODUCTION:
            raise ValueError("MODRIK_AUTH_MODE=dev_header is not allowed in production; it requires MODRIK_ENV=development or test")


def get_settings() -> Settings:
    default_db = "sqlite:///" + (ROOT / "data" / "modrik.db").as_posix()
    return Settings(
        database_url=os.environ.get("MODRIK_DATABASE_URL", default_db),
        auth_mode=os.environ.get("MODRIK_AUTH_MODE", "session").strip().lower(),
        env=os.environ.get("MODRIK_ENV", "production").strip().lower(),
        cookie_secure=os.environ.get("MODRIK_COOKIE_SECURE", "auto").strip().lower(),
        trust_proxy=os.environ.get("MODRIK_TRUST_PROXY", "0").strip() == "1",
    )
