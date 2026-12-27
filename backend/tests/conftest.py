"""Pytest bootstrap: isolate tests from the development database.

Tests call ``Base.metadata.drop_all``; pointing them at the configured dev
database wipes demo data. This loads before test modules import ``app`` and
redirects ``DATABASE_URL`` to a dedicated ``tomato_test`` database (created on
demand), while forcing safe mock-mode defaults.
"""

import asyncio
import os
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import asyncpg

_TEST_DB_NAME = "tomato_test"
_TEST_JWT_SECRET = "test-only-jwt-secret-0123456789abcdef0123456789abcdef0123456789abcdef"


def _read_dotenv_value(key: str) -> str | None:
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.exists():
        return None
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return None


def _prepare_test_env() -> None:
    os.environ.setdefault("JWT_SECRET", _TEST_JWT_SECRET)
    os.environ.setdefault("LLM_MODE", "mock")
    os.environ.setdefault("ALLOW_REAL_PROVIDER_CALLS", "false")
    os.environ.setdefault("REAL_PROVIDER_CALL_LIMIT", "3")
    os.environ.setdefault("EVAL_ENDPOINTS_ENABLED", "true")

    base_url = os.environ.get("DATABASE_URL") or _read_dotenv_value("DATABASE_URL")
    if not base_url:
        return

    parts = urlsplit(base_url)
    if parts.path.rstrip("/").rsplit("/", 1)[-1] == _TEST_DB_NAME:
        os.environ["DATABASE_URL"] = base_url
        return

    prefix = parts.path.rsplit("/", 1)[0]
    test_path = f"{prefix}/{_TEST_DB_NAME}" if prefix else f"/{_TEST_DB_NAME}"
    test_url = urlunsplit((parts.scheme, parts.netloc, test_path, parts.query, parts.fragment))

    async def _ensure_database() -> None:
        dsn = base_url.replace("postgresql+asyncpg://", "postgresql://", 1)
        conn = await asyncpg.connect(dsn)
        try:
            exists = await conn.fetchval(
                "SELECT 1 FROM pg_database WHERE datname = $1", _TEST_DB_NAME
            )
            if not exists:
                await conn.execute(f'CREATE DATABASE "{_TEST_DB_NAME}"')
        finally:
            await conn.close()

    try:
        asyncio.run(_ensure_database())
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            f"Unable to prepare isolated test database '{_TEST_DB_NAME}': {exc}"
        ) from exc

    os.environ["DATABASE_URL"] = test_url


_prepare_test_env()
