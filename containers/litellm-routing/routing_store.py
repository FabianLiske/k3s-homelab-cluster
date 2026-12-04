"""PostgreSQL admission and persistent usage limits for the gateway."""
import hashlib
import hmac
import math
import os
from dataclasses import dataclass
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row

from routing_config import deployment_id

LOCK_ID = 63795014510493
QUOTA_WINDOWS = {"300": 18_000, "10080": 604_800}
THROUGHPUT_BYTES_PER_TOKEN = 4
PRICED_BYTES_PER_TOKEN = 2


class Denied(Exception):
    def __init__(self, reason, status=429):
        super().__init__(reason)
        self.reason = reason
        self.status = status


@dataclass(frozen=True)
class Candidate:
    id: str
    model: str
    provider: str
    five_hour_threshold: float
    price: dict | None = None
    legacy_id: str | None = None
    weekly_threshold: float | None = None


@dataclass
class Admission:
    id: object
    candidate: Candidate
    reason: str
    role: str
    profile: str
    tokens: int
    output_limit: int
    warnings: tuple
    gated: bool = False


def connect(role, *, row_factory=dict_row):
    return psycopg.AsyncConnection.connect(
        host=os.environ.get("ROUTING_DB_HOST", "litellm-postgresql"),
        port=os.environ.get("ROUTING_DB_PORT", "5432"),
        dbname=os.environ.get("ROUTING_DB_NAME", "litellm_routing"),
        user=f"llm_routing_{role}", password=os.environ["ROUTING_DB_PASSWORD"],
        connect_timeout=3, options="-c statement_timeout=2500 -c lock_timeout=1500",
        row_factory=row_factory,
    )


def scope(secret, domain, value):
    return hmac.new(secret.encode(), f"{domain}\0{value}".encode(), hashlib.sha256).hexdigest()


def quota_denial(observation, now, expected, five_hour_threshold, max_age, *, weekly_threshold=None):
    try:
        if observation["status"] != "ok":
            return "quota_unavailable"
        if not expected or any(observation[name] != expected for name in ("workspace_fingerprint", "account_fingerprint")):
            return "quota_binding"
        observed_at = observation["observed_at"]
        if type(observed_at) is not int or observed_at <= 0:
            return "quota_invalid"
        age = now - observed_at
        if age >= max_age:
            return "quota_stale"
        if age < -5:
            return "quota_invalid"
        bucket = observation["buckets"]["codex"]
        if type(bucket["blocked"]) is not bool:
            return "quota_invalid"
        for duration, seconds in QUOTA_WINDOWS.items():
            entry = bucket["windows"][duration]
            use, reset = entry["used_percent"], entry["resets_at"]
            if (type(use) not in (int, float) or not 0 <= use <= 100
                    or type(reset) is not int or reset > observed_at + seconds + 60):
                return "quota_invalid"
            if reset <= now:
                return "quota_reset_pending"
        if bucket["blocked"]:
            return "quota_blocked"
        thresholds = (
            ("300", "quota_five_hour", five_hour_threshold),
            ("10080", "quota_weekly", five_hour_threshold if weekly_threshold is None else weekly_threshold),
        )
        for duration, reason, threshold in thresholds:
            if bucket["windows"][duration]["used_percent"] >= threshold:
                return reason
    except (KeyError, TypeError, OverflowError):
        return "quota_invalid"
    return None


async def usage(db, consumer, session, start):
    async with db.cursor() as cur:
        await cur.execute(
            """SELECT count(*) FILTER (WHERE admitted_at >= %s - interval '1 minute') AS requests_per_minute,
                      count(*) FILTER (WHERE admitted_at >= %s - interval '1 hour') AS requests_per_hour,
                      coalesce(sum(coalesce(actual_tokens,token_units)) FILTER
                        (WHERE admitted_at >= %s - interval '1 minute'), 0) AS token_units_per_minute,
                      coalesce(sum(coalesce(actual_tokens,token_units)) FILTER
                        (WHERE admitted_at >= %s - interval '1 hour'), 0) AS token_units_per_hour,
                      coalesce(sum(coalesce(actual_microusd,reserved_microusd)), 0) AS microusd_per_day,
                      count(*) FILTER (WHERE session = %s) AS session_requests,
                      coalesce(sum(coalesce(actual_tokens,token_units)) FILTER (WHERE session = %s), 0) AS session_token_units,
                      coalesce(sum(coalesce(actual_microusd,reserved_microusd)) FILTER (WHERE session = %s), 0) AS session_microusd
               FROM llm_routing.attempt WHERE consumer = %s AND admitted_at >= %s - interval '1 day'""",
            (start, start, start, start, session, session, session, consumer, start),
        )
        return await cur.fetchone()


