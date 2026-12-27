"""Network-isolated contract against the packaged gateway and disposable Postgres."""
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

ROLE = "agent/supervisor"
ACCOUNT = hashlib.sha256(b"fixture-account").hexdigest()
CHAT = {"messages": [{"role": "user", "content": "Hi"}], "max_tokens": 64}
RESPONSES = {"input": "Hi", "max_output_tokens": 64}
DB = "host=127.0.0.1 dbname=litellm_routing user=probe password=fixture-only"


def quota(**changes):
    now = int(time.time())
    sample = {"status": "ok", "account_fingerprint": ACCOUNT, "workspace_fingerprint": ACCOUNT,
              "observed_at": now, "buckets": {"codex": {"blocked": False, "windows": {
                  "300": {"used_percent": 10, "resets_at": now + 3600},
                  "10080": {"used_percent": 15, "resets_at": now + 12000}}}}}
    bucket = sample["buckets"]["codex"]
    for key, value in changes.items():
        if key in ("300", "10080"):
            bucket["windows"][key] = value
        elif key == "blocked":
            bucket[key] = value
        else:
            sample[key] = value
    with psycopg.connect(DB) as db:
        if changes.get("missing"):
            db.execute("DELETE FROM llm_routing.quota WHERE name = 'subscription'")
        else:
            db.execute("INSERT INTO llm_routing.quota (name, observation) VALUES ('subscription', %s) "
                       "ON CONFLICT (name) DO UPDATE SET observation=excluded.observation", (Jsonb(sample),))
    # The gateway caches the quota for five seconds.
    time.sleep(6)


def invoke(key, route="chat/completions", payload=None, model=ROLE, status=200, hits=(), headers=None):
    ARRIVALS.clear()
    result = request('/v1/' + route, {"model": model, **(payload or CHAT)}, key,
                     headers=headers, include_headers=True)
    code, body, response_headers = result
    actual = [entry[0] for entry in ARRIVALS]
    assert code == status and actual == list(hits), (route, code, body[:1500], actual, hits)
    if hits == ("codex", "paid"):
        fallback = next((v for k, v in response_headers.items() if k.lower() == "x-litellm-attempted-fallbacks"), None)
        if fallback is not None:
            assert fallback == "1", response_headers
    print(f"PASS {route} status={code} hits={actual}", flush=True)
    return body


class AliasProbe(Upstream):
    def do_POST(self):
        if self.path == "/paid/audio/speech":
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            ARRIVALS.append(("speech", data["model"]))
            body = b"ID3-fixture"
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path != "/paid/alpha/decisions":
            return super().do_POST()
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        ARRIVALS.append(("decision", data["model"]))
        self.send({"model": data["model"], "answers": {"ok": {"type": "noul", "noul": 1.0}}})


def catalog():
    return yaml.safe_load(yaml.safe_load(Path("/manifests/configmap.yaml").read_text())["data"]["config.yaml"])


def alias_checks():
    direct = {entry["model_name"] for entry in catalog()["model_list"]
              if entry["model_name"].startswith("external/")}
    aliases = catalog()["router_settings"]["model_group_alias"]
    status, result = request("/v1/models", key=MASTER)
    assert status == 200
    models = {entry["id"] for entry in json.loads(result)["data"]}
    assert set(aliases) | direct <= models
    retired = {
        "external/supervisor",
        "external/codex/gpt-6-luna",
        "external/codex/gpt-6.1-terra",
        "external/codex/gpt-6.2-astra",
        "external/codex/gpt-6.2-sol",
        "external/openrouter/deepseek-v4.1-flash-1017",
        "external/openrouter/glm",
        "external/openrouter/glm-flash",
        "external/openrouter/glm-5.3",
        "external/openrouter/glm-5.3-flash",
        "external/openrouter/jev-1.14",
        "external/openrouter/solar-mini-4-5",
    }
    assert models.isdisjoint(retired)
    for name in retired:
        ARRIVALS.clear()
        route, data = ("responses", RESPONSES) if "/codex/" in name or name == "external/supervisor" else ("chat/completions", CHAT)
        if "/jev-" in name:
            route = "systemone"
            data = {"state": "ok", "questions": {"ok": {"type": "noul", "instructions": "Is it OK?"}}}
        status, _ = request("/v1/" + route, {"model": name, **data}, MASTER)
        assert 400 <= status < 500 and not ARRIVALS, (name, status)

    def issue(names):
        status, result = request("/key/generate", {"models": sorted(names)}, MASTER)
        assert status == 200
        return json.loads(result)["key"]

    supervisor = issue([ROLE])
    stable = issue(["all-proxy-models"])
    decision = issue(["agent/decision"])
    quota(**{"300": {"used_percent": 90, "resets_at": int(time.time()) + 3600}})
    for name in ("agent/decision", "external/openrouter/jev"):
        payload = {"state": "ok", "questions": {"ok": {"type": "noul", "instructions": "Is it OK?"}}}
        key = decision if name == "agent/decision" else stable
        body = invoke(key, "systemone", payload, name, hits=("decision",))
        assert ARRIVALS == [("decision", "typesafe/jev-1.16")]
        assert json.loads(body)["answers"]["ok"]["noul"] == 1
        invoke(supervisor, "systemone", payload, name, status=403)
    speech = "external/openrouter/fish-audio-pro"
    payload = {"input": "Hallo", "voice": "alloy", "response_format": "mp3"}
    body = invoke(stable, "audio/speech", payload, speech, hits=("speech",))
    assert ARRIVALS == [("speech", "fish-audio/s3-pro:free")]
    assert body == "ID3-fixture"
    invoke(supervisor, "audio/speech", payload, speech, status=403)
    for public in sorted(direct - {"external/openrouter/jev", speech}):
        codex = public.startswith("external/codex/")
        route, data, hits = ("responses", RESPONSES, ("codex",)) if codex else ("chat/completions", CHAT, ("paid",))
        invoke(stable, route, data, public, hits=hits)
        invoke(supervisor, route, data, public, status=403)
    print("PASS stable direct models, retired names, supervisor ACLs and Decision API", flush=True)


