"""Quota-based deployment filtering and request compatibility checks."""
import asyncio
import hashlib
import logging
import os
import time

from fastapi import HTTPException
from litellm.integrations.custom_logger import CustomLogger
from litellm.llms.chatgpt.authenticator import Authenticator
from prometheus_client import Counter, Gauge

from routing_config import read_config
from routing_policy import quota_denial
import routing_store

logger = logging.getLogger("llm_routing")
config = read_config()
account = os.environ["ROUTING_ACCOUNT_SHA256"]
MANAGED = ("agent/supervisor", "agent/coder", "agent/worker", "agent/lightweight")
CODEX_PREFIX = "routing:codex:"
OVERRIDES = {
    "api_base", "base_url", "api_key", "custom_llm_provider", "chatgpt_auth_file",
    "extra_headers", "headers", "model_list", "models", "provider", "route", "plugins",
    "specific_deployment", "router_settings_override", "deployment_id", "fallbacks",
    "context_window_fallbacks", "content_policy_fallbacks", "num_retries", "max_fallbacks",
    "disable_fallbacks", "order", "routing_strategy", "allowed_fails", "cooldown_time",
    "mock_response", "mock_tool_calls", "model_info", "user_config",
}
ROUTING_HEADERS = {
    "x-litellm-model-id", "x-litellm-num-retries", "x-litellm-fallbacks",
    "chatgpt-account-id", "x-chatgpt-account-id", "x-chatgpt-access-token",
    "x-litellm-chatgpt-account-id", "x-litellm-chatgpt-access-token",
}
routes = Counter("llm_routing_requests", "Quota routing decisions", ("role", "provider", "reason"))
rejections = Counter("llm_routing_rejections", "Requests rejected by routing policy", ("role", "reason"))
quota_errors = Counter("llm_routing_quota_errors", "Quota snapshot read errors")
eligible = Gauge("llm_routing_codex_eligible", "Whether Codex is eligible")
_snapshot = None
_snapshot_until = 0.0
_snapshot_error = False
_snapshot_lock = asyncio.Lock()
_account_until = 0.0
_account_matches = False
_last_provider = None


async def decide(model):
    global _snapshot, _snapshot_until, _snapshot_error, _account_until, _account_matches
    async with _snapshot_lock:
        if time.monotonic() >= _snapshot_until:
            try:
                _snapshot = await routing_store.observation()
                _snapshot_error = False
            except Exception:
                _snapshot = None
                _snapshot_error = True
                quota_errors.inc()
            _snapshot_until = time.monotonic() + 5
        if _snapshot_error:
            return "quota_unavailable"
        try:
            reason = quota_denial(_snapshot, time.time(), account, config["thresholds"]["five_hour"],
                                  config["stale_seconds"], weekly_threshold=config["thresholds"]["weekly"])
        except Exception:
            _snapshot_error = True
            quota_errors.inc()
            return "quota_unavailable"
        if reason is not None:
            return reason
        if time.monotonic() >= _account_until:
            try:
                upstream = Authenticator().read_account_id()
                _account_matches = bool(upstream and account and hashlib.sha256(upstream.encode()).hexdigest() == account)
            except Exception:
                _account_matches = False
            _account_until = time.monotonic() + 60
        return None if _account_matches else "account_mismatch"


def contains(value):
    if isinstance(value, dict):
        return (value.get("type") == "item_reference"
                or any(key in {"encrypted_content", "file_id", "item_reference"} or contains(item)
                       for key, item in value.items()))
    if isinstance(value, list):
        return any(contains(item) for item in value)
    return False


def reasoning_item(value):
    if isinstance(value, dict):
        return value.get("type") == "reasoning" or any(reasoning_item(v) for v in value.values())
    if isinstance(value, list):
        return any(reasoning_item(v) for v in value)
    return False


class Policy(CustomLogger):
    async def async_filter_deployments(self, model, healthy_deployments, messages,
                                       request_kwargs=None, parent_otel_span=None):
        global _last_provider
        if model not in MANAGED:
            return healthy_deployments
        reason = await decide(model)
        provider = "codex" if reason is None else "openrouter"
        routes.labels(model, provider, reason or "eligible").inc()
        eligible.set(int(reason is None))
        if provider != _last_provider:
            logger.info("Quota routing provider transition: %s (%s)", provider, reason or "eligible")
            _last_provider = provider
        if reason is None:
            return healthy_deployments
        return [d for d in healthy_deployments if not d["model_info"]["id"].startswith(CODEX_PREFIX)]

    async def async_pre_call_hook(self, user_api_key_dict, cache, data, call_type):
        model = data.get("model")
        if model not in MANAGED:
            return data
        proxy = data.get("proxy_server_request") or {}
        original = proxy.get("body") or data
        if not isinstance(original, dict):
            original = data
        headers = {key.lower(): value for key, value in (proxy.get("headers") or {}).items()}
        reason = None
        if OVERRIDES.intersection(original) or ROUTING_HEADERS.intersection(headers):
            reason = "client_routing_override"
        elif (original.get("previous_response_id") or original.get("conversation") or contains(original)
              or reasoning_item(original.get("input")) or reasoning_item(original.get("messages"))):
            reason = "provider_owned_state"
        if reason:
            rejections.labels(model, reason).inc()
            raise HTTPException(status_code=400, detail=f"llm_routing:{reason}")
        return data


policy = Policy()
