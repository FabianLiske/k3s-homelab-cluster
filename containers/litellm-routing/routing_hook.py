"""Authenticated LiteLLM policy hooks for Chat Completions and Responses."""
import asyncio
import hashlib
import json
import logging
import math
import os
import re
from contextvars import ContextVar
from dataclasses import dataclass

import httpx
import psycopg
from fastapi import HTTPException
from litellm.integrations.custom_logger import CustomLogger
from litellm.llms.chatgpt.authenticator import Authenticator
from prometheus_client import Counter

from routing_config import deployment_id, read_config
from routing_store import Candidate, Denied, renew, reserve, scope, settle

logger = logging.getLogger("llm_routing")
logger.setLevel(logging.INFO)
config = read_config()
identity_key = os.environ["ROUTING_IDENTITY_KEY"]
account = os.environ["ROUTING_ACCOUNT_SHA256"]
permit = ContextVar("routing_permit", default=None)
CALLS = {"completion", "acompletion", "responses", "aresponses"}
OVERRIDES = {
    "api_base", "base_url", "api_key", "custom_llm_provider", "chatgpt_auth_file", "extra_headers", "headers",
    "extra_body", "extra_query", "fallbacks", "context_window_fallbacks", "content_policy_fallbacks", "model_list",
    "models", "provider", "route", "plugins", "specific_deployment", "router_settings_override", "deployment_id",
    "num_retries", "timeout", "request_timeout", "allowed_model_region", "preset", "service_tier", "web_search_options",
    "stream_timeout", "mock_response", "mock_tool_calls", "model_info", "provider_specific_header", "user_config",
}
ROUTING_HEADERS = {"x-litellm-model-id", "x-litellm-num-retries", "x-litellm-fallbacks",
                   "chatgpt-account-id", "x-chatgpt-account-id", "x-chatgpt-access-token",
                   "x-litellm-chatgpt-account-id", "x-litellm-chatgpt-access-token"}
OPAQUE = {"previous_response_id", "conversation", "encrypted_content", "file_id", "reasoning_details"}
MEDIA = {"image_url", "input_image", "input_audio", "input_file", "video_url", "audio_url", "file"}
SAFE_ID = re.compile(r"[A-Za-z0-9._:/@+-]{1,160}\Z")

routes = Counter("llm_routing_requests", "Admitted LiteLLM routing decisions", ("role", "provider", "reason", "profile"))
rejections = Counter("llm_routing_rejections", "Requests rejected by routing policy", ("role", "reason", "profile"))
warnings = Counter("llm_routing_warnings", "Admissions above a routing warning threshold", ("role", "limit", "profile"))
errors = Counter("llm_routing_errors", "Routing and provider processing failures", ("provider", "reason"))
tokens_total = Counter("llm_routing_observed_tokens", "Provider usage reported on completed responses", ("role", "provider"))
paid_spend = Counter("llm_routing_reported_openrouter_usd", "OpenRouter reported spend on completed responses", ("role",))


@dataclass
class Intent:
    role: str
    profile: str
    consumer: str
    session: str | None
    prompt_bytes: int
    output_limit: int
    opaque_state: bool
    media: bool
    owner: asyncio.Task
    admission: object = None
    lease_task: asyncio.Task | None = None
    stream_usage: dict | None = None


