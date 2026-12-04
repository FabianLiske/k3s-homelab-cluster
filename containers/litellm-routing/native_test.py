"""Exercise the packaged callback on native virtual keys and PostgreSQL."""
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import http.client
import json
import math
from os import environ
from pathlib import Path
from queue import Queue
import subprocess
import tempfile
import threading
import time
import urllib.error
from unittest.mock import patch
from uuid import uuid4

import httpx
import psycopg
from psycopg.types.json import Jsonb
import yaml

from probe import ARRIVALS, MASTER, Upstream, ThreadingHTTPServer, request
from litellm.llms.chatgpt.authenticator import Authenticator
from routing_config import deployment_id, read_config

ROLE = "agent/supervisor"
CODEX = "external/codex/gpt-6.2-sol"
ASTRA = "external/codex/gpt-6.2-astra"
PAID = "external/openrouter/glm-5.3"
WIRE = []
ACCOUNT = hashlib.sha256(b"fixture-account").hexdigest()
CHAT = {"messages": [{"role": "user", "content": "Hi"}], "max_tokens": 64}
RESPONSES = {"input": "Hi", "max_output_tokens": 64}
ROLES = (
    (ROLE, CODEX, "chatgpt/gpt-6.2-sol", PAID, "openrouter/z-ai/glm-5.3", 80, 90),
    ("agent/coder", "external/codex/gpt-6.1-terra", "chatgpt/gpt-6.1-terra",
     "external/openrouter/deepseek-v4.1-flash-1017", "openrouter/deepseek/deepseek-v4.1-flash-1017", 90, 80),
    ("agent/worker", "external/codex/gpt-6-luna", "chatgpt/gpt-6-luna",
     "external/openrouter/glm-5.3-flash", "openrouter/z-ai/glm-5.3-flash", 90, 60),
    ("agent/lightweight", "external/codex/gpt-6-luna", "chatgpt/gpt-6-luna",
     "external/openrouter/solar-mini-4-5", "openrouter/upstage/solar-mini-4-5", 90, 40),
)


class WireProbe(Upstream):
    holding = Queue()
    release = threading.Event()

    def codex(self, data, tools):
        WIRE.append(data)
        if "probe-hold-codex" in json.dumps(data["input"]):
            self.holding.put(data["model"])
            if not self.release.wait(timeout=20):
                self.send_error(504)
                return
        super().codex(data, tools)

    def paid(self, data, tools):
        WIRE.append(data)
        payload = json.dumps(data)
        if "probe-paid-mid-429" in payload:
            base = {"id": "chatcmpl-mock", "created": 1, "model": data["model"], "object": "chat.completion.chunk"}
            self.send([
                {**base, "choices": [{"index": 0, "delta": {"role": "assistant", "content": "fixture partial answer"},
                                      "finish_reason": None}]},
                {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "error"}],
                 "error": {"code": 429, "message": "fixture rate limit"}},
            ], stream=True)
            return
        if "probe-priced-input" in payload:
            self.send({"id": "chatcmpl-mock", "created": 1, "model": data["model"], "object": "chat.completion",
                       "choices": [{"index": 0, "message": {"role": "assistant", "content": "fixture"}, "finish_reason": "stop"}],
                       "usage": {"prompt_tokens": 8000, "completion_tokens": 3, "total_tokens": 8003, "cost": 0.0048093}})
            return
        if "probe-paid-429" in payload:
            self.send_error(429)
            return
        super().paid(data, tools)

    def send(self, body, stream=False):
        response_id = f"chatcmpl-{uuid4().hex}"
        for item in body if stream else [body]:
            if isinstance(item, dict) and item.get("id") == "chatcmpl-mock":
                item["id"] = response_id
        super().send(body, stream)