def fixture(max_fallbacks):
    models = []
    def add(name, provider, order, ident):
        model = "chatgpt/gpt-6.2-sol" if provider == "codex" else "openrouter/z-ai/glm-5.3"
        models.append({"model_name": name, "litellm_params": {"model": model, "order": order,
                       "api_key": "fixture-only", "api_base": f"http://127.0.0.1:18401/{provider}",
                       "num_retries": 0, "timeout": 1}, "model_info": {"id": ident,
                       "mode": "responses" if provider == "codex" else "chat"}})
    add(ROLE, "codex", 1, "routing:codex:supervisor")
    add(ROLE, "paid", 2, "routing:openrouter:supervisor")
    add("external/codex/test", "codex", 1, "direct:codex")
    add("external/openrouter/test", "paid", 2, "direct:openrouter")
    add("local/test", "paid", 1, "direct:local")
    config = catalog()
    for entry in config["model_list"]:
        if entry["model_name"].startswith("external/"):
            provider = "codex" if entry["model_name"].startswith("external/codex/") else "paid"
            entry["litellm_params"].update(api_key="fixture-only", api_base=f"http://127.0.0.1:18401/{provider}")
            models.append(entry)
    return {"model_list": models, "router_settings": {"model_group_alias": config["router_settings"]["model_group_alias"],
                                                      "num_retries": 0, "max_fallbacks": max_fallbacks,
                                                      "allowed_fails": 1000, "cooldown_time": 1},
            "general_settings": {"master_key": MASTER, "database_url": "os.environ/DATABASE_URL"},
            "litellm_settings": {"callbacks": ["routing_hook.policy"], "drop_params": True}}


def wait(gateway):
    for _ in range(90):
        assert gateway.poll() is None, "gateway stopped"
        try:
            if request('/health/liveliness', key=MASTER)[0] == 200:
                return
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(1)
    raise TimeoutError('gateway startup')


