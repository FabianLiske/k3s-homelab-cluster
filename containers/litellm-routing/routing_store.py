"""Read quota observations from PostgreSQL."""
import os

import psycopg
from psycopg.rows import dict_row

from routing_policy import QUOTA_WINDOWS, quota_denial


def connect(role, *, row_factory=dict_row, connect_timeout=3, statement_timeout=2500):
    return psycopg.AsyncConnection.connect(
        host=os.environ.get("ROUTING_DB_HOST", "litellm-postgresql"),
        port=os.environ.get("ROUTING_DB_PORT", "5432"),
        dbname=os.environ.get("ROUTING_DB_NAME", "litellm_routing"),
        user=f"llm_routing_{role}", password=os.environ["ROUTING_DB_PASSWORD"],
        connect_timeout=connect_timeout,
        options=f"-c statement_timeout={statement_timeout} -c lock_timeout=1500",
        row_factory=row_factory,
    )


async def observation():
    db = await connect("gateway", connect_timeout=1, statement_timeout=500)
    try:
        async with db.cursor() as cur:
            await cur.execute("SELECT observation FROM llm_routing.quota WHERE name='subscription'")
            row = await cur.fetchone()
            return row["observation"] if row else None
    finally:
        await db.close()