def check_oauth_refresh():
    claims = base64.urlsafe_b64encode(json.dumps({"exp": int(time.time()) + 600}).encode()).decode().rstrip("=")
    access_token = f"e30.{claims}.fixture"
    seen = []

    def refresh(url, **kwargs):
        seen.append(kwargs["json"]["refresh_token"])
        time.sleep(0.1)
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "access_token": access_token, "id_token": "fixture",
            "refresh_token": "rotated-fixture-refresh",
        })

    with tempfile.TemporaryDirectory() as work:
        auth = Path(work) / "auth.json"
        auth.write_text(json.dumps({"access_token": "expired-fixture", "refresh_token": "fixture-refresh",
                                    "account_id": "fixture-account", "expires_at": 1}))
        before = auth.stat().st_ino
        barrier = threading.Barrier(8)

        def acquire(_):
            barrier.wait(timeout=10)
            return Authenticator(auth_file=str(auth)).get_access_token()

        with patch("litellm.llms.chatgpt.authenticator.get_httpx_client") as client:
            client.return_value.post.side_effect = refresh
            with ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(acquire, range(8)))

        assert results == [access_token] * 8 and seen == ["fixture-refresh"], len(seen)
        stored = json.loads(auth.read_text())
        assert stored["refresh_token"] == "rotated-fixture-refresh"
        assert stored["account_id"] == "fixture-account"
        assert auth.stat().st_ino != before and auth.stat().st_mode & 0o777 == 0o600
    print("PASS eight simultaneous token reads performed one refresh and atomically saved the rotated token", flush=True)


def set_quota(used=10, *, weekly=15, age=0, status="ok"):
    now = int(time.time())
    sample = {"status": status, "account_fingerprint": ACCOUNT, "workspace_fingerprint": ACCOUNT,
              "observed_at": now - age, "buckets": {"codex": {"blocked": False, "windows": {
                  "300": {"used_percent": used, "resets_at": now + 3600},
                  "10080": {"used_percent": weekly, "resets_at": now + 12000},
              }}}}
    with psycopg.connect("host=127.0.0.1 dbname=litellm_routing user=llm_routing_collector password=fixture-collector") as db:
        db.execute("INSERT INTO llm_routing.quota (name, observation) VALUES ('subscription', %s) "
                   "ON CONFLICT (name) DO UPDATE SET observation=excluded.observation", (Jsonb(sample),))


def rows():
    with psycopg.connect("host=127.0.0.1 dbname=litellm_routing user=llm_routing_gateway password=fixture-gateway") as db:
        return db.execute("SELECT role, provider, consumer, session, outcome, actual_tokens FROM llm_routing.attempt ORDER BY admitted_at").fetchall()


def invoke(key, model, route, payload, expected, provider=None, *, session="test", headers=None):
    ARRIVALS.clear()
    WIRE.clear()
    status, result = request(f"/v1/{route}", {"model": model, **payload}, key, session=session, headers=headers)
    assert status == expected, (model, route, expected, status, result[:1200])
    assert [entry[0] for entry in ARRIVALS] == ([provider] if provider else []), (ARRIVALS, result[:1000])
    if provider:
        assert len(WIRE) == 1, WIRE
        data = WIRE[0]
        if provider == "paid":
            assert data.get("max_tokens", data.get("max_completion_tokens")) == 64, data
            assert data["provider"]["max_price"]["prompt"] > 0 and not data["provider"]["allow_fallbacks"], data
        else:
            assert data["max_output_tokens"] == 64, data
    print(f"PASS {model} {route} status={status} provider={provider} stream={payload.get('stream', False)}", flush=True)
    return result


def check_native_spend(key):
    set_quota(90)
    expected = {}
    for alias in (ROLE, PAID):
        for route, payload in (("chat/completions", CHAT), ("responses", RESPONSES)):
            for stream in (False, True):
                session = f"spend-{alias}-{route}-{int(stream)}"
                invoke(key, alias, route, {**payload, "stream": stream}, 200, "paid", session=session)
                expected[session] = (alias, deployment_id(alias, "openrouter"),
                                     "openrouter/z-ai/glm-5.3", "openrouter", 16, 0.00001)
    with psycopg.connect(environ["DATABASE_URL"], autocommit=True) as db:
        for _ in range(25):
            logs = db.execute(
                'SELECT session_id, model_group, model_id, model, custom_llm_provider, total_tokens, spend '
                'FROM "LiteLLM_SpendLogs" WHERE session_id = ANY(%s)', (list(expected),)
            ).fetchall()
            if len(logs) >= len(expected):
                break
            time.sleep(1)
    assert len(logs) == len(expected) and {session: tuple(fields) for session, *fields in logs} == expected, logs
    print("PASS native OpenRouter spend logs for role and direct alias, Chat and Responses, JSON and SSE", flush=True)