def limits(config, used, session, tokens, cost):
    warnings = []
    increments = {"requests_per_minute": 1, "requests_per_hour": 1,
                  "token_units_per_minute": tokens, "token_units_per_hour": tokens,
                  "microusd_per_day": cost}
    if session:
        increments.update(session_requests=1, session_token_units=tokens, session_microusd=cost)
    for key, increment in increments.items():
        # A paid ceiling must not block subscription-based requests.
        if key in {"microusd_per_day", "session_microusd"} and not cost:
            continue
        total = used[key] + increment
        if total > config[key]:
            raise Denied(key)
        if total >= config[key] * config["warning_fraction"]:
            warnings.append(key)
    return tuple(warnings)


async def codex_denial(cur, start, config, candidate, role, expected, tokens):
    await cur.execute("SELECT observation FROM llm_routing.quota WHERE name = 'subscription'")
    sample = await cur.fetchone()
    if not sample:
        return "quota_unavailable"
    reason = quota_denial(sample["observation"], start.timestamp(), expected,
                          candidate.five_hour_threshold, config["stale_seconds"],
                          weekly_threshold=candidate.weekly_threshold)
    if reason:
        return reason
    pair = config["roles"].get(role)
    model_alias = pair["codex"] if pair else role
    model_deployments = [deployment_id(model_alias, "codex")]
    model_deployments.extend(deployment_id(alias, "codex") for alias, mapping in config["roles"].items()
                             if mapping["codex"] == model_alias)
    await cur.execute(
        """SELECT count(*) FILTER (WHERE lease_until > %s AND outcome IS DISTINCT FROM 'completed') AS pending,
                  count(*) FILTER (WHERE lease_until > %s AND outcome IS DISTINCT FROM 'completed'
                                    AND deployment = ANY(%s)) AS model_pending,
                  count(*) FILTER (WHERE admitted_at >= %s - interval '1 minute') AS rpm,
                  coalesce(sum(coalesce(actual_tokens,token_units)) FILTER (WHERE admitted_at >= %s - interval '1 hour'),0) AS units,
                  coalesce(bool_or(outcome = 'failed' AND settled_at > %s - make_interval(secs => %s)),false) AS cooling
           FROM llm_routing.attempt WHERE provider = 'codex' AND (admitted_at >= %s - interval '1 hour' OR lease_until > %s)""",
        (start, start, model_deployments, start, start, start, config["provider_cooldown_seconds"], start, start),
    )
    account = await cur.fetchone()
    if account["cooling"]:
        return "codex_cooldown"
    if account["pending"] >= config["codex_parallel"]:
        return "codex_concurrency"
    if account["model_pending"] >= config["codex_models"][model_alias]["max_parallel_requests"]:
        return "codex_model_concurrency"
    if account["rpm"] >= config["codex_requests_per_minute"] or account["units"] + tokens > config["codex_token_units_per_hour"]:
        return "codex_rate"
    return None