def checks(key):
    with psycopg.connect(DB) as db:
        before = db.execute('SELECT count(*) FROM llm_routing.attempt').fetchone()[0]
    quota()
    for _ in range(8):
        invoke(key, hits=("codex",))
    now = int(time.time())
    for change in ({"300": {"used_percent": 90, "resets_at": now + 3600}},
                   {"10080": {"used_percent": 90, "resets_at": now + 12000}},
                   {"observed_at": now - 181}, {"missing": True}, {"status": "unavailable"},
                   {"blocked": True}, {"300": {"used_percent": 101, "resets_at": now + 3600}},
                   {"account_fingerprint": "wrong"}):
        quota(**change)
        invoke(key, hits=("paid",))
    with psycopg.connect(DB) as db:
        db.execute('REVOKE SELECT ON llm_routing.quota FROM llm_routing_gateway')
    try:
        time.sleep(6)
        invoke(key, hits=("paid",))
    finally:
        with psycopg.connect(DB) as db:
            db.execute('GRANT SELECT ON llm_routing.quota TO llm_routing_gateway')
    quota()
    for route, base in (("chat/completions", CHAT), ("responses", RESPONSES)):
        for fault in ("500", "429", "401", "400", "timeout"):
            text = 'probe-timeout' if fault == 'timeout' else 'probe-error-' + fault
            payload = {**base, **({'input': text} if route == 'responses' else
                                  {'messages': [{'role': 'user', 'content': text}]})}
            invoke(key, route, payload, hits=("codex", "paid"))
        for fault in ('500', '429'):
            text = 'probe-error-' + fault
            payload = {**base, 'stream': True, **({'input': text} if route == 'responses' else
                        {'messages': [{'role': 'user', 'content': text}]})}
            assert 'paid answer' in invoke(key, route, payload, hits=('codex', 'paid'))
    payload = {**RESPONSES, 'input': 'probe-interrupt-stream', 'stream': True}
    body = invoke(key, 'responses', payload, hits=('codex',))
    assert body.count('partial answer') == 1 and ('error' in body.lower() or 'response.completed' not in body), body
    for payload in ({**RESPONSES, 'previous_response_id': 'resp_fixture'},
                    {**RESPONSES, 'conversation': 'conv_fixture'},
                    {'input': [{'role': 'user', 'content': [{'type': 'input_text', 'text': 'hi', 'encrypted_content': 'opaque'}]}]},
                    {'input': [{'type': 'item_reference', 'id': 'item_fixture'}]},
                    {'input': [{'type': 'input_file', 'file_id': 'file_fixture'}]},
                    {'input': [{'type': 'reasoning', 'id': 'rs_fixture', 'summary': []}]}):
        body = invoke(key, 'responses', payload, status=400)
        assert 'llm_routing:provider_owned_state' in body, body
    details = {**CHAT, 'messages': [{'role': 'assistant', 'content': 'answer',
               'reasoning_details': [{'type': 'reasoning.text', 'text': 'detail'}]},
               {'role': 'user', 'content': 'continue'}]}
    invoke(key, payload=details, hits=('codex',))
    invoke(key, payload={**CHAT, 'disable_fallbacks': True}, status=400)
    quota(**{'300': {'used_percent': 90, 'resets_at': int(time.time()) + 3600}})
    invoke(key, model='external/codex/test', hits=('codex',))
    invoke(key, model='external/openrouter/test', hits=('paid',))
    invoke(key, model='local/test', hits=('paid',))
    payload = {**CHAT, 'messages': [{'role': 'user', 'content': 'probe-paid-unavailable'}]}
    ARRIVALS.clear()
    code, body = request('/v1/chat/completions', {'model': ROLE, **payload}, key)
    assert code >= 400 and {x[0] for x in ARRIVALS} == {'paid'}, (code, body, ARRIVALS)
    with psycopg.connect(DB) as db:
        assert db.execute('SELECT count(*) FROM llm_routing.attempt').fetchone()[0] == before
    print('PASS no new attempt rows', flush=True)


def main():
    server = ThreadingHTTPServer(('127.0.0.1', 18401), AliasProbe)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as work:
        directory = Path(work)
        # Authenticator reads the same synthetic account ID hashed into the quota fixture.
        (directory / 'auth.json').write_text(json.dumps({'access_token': 'fixture', 'account_id': 'fixture-account',
                                                        'expires_at': time.time() + 3600}))
        policy = directory / 'policy.json'
        policy.write_text(json.dumps({'version': 2, 'stale_seconds': 180,
                                      'thresholds': {'five_hour': 90, 'weekly': 90}}))
        settings = directory / 'gateway.yaml'
        log = directory / 'gateway.log'
        env = {**environ, 'ROUTING_CONFIG': str(policy), 'CHATGPT_TOKEN_DIR': work,
               'ROUTING_ACCOUNT_SHA256': ACCOUNT,
               'LITELLM_MASTER_KEY': MASTER, 'LITELLM_LOCAL_MODEL_COST_MAP': 'True'}
        for max_fallbacks in (1, 0):
            settings.write_text(yaml.safe_dump(fixture(max_fallbacks)))
            with log.open('w') as handle:
                gateway = subprocess.Popen(['litellm', '--config', str(settings), '--host', '127.0.0.1',
                                            '--port', '18400'], env=env, stdout=handle, stderr=subprocess.STDOUT)
                try:
                    wait(gateway)
                    status, body = request('/key/generate', {'models': [ROLE, 'external/codex/test',
                        'external/openrouter/test', 'local/test'], 'key_alias': f'fixture-{max_fallbacks}'}, MASTER)
                    assert status == 200, (status, body)
                    key = json.loads(body)['key']
                    if max_fallbacks:
                        alias_checks()
                        checks(key)
                    else:
                        quota()
                        ARRIVALS.clear()
                        code, body = request('/v1/chat/completions', {'model': ROLE, **CHAT,
                            'messages': [{'role': 'user', 'content': 'probe-error-500'}]}, key)
                        assert code >= 400 and [x[0] for x in ARRIVALS] == ['codex'], (code, body, ARRIVALS)
                        print('PASS max_fallbacks=0', flush=True)
                except Exception:
                    print(log.read_text()[-16000:])
                    raise
                finally:
                    gateway.terminate()
                    gateway.wait(timeout=20)
    server.shutdown()


if __name__ == '__main__':
    main()
