"""Publish account-bound Codex quota snapshots and health to PostgreSQL."""
import argparse
import asyncio
import fcntl
import json
import logging
import os
import random
import signal
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import psycopg
from prometheus_client import Counter, Gauge, start_http_server
from psycopg.types.json import Jsonb

from codex_rpc import Unavailable, app_server, checked_state, init_state, login, poll
from routing_store import QUOTA_WINDOWS, connect, quota_denial

logger = logging.getLogger("codex_quota_collector")
expected = os.environ["ROUTING_ACCOUNT_SHA256"]
state = Path(os.environ.get("CODEX_COLLECTOR_STATE", "/var/lib/codex-quota/state"))
interval = int(os.environ.get("QUOTA_POLL_SECONDS", "60"))
refresh_interval = int(os.environ.get("QUOTA_REFRESH_SECONDS", "21600"))

health = Gauge("codex_quota_collector_healthy", "Collector can retrieve and publish the bound quota feed")
freshness = Gauge("codex_quota_observed_timestamp_seconds", "Last valid observation Unix timestamp")
percent = Gauge("codex_quota_used_percent", "Codex quota used in a percentage", ("window_minutes",))
resets = Gauge("codex_quota_reset_timestamp_seconds", "Codex quota reset Unix timestamp", ("window_minutes",))
blocked = Gauge("codex_quota_blocked", "Provider reports a Codex quota or spend block")
failures = Counter("codex_quota_collector_errors", "Collector failures", ("reason",))


@contextmanager
def state_lock():
    with (state / ".collector.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Unavailable("collector_state_locked") from exc
        yield


async def publish(observation, *, prune=False):
    async with await connect("collector") as db:
        await db.execute(
            """INSERT INTO llm_routing.quota (name, observation) VALUES ('subscription', %s)
               ON CONFLICT (name) DO UPDATE SET updated_at = clock_timestamp(), observation = excluded.observation""",
            (Jsonb(observation),),
        )
        if prune:
            await db.execute("DELETE FROM llm_routing.attempt WHERE admitted_at < clock_timestamp() - interval '14 days'")


async def collect(refresh):
    with state_lock():
        if not (state / "auth.json").is_file():
            raise Unavailable("chatgpt_login_required")
        async with app_server("codex", state) as rpc:
            sample = await poll(rpc, refresh=refresh)
    reason = quota_denial(sample, time.time(), expected, 101, 60)
    if reason and reason != "quota_blocked":
        raise Unavailable(reason)
    sample.pop("login_fingerprint", None)
    return sample


async def watch():
    start_http_server(9108, addr="0.0.0.0")
    for duration in QUOTA_WINDOWS:
        percent.labels(duration).set(float("nan"))
        resets.labels(duration).set(float("nan"))
    refresh_at = time.monotonic() + refresh_interval
    prune_at = 0
    backoff = min(interval, 15)
    last_reason = None
    while True:
        try:
            now = time.monotonic()
            refresh = now >= refresh_at
            if refresh:
                refresh_at = now + min(3600, refresh_interval)
            sample = await collect(refresh)
            prune = now >= prune_at
            await publish(sample, prune=prune)
            if refresh:
                refresh_at = now + refresh_interval
            if prune:
                prune_at = now + 3600
            bucket = sample["buckets"]["codex"]
            for duration, window in bucket["windows"].items():
                if duration in QUOTA_WINDOWS:
                    percent.labels(duration).set(window["used_percent"])
                    resets.labels(duration).set(window["resets_at"])
            freshness.set(sample["observed_at"])
            blocked.set(bucket["blocked"])
            health.set(1)
            if last_reason is not None:
                logger.info("Codex quota publication recovered")
                last_reason = None
            backoff = min(interval, 15)
            await asyncio.sleep(interval * random.uniform(0.9, 1.1))
        except (Unavailable, psycopg.Error, OSError, TimeoutError, ValueError, TypeError, KeyError, AttributeError) as exc:
            reason = str(exc) if isinstance(exc, Unavailable) else "database" if isinstance(exc, psycopg.Error) else "app_server"
            health.set(0)
            failures.labels(reason).inc()
            if reason != last_reason:
                logger.warning("Codex quota unavailable reason=%s", reason)
                last_reason = reason
            try:
                await publish({"status": "unavailable", "reason": reason})
            except (OSError, psycopg.Error):
                failures.labels("database").inc()
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, interval)


def import_session():
    """Accept only the isolated App Server auth record from stdin."""
    with state_lock():
        target = state / "auth.json"
        if target.exists():
            raise Unavailable("collector_credential_already_exists")
        content = sys.stdin.buffer.read(64 * 1024 + 1)
        if len(content) > 64 * 1024:
            raise Unavailable("invalid_credential_size")
        try:
            data = json.loads(content)
            valid = all(isinstance(data["tokens"][name], str) and data["tokens"][name]
                        for name in ("access_token", "refresh_token", "id_token"))
        except (ValueError, KeyError, TypeError):
            valid = False
        if not valid:
            raise Unavailable("invalid_collector_credential_format")
        with tempfile.NamedTemporaryFile(dir=state, delete=False) as handle:
            pending = Path(handle.name)
            try:
                handle.write(content)
                handle.close()
                pending.replace(target)
            finally:
                pending.unlink(missing_ok=True)


async def main_async(action):
    task = asyncio.current_task()
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, task.cancel)
    if action == "watch":
        await watch()
    elif action == "login":
        with state_lock():
            async with app_server("codex", state) as rpc:
                await login(rpc)
                sample = await poll(rpc)
                if quota_denial(sample, time.time(), expected, 101, 60) not in (None, "quota_blocked"):
                    raise Unavailable("quota_binding_or_invalid")
    else:
        sample = await collect(refresh=action == "refresh")
        print(json.dumps({"status": sample["status"], "quota": sample["buckets"]["codex"]}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("watch", "import-session", "login", "once", "refresh"))
    args = parser.parse_args()
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        if not state.exists():
            init_state(state)
        checked_state(state)
        if args.action == "import-session":
            import_session()
        else:
            asyncio.run(main_async(args.action))
    except asyncio.CancelledError:
        pass
    except (Unavailable, OSError) as exc:
        parser.exit(1, f"{exc if isinstance(exc, Unavailable) else 'collector state unavailable'}\n")


if __name__ == "__main__":
    main()