async def reserve(config, candidates, consumer, session, role, profile, expected, prompt_bytes, output_limit, reason, needs_pin):
    request_id = uuid4()
    tokens = math.ceil(prompt_bytes / THROUGHPUT_BYTES_PER_TOKEN) + output_limit
    profile_limits = config["profiles"][profile]
    async with await connect("gateway") as db, db.cursor() as cur:
        await cur.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_ID,))
        await cur.execute("SELECT clock_timestamp() AS ts")
        start = (await cur.fetchone())["ts"]
        used = await usage(db, consumer, session, start)
        if session and (len(candidates) > 1 or needs_pin):
            # Provider-owned state still needs its original route after ordinary affinity expires.
            await cur.execute(
                """SELECT deployment FROM llm_routing.attempt
                   WHERE consumer = %s AND session = %s AND role = %s AND outcome = 'completed'
                     AND (%s OR admitted_at > %s - make_interval(secs => %s))
                   ORDER BY admitted_at DESC LIMIT 1""",
                (consumer, session, role, needs_pin, start, config["session_idle_seconds"]),
            )
            pin = await cur.fetchone()
            pinned_id = pin["deployment"] if pin else None
            if pinned_id and candidates and pinned_id == candidates[-1].legacy_id:
                # Previously the role used the direct OpenRouter deployment.
                pinned_id = candidates[-1].id
            if needs_pin:
                if not pin:
                    raise Denied("continuation_session_required", 409)
                candidates = [candidate for candidate in candidates if candidate.id == pinned_id]
                if not candidates:
                    raise Denied("continuation_provider_unavailable", 409)
            elif pin and pinned_id == candidates[-1].id:
                candidates.reverse()
                reason = "session_affinity"
        elif needs_pin:
            raise Denied("continuation_session_required", 409)
        for candidate in candidates:
            cost = 0
            candidate_limits = profile_limits
            if candidate.provider == "codex":
                denied = await codex_denial(cur, start, config, candidate, role, expected, tokens)
                if denied:
                    reason = denied
                    continue
                candidate_limits = {**profile_limits, **profile_limits.get("codex_limits", {})}
            else:
                priced_input = math.ceil(prompt_bytes / PRICED_BYTES_PER_TOKEN)
                cost = math.ceil(priced_input * candidate.price["prompt"] + output_limit * candidate.price["completion"])
                await cur.execute(
                    """SELECT coalesce(sum(coalesce(actual_microusd,reserved_microusd)),0) AS spend
                       FROM llm_routing.attempt WHERE provider = 'openrouter' AND admitted_at >= %s - interval '1 day'""",
                    (start,),
                )
                if (await cur.fetchone())["spend"] + cost > config["global_microusd_per_day"]:
                    if reason == "session_affinity":
                        reason = "paid_limit_return_to_codex"
                        continue
                    raise Denied("global_microusd_per_day")
            try:
                warnings = limits(candidate_limits, used, session, tokens, cost)
            except Denied as exc:
                if reason == "session_affinity" and "microusd" in exc.reason:
                    reason = "paid_limit_return_to_codex"
                    continue
                raise
            await cur.execute(
                """INSERT INTO llm_routing.attempt
                   (id, admitted_at, lease_until, consumer, session, role, deployment, provider, token_units, reserved_microusd)
                   VALUES (%s, %s, %s + make_interval(secs => %s), %s, %s, %s, %s, %s, %s, %s)""",
                (request_id, start, start, config["lease_seconds"], consumer, session, role, candidate.id,
                 candidate.provider, tokens, cost),
            )
            return Admission(request_id, candidate, reason, role, profile, tokens, output_limit, warnings)
    raise Denied(reason, 503 if reason in {"quota_unavailable", "quota_invalid", "quota_stale", "quota_binding", "provider_unavailable"} else 429)


async def settle(admission, outcome, tokens=None, cost=None):
    async with await connect("gateway") as db:
        return await db.execute(
            """UPDATE llm_routing.attempt SET outcome = %s, settled_at = clock_timestamp(),
                      actual_tokens = %s, actual_microusd = %s
               WHERE id = %s AND outcome IS NULL""",
            (outcome, tokens, cost, admission.id),
        )


async def renew(admission, lease_seconds):
    async with await connect("gateway") as db:
        result = await db.execute(
            """UPDATE llm_routing.attempt SET lease_until = clock_timestamp() + make_interval(secs => %s)
               WHERE id = %s AND outcome IS NULL AND lease_until > clock_timestamp()""",
            (lease_seconds, admission.id),
        )
        return result.rowcount == 1