def check_paid_429_settlement(key):
    invoke(key, PAID, "responses", {**RESPONSES, "input": "probe-paid-429"}, 429, "paid",
           session="upstream-429")
    with psycopg.connect(environ["DATABASE_URL"], dbname="litellm_routing") as db:
        row = db.execute("SELECT outcome, actual_tokens, actual_microusd FROM llm_routing.attempt "
                         "ORDER BY admitted_at DESC LIMIT 1").fetchone()
        assert row == ("failed", None, None), row
    for route, payload in (
        ("chat/completions", {**CHAT, "messages": [{"role": "user", "content": "probe-paid-mid-429"}]}),
        ("responses", {**RESPONSES, "input": "probe-paid-mid-429"}),
    ):
        reply = invoke(key, PAID, route, {**payload, "stream": True}, 200, "paid", session=f"partial-{route}")
        assert "fixture partial answer" in reply, reply
        with psycopg.connect(environ["DATABASE_URL"], dbname="litellm_routing") as db:
            row = db.execute("SELECT outcome, actual_tokens, actual_microusd FROM llm_routing.attempt "
                             "ORDER BY admitted_at DESC LIMIT 1").fetchone()
            assert row == ("failed", None, None), row
    print("PASS upstream 429 retains the reservation when usage is unknown, including after partial output", flush=True)


def check_paid_input_reservation():
    status, result = request("/key/generate", {"models": [PAID], "key_alias": "price-fixture"}, MASTER)
    assert status == 200, status
    key = json.loads(result)["key"]
    payload = {**CHAT, "messages": [{"role": "user", "content": "probe-priced-input" + "Aa4!" * 3000}]}
    invoke(key, PAID, "chat/completions", payload, 200, "paid", session="priced-input")
    with psycopg.connect(environ["DATABASE_URL"], dbname="litellm_routing") as db:
        reserved_tokens, reserved_cost, actual_cost = db.execute(
            "SELECT token_units, reserved_microusd, actual_microusd "
            "FROM llm_routing.attempt ORDER BY admitted_at DESC LIMIT 1"
        ).fetchone()
    assert reserved_tokens < 5000 and actual_cost == 4810 and 4810 < reserved_cost < 6000
    reply = invoke(key, PAID, "chat/completions", payload, 429, session="priced-input")
    assert "llm_routing:session_microusd" in reply, reply
    print("PASS separate token and price estimates admit a request and enforce its settled cost", flush=True)


def check_session_budget_settlement():
    status, result = request("/key/generate", {"models": [ROLE, PAID], "key_alias": "session-spend-fixture"}, MASTER)
    assert status == 200, (status, result[:1000])
    key = json.loads(result)["key"]
    set_quota(90)
    for _ in range(2):
        invoke(key, ROLE, "responses", RESPONSES, 200, "paid", session="settled-cost")

    with psycopg.connect(environ["DATABASE_URL"], dbname="litellm_routing") as db:
        recent = db.execute(
            "SELECT id, reserved_microusd, actual_microusd FROM llm_routing.attempt ORDER BY admitted_at DESC LIMIT 2"
        ).fetchall()
        assert sum(row[1] for row in recent) > 2000
        assert sum(row[2] for row in recent) < 2000
        # Reproduce a missing provider charge in a historical attempt.
        db.execute("UPDATE llm_routing.attempt SET actual_microusd = NULL WHERE id = %s", (recent[0][0],))

    response = invoke(key, PAID, "responses", RESPONSES, 429, session="settled-cost")
    assert "llm_routing:session_microusd" in response, response
    invoke(key, ROLE, "responses", RESPONSES, 200, "paid", session="another-session")
    print("PASS session budget uses settled charges and keeps unknown-cost reservations", flush=True)


