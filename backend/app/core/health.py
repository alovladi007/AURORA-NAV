"""Bounded dependency probes. Keep diagnostics out of HTTP error bodies."""

import asyncio

import asyncpg
from redis import asyncio as redis

from app.core.config import settings

PROBE_SECONDS = 1.5


async def check_database() -> bool:
    # A login alone cannot detect a newly initialized, unprovisioned database.
    dsn = settings.database_url_async.replace("postgresql+asyncpg://", "postgresql://", 1)
    conn = await asyncpg.connect(dsn=dsn, timeout=PROBE_SECONDS, command_timeout=PROBE_SECONDS)
    try:
        return bool(
            await conn.fetchval(
                "SELECT to_regclass('users') IS NOT NULL AND "
                "to_regclass('simulation_runs') IS NOT NULL AND "
                "to_regclass('audit_logs') IS NOT NULL AND "
                "to_regclass('research_notes') IS NOT NULL AND "
                "EXISTS (SELECT 1 FROM pg_enum WHERE enumtypid = 'auditaction'::regtype "
                "AND enumlabel = 'LOGIN')"
            )
        )
    finally:
        # These short-lived probes hold no transaction or session state.
        conn.terminate()


async def check_redis() -> bool:
    async with redis.from_url(
        settings.REDIS_URL, socket_connect_timeout=PROBE_SECONDS, socket_timeout=PROBE_SECONDS
    ) as client:
        return bool(await client.ping())


async def dependency_status() -> dict[str, str]:
    async def probe(check):
        try:
            async with asyncio.timeout(PROBE_SECONDS):
                if await check():
                    return "healthy"
        except Exception:
            # Connection exceptions may include hosts, database names and secrets.
            pass
        return "unhealthy"

    database, broker = await asyncio.gather(probe(check_database), probe(check_redis))
    return {"database": database, "redis": broker}


def workers_online() -> bool:
    from app.workers.celery_app import celery_app

    return bool(celery_app.control.inspect(timeout=1).ping())
