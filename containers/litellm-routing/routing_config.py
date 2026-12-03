"""Read the deployment policy and materialize LiteLLM's catalog."""
import argparse
import copy
import json
import os
from pathlib import Path

import yaml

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
    for name in ("codex_models", "paid_models", "roles", "profiles"):
        require(isinstance(config[name], dict) and config[name], f"{name} must be a non-empty object")
    for alias, item in config["codex_models"].items():
        require(alias.startswith(CODEX_PREFIX) and item["model"] == "chatgpt/" + alias.removeprefix(CODEX_PREFIX),
                f"Invalid Codex model: {alias}")
        require(type(item["available"]) is bool and type(item["manual_only"]) is bool,
                f"Invalid Codex flags: {alias}")
    for alias, item in config["paid_models"].items():
        require(alias.startswith(PAID_PREFIX) and item["model"].startswith("openrouter/"), f"Invalid paid model: {alias}")
        require(set(item["max_price"]) == {"prompt", "completion"}
                and all(type(price) in (float, int) and 0 < price <= 100 for price in item["max_price"].values()),
                f"Invalid price ceilings: {alias}")
    for alias, role in config["roles"].items():
        require(alias.startswith("agent/") and role["paid"] in config["paid_models"], f"Invalid role: {alias}")
        codex = config["codex_models"][role["codex"]]
        require(not codex["manual_only"], f"Manual-only Codex model assigned to role: {alias}")
        require(type(role["active"]) is bool and 0 < role["threshold"] <= 100, f"Invalid quota threshold: {alias}")
    require("default" in config["profiles"], "Default workload profile required")
    for profile in config["profiles"].values():
        for limit in ("token_units_per_minute", "token_units_per_hour", "requests_per_minute", "requests_per_hour",
                      "microusd_per_day", "session_token_units", "session_requests", "session_microusd"):
            require(type(profile[limit]) is int and profile[limit] > 0, f"Invalid profile limit: {limit}")
        require(0 < profile["warning_fraction"] < 1, "Invalid warning fraction")
    for alias in config.get("consumer_profiles", {}).values():
        require(alias in config["profiles"], f"Unknown profile: {alias}")
    return config


def build_catalog(base, config):
    """Use the same settings for each alias and the equivalent role deployment."""
    generated = copy.deepcopy(base)
    deployments = {entry["model_name"]: entry for entry in generated["model_list"]}
    groups = generated["router_settings"]["model_group_alias"]
    for alias, item in config["codex_models"].items():
        if not item["available"]:
            require(alias not in deployments, f"Unavailable model configured in LiteLLM: {alias}")
            continue
        if alias not in deployments:
            deployments[alias] = {"model_name": alias, "litellm_params": {"use_chat_completions_api": False},
                                  "model_info": {"mode": "responses"}}
            generated["model_list"].append(deployments[alias])
        deployments[alias]["litellm_params"]["model"] = item["model"]
        configure_deployment(deployments[alias], alias, "codex", config)
    for alias, paid in config["paid_models"].items():
        entry = deployments[alias]
        require(entry["litellm_params"]["model"] == paid["model"], f"Invalid provider: {alias}")
        provider = entry["litellm_params"].setdefault("extra_body", {}).setdefault("provider", {})
        provider.update(max_price=paid["max_price"], allow_fallbacks=False, require_parameters=True)
        entry["litellm_params"]["use_chat_completions_api"] = True
        configure_deployment(entry, alias, "openrouter", config)
    for alias, role in config["roles"].items():
        groups.pop(alias, None)
        candidates = [(role["paid"], "openrouter")]
        if role["active"] and config["codex_models"][role["codex"]]["available"]:
            candidates.append((role["codex"], "codex"))
        for target, provider in candidates:
            entry = copy.deepcopy(deployments[target])
            entry["model_name"] = alias
            configure_deployment(entry, alias, provider, config)
            generated["model_list"].append(entry)
    generated["litellm_settings"]["callbacks"].append("routing_hook.policy")
    return generated


def configure_deployment(entry, alias, provider, config):
    entry.setdefault("model_info", {})["id"] = deployment_id(alias, provider)
    entry["litellm_params"].update(num_retries=0, timeout=config["lease_seconds"] - 60)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    generated = build_catalog(yaml.safe_load(args.base.read_text()), read_config())
    args.output.write_text(yaml.safe_dump(generated, sort_keys=False))


if __name__ == "__main__":
    main()