async def hold_codex_slot(intent):
    """Keep the shared slot through streams that outlast the initial DB lease."""
    seconds = config["lease_seconds"]
    loop = asyncio.get_running_loop()
    valid_until = loop.time() + seconds - 10
    delay = min(60, seconds // 4)
    while True:
        await asyncio.sleep(delay)
        if intent.owner.done():
            return
        cutoff = loop.time() + seconds - 10
        try:
            if await renew(intent.admission, seconds):
                valid_until = cutoff
                delay = min(60, seconds // 4)
                continue
        except (psycopg.Error, OSError):
            if loop.time() < valid_until:
                delay = 5
                continue
        errors.labels("codex", "lease_lost").inc()
        intent.owner.cancel()
        return


def contains(value, keys, types=()):
    if isinstance(value, dict):
        return any(key in keys and bool(item) or key == "type" and isinstance(item, str) and item in types
                   or contains(item, keys, types) for key, item in value.items())
    if isinstance(value, list):
        return any(contains(item, keys, types) for item in value)
    return False


def request_identity(auth, original, headers):
    alias = auth.key_alias
    stable = alias or auth.user_id or auth.api_key
    if not stable:
        raise Denied("consumer_missing", 403)
    consumer = scope(identity_key, "consumer", stable)
    profile = config.get("consumer_profiles", {}).get(alias, "default")
    metadata = original.get("metadata") or original.get("litellm_metadata") or {}
    if not isinstance(metadata, dict):
        raise Denied("invalid_metadata", 400)
    id_groups = (
        (headers.get("x-llm-run-id"), metadata.get("run_id")),
        (headers.get("x-llm-session-id"), headers.get("x-litellm-session-id"), headers.get("x-session-id"),
         headers.get("session_id"),
         original.get("session_id"), metadata.get("session_id")),
    )
    for group in id_groups:
        provided = [value for value in group if value is not None]
        if not provided:
            continue
        if any(not isinstance(value, str) or not SAFE_ID.fullmatch(value) for value in provided) or len(set(provided)) != 1:
            raise Denied("invalid_session_id", 400)
        return consumer, profile, scope(identity_key, consumer, provided[0])
    return consumer, profile, None


def validate_body(original, headers, call_type):
    if OVERRIDES.intersection(original) or ROUTING_HEADERS.intersection(headers):
        raise Denied("client_routing_override", 400)
    if (original.get("background") or original.get("n", 1) != 1 or original.get("modalities") not in (None, ["text"])
            or original.get("prediction") or original.get("audio")):
        raise Denied("unsupported_generation_option", 400)
    tools = original.get("tools") or []
    if any(not isinstance(tool, dict) or tool.get("type") != "function" for tool in tools):
        raise Denied("unsupported_server_tool", 400)
    payload = {key: original[key] for key in ("messages", "input", "instructions", "tools", "tool_choice", "response_format", "text")
               if key in original}
    length = len(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode())
    if length > config["max_request_bytes"]:
        raise Denied("request_bytes", 413)
    fields = ("max_output_tokens",) if call_type in {"responses", "aresponses"} else ("max_tokens", "max_completion_tokens")
    output = [original[field] for field in fields if original.get(field) is not None]
    if any(type(value) is not int or not 1 <= value <= config["max_output_tokens"] for value in output):
        raise Denied("output_limit", 400)
    if len(set(output)) > 1:
        raise Denied("conflicting_output_limit", 400)
    # Include adapter and envelope overhead in the estimates made at admission.
    return length + 4096, output[0] if output else config["default_output_tokens"], fields


def catalog_candidate(healthy, role, provider, five_hour_threshold=100, *, weekly_threshold=None, legacy_id=None):
    target = deployment_id(role, provider)
    if target not in healthy:
        return None
    params = healthy[target]["litellm_params"]
    model = params["model"]
    price = None
    if provider == "openrouter":
        upstream = (params.get("extra_body") or {}).get("provider", {})
        price = upstream.get("max_price") or {}
        if (not model.startswith("openrouter/") or upstream.get("allow_fallbacks") is not False
                or set(price) != {"prompt", "completion"}
                or any(type(value) not in (int, float) or not 0 < value <= 100 for value in price.values())):
            raise Denied("invalid_paid_deployment", 503)
    elif not model.startswith("chatgpt/"):
        raise Denied("invalid_codex_deployment", 503)
    return Candidate(target, model, provider, five_hour_threshold, price, legacy_id, weekly_threshold)


def build_candidates(role, healthy):
    pair = config["roles"].get(role)
    if pair:
        codex, paid = pair["codex"], pair["paid"]
        reason = "preferred" if pair["active"] else "role_inactive"
        if not pair["active"] or not config["codex_models"][codex]["available"]:
            if pair["active"]:
                reason = "model_unavailable"
            codex = None
    else:
        codex = role if role in config["codex_models"] else None
        paid = role if role in config["paid_models"] else None
        reason = "explicit"
    candidates = []
    if codex and config["codex_models"][codex]["available"]:
        thresholds = {field: pair[field] for field in ("five_hour_threshold", "weekly_threshold")} if pair else {}
        primary = catalog_candidate(healthy, role, "codex", **thresholds)
        if primary:
            candidates.append(primary)
        else:
            reason = "provider_unavailable"
    if paid:
        legacy_id = deployment_id(paid, "openrouter") if pair else None
        fallback = catalog_candidate(healthy, role, "openrouter", legacy_id=legacy_id)
        if fallback:
            candidates.append(fallback)
    return candidates, reason if candidates else "provider_unavailable"


def valid_account():
    upstream = Authenticator().read_account_id()
    if upstream and hashlib.sha256(upstream.encode()).hexdigest() == account:
        return account
    return None


def reject(role, profile, error):
    rejections.labels(role, error.reason, profile).inc()
    raise HTTPException(error.status, detail=f"llm_routing:{error.reason}")


def reported_usage(response):
    if hasattr(response, "model_dump"):
        response = response.model_dump()
    if not isinstance(response, dict) or not isinstance(response.get("usage"), dict):
        return None, None
    usage = response["usage"]
    total = usage.get("total_tokens")
    cost = usage.get("cost")
    return (total if type(total) is int and total >= 0 else None,
            math.ceil(cost * 1_000_000) if type(cost) in (float, int) and math.isfinite(cost) and cost >= 0 else None)


def stream_event(chunk):
    if isinstance(chunk, bytes):
        chunk = chunk.decode("utf-8", errors="replace")
    if isinstance(chunk, str):
        value = next((line[5:].strip() for line in chunk.splitlines() if line.startswith("data:")), "")
        try:
            return json.loads(value)
        except ValueError:
            return {}
    if hasattr(chunk, "model_dump"):
        return chunk.model_dump()
    return chunk if isinstance(chunk, dict) else {}


def error_usage(error):
    body = getattr(error, "body", None)
    if isinstance(body, dict) and isinstance(body.get("usage"), dict):
        return body
    response = getattr(error, "response", None)
    if isinstance(response, httpx.Response) and response.is_stream_consumed:
        try:
            return response.json()
        except (ValueError, httpx.ResponseNotRead):
            pass
    return None


async def finish(admission, outcome, response=None, earlier_usage=None):
    provider = admission.candidate.provider
    token_count, cost = reported_usage(response)
    if earlier_usage is not None:
        earlier_tokens, earlier_cost = reported_usage(earlier_usage)
        if token_count is None:
            token_count = earlier_tokens
        if cost is None:
            cost = earlier_cost
    if provider != "openrouter":
        cost = None
    try:
        settled = await settle(admission, outcome, token_count, cost)
        if settled.rowcount and token_count is not None:
            tokens_total.labels(admission.role, provider).inc(token_count)
        if settled.rowcount and cost is not None:
            paid_spend.labels(admission.role).inc(cost / 1_000_000)
    except (psycopg.Error, OSError):
        errors.labels(provider, "settlement").inc()
        logger.warning("routing settlement pending id=%s role=%s", admission.id, admission.role)


class Policy(CustomLogger):
    async def async_pre_call_hook(self, user_api_key_dict, cache, data, call_type):
        permit.set(None)
        alias = data.get("model")
        if not isinstance(alias, str):
            return data
        role = "external/codex/gpt-6.2-sol" if alias == "external/supervisor" else alias
        if role not in config["roles"] and role not in config["codex_models"] and role not in config["paid_models"]:
            return data
        profile = "default"
        try:
            if call_type not in CALLS:
                raise Denied("inference_route_unsupported", 400)
            proxy_request = data.get("proxy_server_request") or {}
            original = proxy_request.get("body") or data
            if proxy_request.get("caller_credential_fields"):
                raise Denied("client_credential_override", 400)
            headers = {key.lower(): value for key, value in (proxy_request.get("headers") or {}).items()}
            prompt_bytes, output_limit, fields = validate_body(original, headers, call_type)
            consumer, profile, session = request_identity(user_api_key_dict, original, headers)
            context = {key: original[key] for key in ("messages", "input", "previous_response_id", "conversation") if key in original}
            mapping = config["roles"].get(role)
            can_switch = mapping and mapping["active"] and config["codex_models"][mapping["codex"]]["available"]
            opaque = bool(can_switch and contains(context, OPAQUE, {"item_reference", "reasoning"}))
            media = contains(context, MEDIA, MEDIA)
            permit.set(Intent(role, profile, consumer, session, prompt_bytes, output_limit, opaque, media, asyncio.current_task()))
            data = {**data, "disable_fallbacks": True, "num_retries": 0}
            for field in fields:
                data.pop(field, None)
            data[fields[0]] = output_limit
            if data.get("stream") and "max_tokens" in fields:
                data["stream_options"] = {**(data.get("stream_options") or {}), "include_usage": True}
            return data
        except Denied as exc:
            reject(role, profile, exc)

    async def async_filter_deployments(self, model, healthy_deployments, messages,
                                       request_kwargs=None, parent_otel_span=None):
        intent = permit.get()
        if intent is None:
            return [item for item in healthy_deployments if not item["model_info"]["id"].startswith("routing:")]
        by_id = {item["model_info"]["id"]: item for item in healthy_deployments}
        if intent.admission:
            item = by_id.get(intent.admission.candidate.id)
            return [item] if item else []
        try:
            candidates, reason = build_candidates(intent.role, by_id)
            if intent.media:
                candidates = [candidate for candidate in candidates if candidate.provider == "codex"]
                if not candidates:
                    raise Denied("media_route_unavailable", 400)
            intent.admission = await reserve(config, candidates, intent.consumer, intent.session, intent.role,
                                              intent.profile, valid_account(), intent.prompt_bytes,
                                              intent.output_limit, reason, intent.opaque_state)
        except Denied as exc:
            reject(intent.role, intent.profile, exc)
        except (psycopg.Error, OSError):
            errors.labels("none", "database").inc()
            reject(intent.role, intent.profile, Denied("policy_state_unavailable", 503))
        admission = intent.admission
        if admission.candidate.provider == "codex":
            intent.lease_task = asyncio.create_task(hold_codex_slot(intent))
        routes.labels(intent.role, admission.candidate.provider, admission.reason, intent.profile).inc()
        for limit in admission.warnings:
            warnings.labels(intent.role, limit, intent.profile).inc()
        logger.info("routing admitted id=%s role=%s provider=%s reason=%s profile=%s", admission.id,
                    intent.role, admission.candidate.provider, admission.reason, intent.profile)
        return [by_id[admission.candidate.id]]

    async def async_pre_call_deployment_hook(self, kwargs, call_type):
        model = kwargs.get("model") or ""
        target = (kwargs.get("model_info") or {}).get("id", "")
        intent = permit.get()
        if not target.startswith("routing:") and not model.startswith("chatgpt/") and intent is None:
            return
        admission = intent.admission if intent else None
        if (admission is None or target != admission.candidate.id
                or model not in {admission.candidate.model, admission.candidate.model.partition("/")[2]}):
            errors.labels("none", "deployment_gate").inc()
            raise HTTPException(503, detail="llm_routing:deployment_gate")
        if admission.candidate.provider == "codex" and not valid_account():
            raise HTTPException(503, detail="llm_routing:quota_binding")
        admission.gated = True

    async def async_post_call_success_hook(self, data, user_api_key_dict, response):
        intent = permit.get()
        if intent and intent.admission and intent.admission.gated and not data.get("stream"):
            if intent.lease_task:
                intent.lease_task.cancel()
            await finish(intent.admission, "completed", response)

    async def async_post_call_streaming_iterator_hook(self, user_api_key_dict, response, request_data):
        intent = permit.get()
        if not intent or not intent.admission or not intent.admission.gated:
            async for part in response:
                yield part
            return
        intent.owner = asyncio.current_task()
        terminal = None
        try:
            async for part in response:
                event = stream_event(part)
                if isinstance(event, dict):
                    if event.get("type") in {"response.completed", "response.incomplete"}:
                        terminal = event.get("response")
                    elif event.get("usage"):
                        terminal = event
                    if isinstance(terminal, dict) and isinstance(terminal.get("usage"), dict):
                        intent.stream_usage = terminal
                yield part
            if terminal:
                await finish(intent.admission, "completed", terminal)
        finally:
            if intent.lease_task:
                intent.lease_task.cancel()

    async def async_post_call_failure_hook(self, request_data, original_exception, user_api_key_dict, traceback_str=None):
        intent = permit.get()
        if intent and intent.lease_task:
            intent.lease_task.cancel()
        if intent and intent.admission and intent.admission.gated:
            provider = intent.admission.candidate.provider
            status = getattr(original_exception, "status_code", None)
            errors.labels(provider, "upstream_limit" if status in {401, 403, 429} else "upstream_failure").inc()
            if status in {401, 403, 429, 500, 502, 503, 504}:
                await finish(intent.admission, "failed", error_usage(original_exception), earlier_usage=intent.stream_usage)


policy = Policy()
