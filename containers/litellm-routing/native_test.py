"""Exercise the packaged callback on native virtual keys and PostgreSQL."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from os import environ
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import urllib.error

import psycopg
from psycopg.types.json import Jsonb
import yaml

from probe import ARRIVALS, MASTER, Upstream, ThreadingHTTPServer, request
from routing_config import build_catalog, read_config

ROLE = "agent/supervisor"
CODEX = "external/codex/gpt-6.2-sol"
ASTRA = "external/codex/gpt-6.2-astra"
PAID = "external/openrouter/glm-5.3"
ACCOUNT = hashlib.sha256(b"fixture-account").hexdigest()
CHAT = {"messages": [{"role": "user", "content": "Hi"}], "max_tokens": 64}
RESPONSES = {"input": "Hi", "max_output_tokens": 64}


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
    status, result = request(f"/v1/{route}", {"model": model, **payload}, key, session=session, headers=headers)
    assert status == expected, (model, route, expected, status, result[:1200])
    assert [entry[0] for entry in ARRIVALS] == ([provider] if provider else []), (ARRIVALS, result[:1000])
    print(f"PASS {model} {route} status={status} provider={provider} stream={payload.get('stream', False)}", flush=True)
    return result


def checks():
    keys = []
    for alias in ("one", "two"):
        status, result = request("/key/generate", {"models": [ROLE, CODEX, ASTRA, PAID, "agent/worker"], "key_alias": alias}, MASTER)
        assert status == 200, (status, result[:1000])
        keys.append(json.loads(result)["key"])
    key = keys[0]
    set_quota()
    for route, payload in (("chat/completions", CHAT), ("responses", RESPONSES)):
        invoke(key, ROLE, route, payload, 200, "codex", session=route)
        set_quota(90)
        invoke(key, ROLE, route, {**payload, "stream": True}, 200, "paid", session=route)
        set_quota(weekly=90)
        invoke(key, ROLE, route, payload, 200, "paid", session="weekly")
        set_quota(age=181)
        invoke(key, ROLE, route, payload, 200, "paid", session="stale")
        set_quota()
    invoke(key, ASTRA, "responses", RESPONSES, 200, "codex", session="astra")
    invoke(key, PAID, "chat/completions", CHAT, 200, "paid", session="explicit")
    invoke(key, ROLE, "chat/completions", {**CHAT, "extra_body": {"provider": {"order": ["test"]}}}, 400)
    invoke(key, ROLE, "chat/completions", CHAT, 400, headers={"x-litellm-num-retries": "3"})
    set_quota(status="unavailable")
    invoke(key, CODEX, "responses", RESPONSES, 503)
    invoke(key, ROLE, "responses", RESPONSES, 200, "paid", session="unavailable")
    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(lambda i: request("/v1/chat/completions", {"model": ROLE, **CHAT}, keys[i % 2],
                                                  session="parallel")[0], range(8)))
    assert outcomes == [200] * 8, outcomes
    result = rows()
    assert len({row[2] for row in result}) == 2 and len({row[3] for row in result if row[3]}) > 2, result
    print(f"PASS durable admissions={len(result)} separate consumers=2", flush=True)


def main():
    config = read_config(Path("/manifests/routing/policy.json"))
    config["roles"][ROLE]["active"] = True
    base = yaml.safe_load(yaml.safe_load(Path("/manifests/configmap.yaml").read_text())["data"]["config.yaml"])
    base.pop("mcp_servers", None)
    base["litellm_settings"]["callbacks"] = []
    prior = build_catalog(base, config)
    for entry in prior["model_list"]:
        model = entry["litellm_params"]["model"]
        if model.startswith(("chatgpt/", "openrouter/")):
            entry["litellm_params"].update(api_key="fixture-only", api_base="http://127.0.0.1:18401/" +
                                          ("codex" if model.startswith("chatgpt/") else "paid"))
    server = ThreadingHTTPServer(("127.0.0.1", 18401), Upstream)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as work:
        directory = Path(work)
        auth = directory / "auth.json"
        auth.write_text(json.dumps({"access_token": "fixture", "account_id": "fixture-account", "expires_at": time.time() + 300}))
        settings = directory / "gateway.yaml"
        settings.write_text(yaml.safe_dump(prior))
        policy_path = directory / "policy.json"
        policy_path.write_text(json.dumps(config))
        log = directory / "gateway.log"
        env = {**environ, "ROUTING_CONFIG": str(policy_path), "CHATGPT_TOKEN_DIR": work,
               "ROUTING_ACCOUNT_SHA256": ACCOUNT, "ROUTING_IDENTITY_KEY": "fixture-identity",
               "LITELLM_MASTER_KEY": MASTER, "LITELLM_LOCAL_MODEL_COST_MAP": "True"}
        with log.open("w") as handle:
            gateway = subprocess.Popen(["litellm", "--config", str(settings), "--host", "127.0.0.1", "--port", "18400"],
                                       env=env, stdout=handle, stderr=subprocess.STDOUT)
        try:
            for _ in range(90):
                assert gateway.poll() is None, "gateway stopped"
                try:
                    if request("/health/liveliness", key=MASTER)[0] == 200:
                        break
                except urllib.error.URLError:
                    time.sleep(1)
            else:
                raise TimeoutError("Gateway startup failed")
            checks()
        except Exception:
            print(log.read_text()[-16000:])
            raise
        finally:
            gateway.terminate()
            gateway.wait(timeout=20)


if __name__ == "__main__":
    main()