def check_token_budget_settlement():
    terra = "external/codex/gpt-6.1-terra"
    status, result = request("/key/generate", {"models": [terra, PAID], "key_alias": "token-spend-fixture"}, MASTER)
    assert status == 200, (status, result[:1000])
    key = json.loads(result)["key"]
    set_quota()
    invoke(key, terra, "responses", RESPONSES, 200, "codex")
    invoke(key, PAID, "responses", RESPONSES, 200, "paid")
    with psycopg.connect(environ["DATABASE_URL"], dbname="litellm_routing") as db:
        recent = db.execute(
            "SELECT id, token_units, actual_tokens FROM llm_routing.attempt ORDER BY admitted_at DESC LIMIT 2"
        ).fetchall()
        payload_bytes = len(json.dumps({"input": RESPONSES["input"]}, ensure_ascii=False, separators=(",", ":")).encode())
        expected = math.ceil((payload_bytes + 4096) / 4) + RESPONSES["max_output_tokens"]
        assert abs(recent[0][1] - expected) <= 1, (recent[0][1], expected)
        assert sum(row[1] for row in recent) > 1600
        assert sum(row[2] for row in recent) < 1600
        db.execute("UPDATE llm_routing.attempt SET actual_tokens = NULL WHERE id = %s", (recent[0][0],))
    for alias in (terra, PAID):
        response = invoke(key, alias, "responses", RESPONSES, 429)
        assert "llm_routing:token_units_per_hour" in response, response
    print("PASS shared hourly token limit uses reported totals and keeps unknown-token reservations", flush=True)


def check_continuation_after_idle(key, other_key):
    set_quota(90)
    for session in ("old-context", "old-affinity"):
        invoke(key, ROLE, "chat/completions", CHAT, 200, "paid", session=session)
    with psycopg.connect(environ["DATABASE_URL"], dbname="litellm_routing") as db:
        db.execute(
            "UPDATE llm_routing.attempt SET admitted_at = admitted_at - interval '58 minutes' "
            "WHERE id IN (SELECT id FROM llm_routing.attempt ORDER BY admitted_at DESC LIMIT 2)"
        )
    set_quota()
    opaque = {**CHAT, "messages": [
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": "Paid answer", "reasoning_details": [{"type": "reasoning.text", "text": "fixture"}]},
        {"role": "user", "content": "Follow up"},
    ]}
    reply = invoke(other_key, ROLE, "chat/completions", opaque, 409, session="old-context")
    assert "continuation_session_required" in reply, reply
    invoke(key, ROLE, "chat/completions", opaque, 200, "paid", session="old-context")
    invoke(key, ROLE, "chat/completions", CHAT, 200, "codex", session="old-affinity")
    print("PASS 58-minute-old continuation stays on its provider and text affinity expires", flush=True)


def check_codex_parallelism(key):
    terra = "external/codex/gpt-6.1-terra"
    luna = "external/codex/gpt-6-luna"
    payload = {**RESPONSES, "input": "probe-hold-codex"}
    set_quota()

    def blocked(alias, reason):
        status, response = request("/v1/responses", {"model": alias, **RESPONSES}, key, session=uuid4().hex)
        assert status == 429 and f"llm_routing:{reason}" in response, (alias, status, response)

    with ThreadPoolExecutor(max_workers=8) as pool:
        def start(alias, model):
            pending = pool.submit(request, "/v1/responses", {"model": alias, **payload},
                                  key, session=uuid4().hex)
            assert WireProbe.holding.get(timeout=8) == model
            return pending

        for scenario in ("sol-and-terra", "luna"):
            WireProbe.release.clear()
            try:
                if scenario == "sol-and-terra":
                    calls = [start(ROLE, "gpt-6.2-sol")]
                    blocked(CODEX, "codex_model_concurrency")
                    calls.extend(start(alias, "gpt-6.1-terra") for alias in ("agent/coder", terra) * 2)
                    blocked(terra, "codex_model_concurrency")
                    calls.extend(start("agent/worker", "gpt-6-luna") for _ in range(3))
                else:
                    calls = [start(alias, "gpt-6-luna") for alias in ("agent/worker", "agent/lightweight", luna) * 2]
                    blocked(luna, "codex_model_concurrency")
                    calls.extend(start(terra, "gpt-6.1-terra") for _ in range(2))
                blocked(ASTRA, "codex_concurrency")
            finally:
                WireProbe.release.set()
            assert all(pending.result()[0] == 200 for pending in calls)
    print("PASS Terra 4, Luna 6, and eight-request account limit across direct and agent aliases", flush=True)


