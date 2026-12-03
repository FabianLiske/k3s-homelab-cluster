"""Check the gateway from inside its Kubernetes container without printing secrets."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import time
import urllib.error
import urllib.request
import uuid

BASE_URL = "http://127.0.0.1:4000"
MCP_GROUPS = {"knowledge", "ocireg", "pricecheck", "trilium", "unifi"}
GATEWAY_MODELS = {
    "agent/coder", "agent/decision", "agent/lightweight", "agent/supervisor", "agent/worker",
    "external/codex/gpt-6.2-sol", "external/supervisor", "local/qwen-3-embedding-0.6b",
    "local/qwen-3.8-27b", "external/openrouter/deepseek-v4.1-flash-1017",
    "external/openrouter/glm-5.3", "external/openrouter/glm-5.3-flash",
    "external/openrouter/jev-1.14", "external/openrouter/solar-mini-4-5",
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def request(path, key, payload=None, session=None):
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json, text/event-stream"}
    if session:
        headers["X-LLM-Session-Id"] = session
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode()
    req = urllib.request.Request(BASE_URL + path, data=body, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            return response.read(2_000_000).decode()
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"{path} returned HTTP {error.code}") from None


def events(body):
    if body.lstrip().startswith("{"):
        return [json.loads(body)]
    return [json.loads(data) for line in body.splitlines() if line.startswith("data:")
            and (data := line[5:].strip()) not in {"", "[DONE]"}]


def gateway_checks(key, *, routed):
    request("/health/liveliness", key)
    models = {item["id"] for item in json.loads(request("/v1/models", key))["data"]}
    codex_aliases = {"external/codex/gpt-6.2-astra", "external/codex/gpt-6.1-terra", "external/codex/gpt-6-luna"}
    expected = GATEWAY_MODELS | codex_aliases if routed else GATEWAY_MODELS
    require(expected <= models, f"Missing baseline model aliases: {sorted(expected - models)}")
    print(f"Gateway healthy, all {len(expected)} expected model aliases present")

    payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    replies = events(request("/mcp", key, payload))
    tools = next((reply.get("result", {}).get("tools") for reply in replies if reply.get("id") == 1), None)
    require(isinstance(tools, list) and bool(tools), "MCP tools/list returned an empty or invalid catalog")
    groups = {item["name"].split("-", 1)[0] for item in tools}
    require(MCP_GROUPS <= groups, f"Missing MCP integrations: {sorted(MCP_GROUPS - groups)}")
    print(f"MCP tools/list returned {len(tools)} tools across {len(groups)} integrations")


async def routed_checks(key, model=None, provider=None, *, tool=False):
    from routing_config import read_config
    from routing_store import connect, quota_denial, scope

    config = read_config(Path(os.environ.get("ROUTING_CONFIG", "/etc/llm-routing/policy.json")))
    role = "external/codex/gpt-6.2-sol" if model == "external/supervisor" else model
    if role is not None:
        require(any(role in config[group] for group in ("roles", "codex_models", "paid_models")),
                "Live smoke requires a managed routing alias")
    async with await connect("gateway") as db:
        cur = await db.execute("SELECT observation FROM llm_routing.quota WHERE name = 'subscription'")
        row = await cur.fetchone()
        require(row is not None, "Missing collector snapshot")
        reason = quota_denial(row["observation"], time.time(), os.environ["ROUTING_ACCOUNT_SHA256"], 101,
                              config["stale_seconds"])
        require(reason in (None, "quota_blocked"), f"Collector snapshot invalid: {reason}")
        print("Collector snapshot is fresh and matches the configured account and workspace")
        if model is None:
            return

        if provider == "codex":
            mapping = config["roles"].get(role)
            if mapping:
                require(mapping["active"] and config["codex_models"][mapping["codex"]]["available"],
                        "The requested role has no active Codex target")
            five_hour_threshold = mapping["five_hour_threshold"] if mapping else 100
            weekly_threshold = mapping["weekly_threshold"] if mapping else 100
            reason = quota_denial(row["observation"], time.time(), os.environ["ROUTING_ACCOUNT_SHA256"],
                                  five_hour_threshold, config["stale_seconds"], weekly_threshold=weekly_threshold)
            require(reason is None, f"Codex would be ineligible before inference: {reason}")

        suffix = uuid.uuid4().hex
        alias = f"routing-smoke-{suffix}"
        record = json.loads(request("/key/generate", key, {"models": [model], "key_alias": alias, "duration": "10m"}))
        test_key = record["key"]
        try:
            payload = {"model": model, "input": "Respond with OK.", "max_output_tokens": 64, "stream": True}
            if tool:
                function = {"type": "function", "name": "smoke_check", "parameters": {"type": "object", "properties": {}}}
                payload.update(input="Call the smoke_check function once.", tool_choice="required", tools=[function])
            reply = events(request("/v1/responses", test_key, payload, session=suffix))
            terminal_types = {"response.completed", "response.incomplete", "response.failed"}
            terminal = next((event for event in reversed(reply) if event.get("type") in terminal_types), {})
            completed = terminal.get("type") == "response.completed"
            incomplete_details = (terminal.get("response") or {}).get("incomplete_details") or {}
            capped = terminal.get("type") == "response.incomplete" and incomplete_details.get("reason") == "max_output_tokens"
            require(completed or (capped and not tool),
                    f"Unexpected stream result: {terminal.get('type', 'no terminal event')}")
            if tool:
                require(any(event.get("type") == "response.output_item.done" and
                            event.get("item", {}).get("name") == "smoke_check" for event in reply),
                        "Stream lacks the requested function call")
            identity = os.environ["ROUTING_IDENTITY_KEY"]
            consumer = scope(identity, "consumer", alias)
            session = scope(identity, consumer, suffix)
            cur = await db.execute("SELECT role, provider, outcome FROM llm_routing.attempt WHERE consumer = %s AND session = %s",
                                   (consumer, session))
            rows = await cur.fetchall()
            require(rows == [{"role": role, "provider": provider, "outcome": "completed"}],
                    "Ledger does not record one completed attempt on the expected provider")
            result = "reached the smoke output cap" if capped else "completed the smoke request"
            print(f"{model} {result} via {provider} in one streamed attempt")
        finally:
            request("/key/delete", key, {"keys": [test_key]})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--routed", action="store_true", help="Require the new model catalog and collector snapshot")
    parser.add_argument("--model", help="Send one live inference request for this alias")
    parser.add_argument("--provider", choices=["codex", "openrouter"], help="Expected provider for the live request")
    parser.add_argument("--tool", action="store_true", help="Request a streamed function call in the live test")
    args = parser.parse_args()
    if bool(args.model) != bool(args.provider) or (args.model and not args.routed) or (args.tool and not args.model):
        parser.error("--model requires --routed and --provider, and --tool requires --model")
    key = os.environ["LITELLM_MASTER_KEY"]
    try:
        gateway_checks(key, routed=args.routed)
        if args.routed:
            asyncio.run(routed_checks(key, args.model, args.provider, tool=args.tool))
    except RuntimeError as error:
        parser.exit(1, f"Smoke check failed: {error}\n")


if __name__ == "__main__":
    main()
