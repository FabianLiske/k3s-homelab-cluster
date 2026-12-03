"""Single-role routing contract probe for the pinned LiteLLM image."""
import json
import os
import time
from contextvars import ContextVar
from pathlib import Path

from fastapi import HTTPException, Request
from litellm.integrations.custom_logger import CustomLogger
from litellm.proxy._types import UserAPIKeyAuth

ROLE = "agent/probe"
CODEX = "probe-codex"
PAID = "probe-paid"
MODELS = {CODEX: "chatgpt/gpt-6.2-sol", PAID: "openrouter/z-ai/glm-5.3"}
SNAPSHOT = Path(os.environ.get("PROBE_SNAPSHOT", "/tmp/quota.json"))
UNSUPPORTED_OVERRIDES = {
    "api_base", "api_key", "extra_headers", "specific_deployment",
    "router_settings_override", "fallbacks", "context_window_fallbacks",
    "content_policy_fallbacks", "custom_llm_provider",
}
admitted = ContextVar("probe_admission", default=None)


def event(name, **fields):
    print("PROBE " + json.dumps({"event": name, **fields}), flush=True)


async def fixture_auth(request: Request, api_key: str):
    """Fixture only. Do not configure this on a real gateway."""
    if api_key != "fixture-consumer-key":
        raise HTTPException(401, detail="Invalid fixture key")
    return UserAPIKeyAuth(api_key=api_key, user_id="fixture-consumer", models=[ROLE])


def target(path, now):
    try:
        snapshot = json.loads(path.read_text())
        age = now - snapshot["observed_at"]
        bucket = snapshot["buckets"]["codex"]
        if snapshot["status"] != "ok" or not 0 <= age < 180 or bucket["blocked"] is not False:
            return PAID
        for duration in ("300", "10080"):
            window = bucket["windows"][duration]
            if not (0 <= window["used_percent"] < 75 and window["resets_at"] > now):
                return PAID
        return CODEX
    except (OSError, ValueError, TypeError, KeyError):
        return PAID


def contains_opaque_state(value):
    if isinstance(value, dict):
        return any(
            (key in {"previous_response_id", "conversation", "encrypted_content", "file_id"} and bool(item))
            or contains_opaque_state(item)
            for key, item in value.items()
        )
    return isinstance(value, list) and any(map(contains_opaque_state, value))


def metadata(data):
    return data.get("litellm_metadata") or data.get("metadata") or {}


class Policy(CustomLogger):
    async def async_pre_call_hook(self, user_api_key_dict, cache, data, call_type):
        admitted.set(None)
        if data.get("model") != ROLE or call_type not in {"completion", "acompletion", "responses", "aresponses"}:
            raise HTTPException(403, detail="Route outside fixture")
        original = (data.get("proxy_server_request") or {}).get("body") or {}
        if any(data.get(field) is not None or original.get(field) is not None
               for field in UNSUPPORTED_OVERRIDES):
            raise HTTPException(400, detail="Fixture disallows client routing and credential overrides")
        if contains_opaque_state(data):
            raise HTTPException(409, detail="Portable context required")
        choice = target(SNAPSHOT, time.time())
        admitted.set(choice)
        event("admitted", role=data["model"], consumer=user_api_key_dict.key_alias or user_api_key_dict.user_id,
              session=metadata(data).get("session_id"), call_id=data.get("litellm_call_id"),
              selected=choice, call_type=call_type)
        return {**data, "disable_fallbacks": True, "num_retries": 0}

    async def async_filter_deployments(self, model, healthy_deployments, messages,
                                       request_kwargs=None, parent_otel_span=None):
        choice = admitted.get()
        event("filter", model=model, choice=choice)
        selected = PAID if os.environ.get("PROBE_MISROUTE") == "1" else choice
        return [item for item in healthy_deployments if item["model_info"]["id"] == selected]

    async def async_pre_call_deployment_hook(self, kwargs, call_type):
        choice = admitted.get()
        info = kwargs.get("model_info") or {}
        model = kwargs.get("model")
        event("gate", choice=choice, actual=info.get("id"), model=model, call_type=str(call_type))
        if (choice is None or info.get("id") != choice
                or model not in {MODELS[choice], MODELS[choice].partition("/")[2]}):
            raise HTTPException(403, detail="Deployment outside admission")

    async def async_log_success_event(self, kwargs, response_obj, start_time, end_time):
        usage = getattr(response_obj, "usage", None)
        if usage is None and isinstance(response_obj, dict):
            usage = response_obj.get("usage")
        params = kwargs.get("litellm_params") or {}
        event("success", usage=usage.model_dump() if hasattr(usage, "model_dump") else usage,
              session=metadata(params).get("session_id"), call_id=kwargs.get("litellm_call_id"))

    async def async_log_failure_event(self, kwargs, response_obj, start_time, end_time):
        params = kwargs.get("litellm_params") or {}
        event("failure", session=metadata(params).get("session_id"), call_id=kwargs.get("litellm_call_id"))


policy = Policy()