def check_codex_profile_limits():
    terra = "external/codex/gpt-6.1-terra"
    status, result = request("/key/generate", {"models": [terra, PAID], "key_alias": "codex-rate-fixture"}, MASTER)
    assert status == 200, status
    key = json.loads(result)["key"]
    set_quota()
    for _ in range(2):
        invoke(key, terra, "responses", RESPONSES, 200, "codex")
    response = invoke(key, terra, "responses", RESPONSES, 429)
    assert "llm_routing:requests_per_minute" in response, response
    response = invoke(key, PAID, "responses", RESPONSES, 429)
    assert "llm_routing:requests_per_minute" in response, response
    print("PASS Codex throughput override applies only to Codex admissions", flush=True)


def checks():
    keys = []
    roles = [role for role, *_ in ROLES]
    manual_models = sorted({ASTRA} | {alias for _, codex, _, paid, *_ in ROLES for alias in (codex, paid)})
    status, result = request("/model/info", key=MASTER)
    assert status == 200, (status, result[:1000])
    groups = {}
    for entry in json.loads(result)["data"]:
        groups.setdefault(entry["model_name"], set()).add(
            (entry["model_info"]["id"], entry["litellm_params"]["model"])
        )
    for role, codex, primary, paid, fallback, *_ in ROLES:
        assert groups[role] == {(deployment_id(role, "codex"), primary), (deployment_id(role, "openrouter"), fallback)}
        assert groups[codex] == {(deployment_id(codex, "codex"), primary)}
        assert groups[paid] == {(deployment_id(paid, "openrouter"), fallback)}
    assert groups[ASTRA] == {(deployment_id(ASTRA, "codex"), "chatgpt/gpt-6.2-astra")}
    print("PASS native model catalog contains exact role groups and independent provider aliases", flush=True)
    for alias in ("one", "two"):
        status, result = request("/key/generate", {"models": roles + manual_models, "key_alias": alias}, MASTER)
        assert status == 200, (status, result[:1000])
        keys.append(json.loads(result)["key"])
    key = keys[0]
    status, result = request("/key/generate", {"models": [PAID], "key_alias": "original-fallback-only"}, MASTER)
    assert status == 200, status
    legacy = json.loads(result)["key"]
    set_quota()
    invoke(legacy, ROLE, "chat/completions", CHAT, 403, session="legacy-router-alias")
    invoke(legacy, PAID, "chat/completions", CHAT, 200, "paid", session="legacy-direct-alias")
    for route, payload in (("chat/completions", CHAT), ("responses", RESPONSES)):
        invoke(key, ROLE, route, payload, 200, "codex", session=route)
        set_quota(90)
        invoke(key, ROLE, route, {**payload, "stream": True}, 200, "paid", session=route)
        set_quota(weekly=90)
        invoke(key, ROLE, route, payload, 200, "paid", session="weekly")
        set_quota(age=181)
        invoke(key, ROLE, route, payload, 200, "paid", session="stale")
        set_quota()
    for route, payload in (("chat/completions", CHAT), ("responses", RESPONSES)):
        invoke(key, ROLE, route, {**payload, "stream": True}, 200, "codex", session=route + "-stream")
        assert rows()[-1][-2] == "completed", (route, rows()[-1])
    tool = {"name": "lookup", "description": "Read a value", "parameters": {"type": "object"}}
    reply = invoke(key, ROLE, "chat/completions", {**CHAT, "tools": [{"type": "function", "function": tool}]},
                   200, "codex", session="tools-chat")
    assert "lookup" in reply and "call_probe" in reply
    reply = invoke(key, ROLE, "responses", {**RESPONSES, "tools": [{"type": "function", **tool}], "stream": True},
                   200, "codex", session="tools-responses")
    assert "lookup" in reply and "call_probe" in reply
    for role, codex, primary, paid, fallback, five_hour, weekly in ROLES:
        set_quota(five_hour - 1)
        invoke(key, role, "chat/completions", CHAT, 200, "codex", session=role)
        assert WIRE[0]["model"] == primary.removeprefix("chatgpt/"), WIRE
        invoke(key, codex, "responses", RESPONSES, 200, "codex", session=codex)
        assert WIRE[0]["model"] == primary.removeprefix("chatgpt/"), WIRE
        set_quota(five_hour)
        invoke(key, role, "chat/completions", CHAT, 200, "paid", session=role)
        assert WIRE[0]["model"] == fallback.removeprefix("openrouter/"), WIRE
        with psycopg.connect(environ["DATABASE_URL"], dbname="litellm_routing") as db:
            db.execute("UPDATE llm_routing.attempt SET deployment = %s WHERE id = "
                       "(SELECT id FROM llm_routing.attempt WHERE role = %s ORDER BY admitted_at DESC LIMIT 1)",
                       (deployment_id(paid, "openrouter"), role))
        set_quota()
        invoke(key, role, "chat/completions", CHAT, 200, "paid", session=role)
        invoke(key, paid, "chat/completions", CHAT, 200, "paid", session=paid)
        assert WIRE[0]["model"] == fallback.removeprefix("openrouter/"), WIRE
        set_quota(weekly=weekly - 1)
        invoke(key, role, "responses", RESPONSES, 200, "codex", session=f"weekly-{role}")
        set_quota(weekly=weekly)
        invoke(key, role, "responses", RESPONSES, 200, "paid", session=f"weekly-{role}")
        print(f"PASS {role} cutover at {five_hour}% five-hour or {weekly}% weekly usage", flush=True)
    set_quota()
    invoke(key, ASTRA, "responses", RESPONSES, 200, "codex", session="astra")
    invoke(key, "external/supervisor", "responses", RESPONSES, 200, "codex", session="legacy")
    invoke(key, PAID, "chat/completions", CHAT, 200, "paid", session="explicit")
    invoke(key, ROLE, "chat/completions", {**CHAT, "extra_body": {"provider": {"order": ["test"]}}}, 400)
    invoke(key, ROLE, "chat/completions", CHAT, 400, headers={"x-litellm-num-retries": "3"})
    invoke(key, ROLE, "chat/completions", {**CHAT, "max_tokens": 64001}, 400)
    check_native_spend(key)
    status, result = request("/key/generate", {"models": [ROLE], "key_alias": "limited-fixture"}, MASTER)
    assert status == 200, status
    low = json.loads(result)["key"]
    set_quota(90)
    invoke(low, ROLE, "chat/completions", CHAT, 200, "paid", session="limited")
    invoke(low, ROLE, "chat/completions", CHAT, 200, "paid", session="limited")
    invoke(low, ROLE, "chat/completions", CHAT, 429, session="limited")
    invoke(low, CODEX, "responses", RESPONSES, 403)
    invoke(low, PAID, "chat/completions", CHAT, 403)
    set_quota(status="unavailable")
    invoke(key, CODEX, "responses", RESPONSES, 503)
    invoke(key, ROLE, "responses", RESPONSES, 200, "paid", session="unavailable")
    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(lambda i: request("/v1/chat/completions", {"model": ROLE, **CHAT}, keys[i % 2],
                                                  session="parallel")[0], range(8)))
    assert outcomes == [200] * 8, outcomes
    result = rows()
    assert len({row[2] for row in result}) == 4 and len({row[3] for row in result if row[3]}) > 2, result
    print(f"PASS durable admissions={len(result)} separate consumers=4", flush=True)
    check_continuation_after_idle(key, keys[1])
    check_codex_parallelism(key)
    set_quota()
    ARRIVALS.clear()
    conn = http.client.HTTPConnection("127.0.0.1", 18400, timeout=15)
    conn.request("POST", "/v1/responses", json.dumps({"model": ROLE, "input": "probe-client-abort", "stream": True,
                                                    "max_output_tokens": 64}),
                 {"Authorization": f"Bearer {key}", "Content-Type": "application/json", "X-LiteLLM-Session-Id": "abort"})
    response = conn.getresponse()
    assert response.status == 200
    for _ in range(20):
        line = response.readline()
        if b"partial answer" in line:
            break
        assert line, "stream ended before first delta"
    else:
        raise AssertionError("first Codex delta missing")
    conn.close()
    assert [entry[0] for entry in ARRIVALS] == ["codex"], ARRIVALS
    invoke(key, CODEX, "responses", RESPONSES, 429, session="abort-other-alias")
    assert rows()[-1][-2] != "completed", rows()[-1]
    print("PASS aborted Codex stream retained its Sol slot across aliases", flush=True)
    return key, low


