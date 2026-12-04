"""Read and validate the routing policy."""
import json
import os
from pathlib import Path

CONFIG_PATH = Path(os.environ.get("ROUTING_CONFIG", "/etc/llm-routing/policy.json"))
CODEX_PREFIX = "external/codex/"
PAID_PREFIX = "external/openrouter/"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def deployment_id(alias, provider):
    return f"routing:{provider}:{alias}"


def read_config(path=CONFIG_PATH):
    config = json.loads(path.read_text())
    require(config["version"] == 1, "Unsupported routing policy version")
    for key in ("stale_seconds", "session_idle_seconds", "lease_seconds", "max_request_bytes",
                "max_output_tokens", "default_output_tokens", "codex_parallel", "codex_requests_per_minute",
                "codex_token_units_per_hour", "global_microusd_per_day", "provider_cooldown_seconds"):
        require(type(config[key]) is int and config[key] > 0, f"Invalid policy number: {key}")
    require(config["default_output_tokens"] <= config["max_output_tokens"], "Output cap exceeded by default")
    require(config["lease_seconds"] > 60, "Lease must outlast the connection and upstream request deadlines")
    for name in ("codex_models", "roles", "profiles"):
        require(isinstance(config[name], dict) and config[name], f"{name} must be a non-empty object")
    for alias, item in config["codex_models"].items():
        require(alias.startswith(CODEX_PREFIX), f"Invalid Codex alias: {alias}")
        require(type(item["available"]) is bool and type(item["manual_only"]) is bool,
                f"Invalid Codex flags: {alias}")
        parallel = item.setdefault("max_parallel_requests", config["codex_parallel"])
        require(type(parallel) is int and parallel > 0, f"Invalid Codex parallel request limit: {alias}")
    require(isinstance(config["paid_models"], list)
            and all(isinstance(alias, str) and alias.startswith(PAID_PREFIX) for alias in config["paid_models"]),
            "Invalid managed OpenRouter aliases")
    for alias, role in config["roles"].items():
        require(alias.startswith("agent/") and role["paid"] in config["paid_models"], f"Invalid role: {alias}")
        codex = config["codex_models"][role["codex"]]
        require(not codex["manual_only"], f"Manual-only Codex model assigned to role: {alias}")
        require(type(role["active"]) is bool, f"Invalid role activation: {alias}")
        for field in ("five_hour_threshold", "weekly_threshold"):
            threshold = role.setdefault(field, role.get("threshold"))
            require(type(threshold) in (int, float) and 0 < threshold <= 100, f"Invalid {field}: {alias}")
    require("default" in config["profiles"], "Default workload profile required")
    throughput_limits = ("token_units_per_minute", "token_units_per_hour", "requests_per_minute", "requests_per_hour",
                         "session_token_units", "session_requests")
    for profile in config["profiles"].values():
        for limit in (*throughput_limits, "microusd_per_day", "session_microusd"):
            require(type(profile[limit]) is int and profile[limit] > 0, f"Invalid profile limit: {limit}")
        codex_limits = profile.get("codex_limits", {})
        require(isinstance(codex_limits, dict), "Codex limits must be an object")
        for limit, value in codex_limits.items():
            require(limit in throughput_limits and type(value) is int and value > 0, f"Invalid Codex limit: {limit}")
        require(0 < profile["warning_fraction"] < 1, "Invalid warning fraction")
    for alias in config.get("consumer_profiles", {}).values():
        require(alias in config["profiles"], f"Unknown profile: {alias}")
    return config