def wait_for_gateway(gateway):
    for _ in range(90):
        assert gateway.poll() is None, "gateway stopped"
        try:
            if request("/health/liveliness", key=MASTER)[0] == 200:
                return
        except urllib.error.URLError:
            pass
        time.sleep(1)
    raise TimeoutError("Gateway startup failed")


def main():
    check_oauth_refresh()
    config = read_config(Path("/manifests/routing/policy.json"))
    for role in config["roles"].values():
        role["active"] = True
    config["profiles"]["fixture"] = {**config["profiles"]["default"], "requests_per_minute": 2}
    config["consumer_profiles"]["limited-fixture"] = "fixture"
    config["profiles"]["codex-rate"] = {**config["profiles"]["default"], "requests_per_minute": 1,
                                        "codex_limits": {"requests_per_minute": 2}}
    config["consumer_profiles"]["codex-rate-fixture"] = "codex-rate"
    config["profiles"]["session-spend"] = {**config["profiles"]["default"], "session_microusd": 2000}
    config["consumer_profiles"]["session-spend-fixture"] = "session-spend"
    config["profiles"]["price"] = {**config["profiles"]["default"], "session_microusd": 6000}
    config["consumer_profiles"]["price-fixture"] = "price"
    config["profiles"]["token-spend"] = {**config["profiles"]["default"], "token_units_per_hour": 1600, "codex_limits": {}}
    config["consumer_profiles"]["token-spend-fixture"] = "token-spend"
    base = yaml.safe_load(yaml.safe_load(Path("/manifests/configmap.yaml").read_text())["data"]["config.yaml"])
    base.pop("mcp_servers", None)
    base["general_settings"]["proxy_batch_write_at"] = 1
    base["litellm_settings"]["callbacks"].remove("prometheus")
    for entry in base["model_list"]:
        model = entry["litellm_params"]["model"]
        if model.startswith(("chatgpt/", "openrouter/")):
            entry["litellm_params"].update(api_key="fixture-only", api_base="http://127.0.0.1:18401/" +
                                          ("codex" if model.startswith("chatgpt/") else "paid"))
    server = ThreadingHTTPServer(("127.0.0.1", 18401), WireProbe)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as work:
        directory = Path(work)
        auth = directory / "auth.json"
        auth.write_text(json.dumps({"access_token": "fixture", "account_id": "fixture-account", "expires_at": time.time() + 300}))
        settings = directory / "gateway.yaml"
        settings.write_text(yaml.safe_dump(base))
        policy_path = directory / "policy.json"
        policy_path.write_text(json.dumps(config))
        log = directory / "gateway.log"
        env = {**environ, "ROUTING_CONFIG": str(policy_path), "CHATGPT_TOKEN_DIR": work,
               "ROUTING_ACCOUNT_SHA256": ACCOUNT, "ROUTING_IDENTITY_KEY": "fixture-identity",
               "LITELLM_MASTER_KEY": MASTER, "LITELLM_LOCAL_MODEL_COST_MAP": "True"}
        command = ["litellm", "--config", str(settings), "--host", "127.0.0.1", "--port", "18400"]
        with log.open("w") as handle:
            gateway = subprocess.Popen(command, env=env, stdout=handle, stderr=subprocess.STDOUT)
            try:
                wait_for_gateway(gateway)
                key, low = checks()
                check_paid_429_settlement(key)
                check_paid_input_reservation()
                check_session_budget_settlement()
                check_codex_profile_limits()
                check_token_budget_settlement()
                gateway.terminate()
                gateway.wait(timeout=20)
                gateway = subprocess.Popen(command, env=env, stdout=handle, stderr=subprocess.STDOUT)
                wait_for_gateway(gateway)
                invoke(low, ROLE, "chat/completions", CHAT, 429, session="limited")
                invoke(key, CODEX, "responses", RESPONSES, 429, session="restart-active-slot")
                print("PASS gateway restart preserved native keys, rate counters and ambiguous Codex reservation", flush=True)
            except Exception:
                print(log.read_text()[-16000:])
                raise
            finally:
                gateway.terminate()
                gateway.wait(timeout=20)


if __name__ == "__main__":
    main()
