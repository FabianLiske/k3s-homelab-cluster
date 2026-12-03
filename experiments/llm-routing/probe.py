"""Run inside the pinned container with --network none."""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).parent
KEY = "fixture-consumer-key"
ARRIVALS = []


def event(name, **fields):
    return {"type": name, **fields}


class Upstream(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def send(self, body, stream=False):
        if stream:
            body = "".join(
                f"data: {json.dumps(item)}\n\n" if item != "[DONE]" else "data: [DONE]\n\n"
                for item in body
            ).encode()
        else:
            body = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream" if stream else "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        provider = self.path.split("/")[1]
        tools = bool(data.get("tools"))
        context = data.get("input") or data.get("messages") or []
        linked = any(
            isinstance(item, dict) and (
                (item.get("type") == "function_call_output" and item.get("call_id") == "call_probe")
                or (item.get("role") == "tool" and item.get("tool_call_id") == "call_probe")
            )
            for item in context
        )
        ARRIVALS.append((provider, self.path, tools, linked))
        if provider == "codex" and self.path == "/codex/responses":
            self.codex(data, tools)
        elif provider == "paid" and self.path == "/paid/chat/completions":
            self.paid(data, tools)
        else:
            self.send_error(404)

    def codex(self, data, tools):
        item = (
            {"type": "function_call", "id": "fc_probe", "call_id": "call_probe",
             "name": "lookup", "arguments": '{"key":"abc"}', "status": "completed"}
            if tools else
            {"type": "message", "id": "msg_probe", "role": "assistant", "status": "completed",
             "content": [{"type": "output_text", "text": "codex answer", "annotations": []}]}
        )
        response = {
            "id": "resp_mock", "object": "response", "model": data["model"], "created_at": 1,
            "status": "completed", "output": [item], "parallel_tool_calls": False,
            "tool_choice": "auto", "tools": [], "usage": {
                "input_tokens": 11, "output_tokens": 2, "total_tokens": 13,
                "input_tokens_details": {"cached_tokens": 1},
                "output_tokens_details": {"reasoning_tokens": 0},
            },
        }
        delta = (event("response.function_call_arguments.delta", item_id=item["id"],
                       output_index=0, delta=item["arguments"])
                 if tools else event("response.output_text.delta", item_id=item["id"],
                                     output_index=0, content_index=0, delta="codex answer"))
        self.send([
            event("response.created", response={**response, "output": [], "status": "in_progress"}),
            event("response.output_item.added", output_index=0, item=item),
            delta,
            event("response.output_item.done", output_index=0, item=item),
            event("response.completed", response=response),
        ], stream=True)

    def paid(self, data, tools):
        function = {"id": "call_probe", "type": "function",
                    "function": {"name": "lookup", "arguments": '{"key":"abc"}'}}
        message = {"role": "assistant", **(
            {"tool_calls": [function], "content": None} if tools else {"content": "paid answer"}
        )}
        base = {"id": "chatcmpl-mock", "created": 1, "model": data["model"], "provider": "mock"}
        usage = {"prompt_tokens": 13, "completion_tokens": 3, "total_tokens": 16, "cost": 0.00001}
        reason = "tool_calls" if tools else "stop"
        if data.get("stream"):
            base["object"] = "chat.completion.chunk"
            if tools:
                message["tool_calls"][0]["index"] = 0
            self.send([
                {**base, "choices": [{"index": 0, "delta": message, "finish_reason": None}]},
                {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": reason}]},
                {**base, "choices": [], "usage": usage},
                "[DONE]",
            ], stream=True)
        else:
            self.send({**base, "object": "chat.completion", "usage": usage,
                       "choices": [{"index": 0, "message": message, "finish_reason": reason}]})


def request(route, data=None, key=KEY):
    req = urllib.request.Request(
        "http://127.0.0.1:18400" + route, data=json.dumps(data).encode() if data is not None else None,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "X-LiteLLM-Session-Id": "fixture-session"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as reply:
            return reply.status, reply.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


def matrix(snapshot, negative_gate):
    def set_quota(used, age=0, weekly=20):
        now = int(time.time())
        snapshot.write_text(json.dumps({
            "status": "ok", "observed_at": now - age,
            "buckets": {"codex": {"blocked": False, "windows": {
                "300": {"used_percent": used, "resets_at": now + 300},
                "10080": {"used_percent": weekly, "resets_at": now + 3600},
            }}},
        }))

    def verify(path, payload, expected, provider=None, key=KEY, marker=None, continuation=False):
        ARRIVALS.clear()
        code, body = request("/v1/" + path, {"model": "agent/probe", **payload}, key)
        actual = [hit[0] for hit in ARRIVALS]
        assert code == expected and actual == ([provider] if provider else []), (code, actual, body[:1600])
        if marker:
            assert marker in body, body[:1600]
        if payload.get("stream") and code == 200:
            assert ("data: [DONE]" if path == "chat/completions" else "response.completed") in body, body[:1600]
            assert "data: " in body
        if continuation:
            assert ARRIVALS[0][3], "function output lost its original call ID"
        if provider and payload.get("tools"):
            assert ARRIVALS[0][2], "function schema disappeared in translation"
        print(f"PASS {path} {expected} {provider} stream={payload.get('stream', False)} tools={bool(payload.get('tools'))}",
              flush=True)

    chat = {"messages": [{"role": "user", "content": "Say hello"}]}
    responses = {"input": "Say hello"}
    set_quota(20)
    if negative_gate:
        verify("chat/completions", chat, 403)
        verify("responses", responses, 403)
        return
    verify("chat/completions", chat, 401, key="invalid")
    for mode in ("available", "threshold", "stale", "missing"):
        if mode == "threshold":
            set_quota(75)
        elif mode == "stale":
            set_quota(20, age=180)
        elif mode == "missing":
            snapshot.unlink()
        provider = "codex" if mode == "available" else "paid"
        print(f"CASE {mode}", flush=True)
        for path, body in (("chat/completions", chat), ("responses", responses)):
            verify(path, body, 200, provider, marker=provider + " answer")
            verify(path, {**body, "stream": True}, 200, provider, marker=provider + " answer")
            schema = {"name": "lookup", "parameters": {
                "type": "object", "properties": {"key": {"type": "string"}}, "required": ["key"],
            }}
            tool = {"type": "function", **({"function": schema} if path == "chat/completions" else schema)}
            verify(path, {**body, "tools": [tool]}, 200, provider, marker="call_probe")
            verify(path, {**body, "tools": [tool], "stream": True}, 200, provider, marker="lookup")
    replay = {"input": [
        {"role": "user", "content": "Look up abc"},
        {"type": "function_call", "call_id": "call_probe", "name": "lookup", "arguments": '{"key":"abc"}'},
        {"type": "function_call_output", "call_id": "call_probe", "output": "found"},
    ]}
    set_quota(20)
    verify("responses", replay, 200, "codex", marker="codex answer", continuation=True)
    set_quota(20, weekly=75)
    verify("responses", replay, 200, "paid", marker="paid answer", continuation=True)
    verify("responses", responses, 200, "paid", marker="paid answer")
    snapshot.write_text("{bad fixture")
    verify("chat/completions", chat, 200, "paid", marker="paid answer")
    verify("responses", {**responses, "previous_response_id": "resp_opaque"}, 409)
    verify("responses", {"input": [{"type": "reasoning", "encrypted_content": "opaque"}]}, 409)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--negative-gate", action="store_true")
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", 18401), Upstream)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        log = root / "gateway.log"
        snapshot = root / "quota.json"
        config = HERE / "litellm-fixture.yaml"
        auth = root / "fixture-oauth"
        auth.mkdir(mode=0o700)
        (auth / "auth.json").write_text(json.dumps({
            "access_token": "fixture-only", "account_id": "fixture-account",
            "expires_at": int(time.time()) + 3600,
        }))
        with log.open("w") as handle:
            gateway = subprocess.Popen(
                ["litellm", "--config", str(config), "--host", "127.0.0.1", "--port", "18400"],
                env={**os.environ, "PYTHONPATH": str(HERE), "PROBE_SNAPSHOT": str(snapshot),
                     "CHATGPT_TOKEN_DIR": str(auth),
                     "LITELLM_MASTER_KEY": "sk-fixture-isolated-a98eba39d13d477a95596024171929ea",
                     "PROBE_MISROUTE": str(int(args.negative_gate)),
                     "LITELLM_LOCAL_MODEL_COST_MAP": "True"},
                stdout=handle, stderr=subprocess.STDOUT,
            )
            try:
                for _ in range(90):
                    if gateway.poll() is not None:
                        raise RuntimeError("Gateway stopped before readiness")
                    try:
                        if request("/health/liveliness")[0] == 200:
                            break
                    except urllib.error.URLError:
                        pass
                    time.sleep(1)
                else:
                    raise RuntimeError("Gateway readiness timed out")
                matrix(snapshot, args.negative_gate)
                time.sleep(2)  # asynchronous success callbacks
                events = [json.loads(line[6:]) for line in log.read_text().splitlines() if line.startswith("PROBE ")]
                admission = [e for e in events if e["event"] == "admitted"]
                gates = [e for e in events if e["event"] == "gate"]
                usage = [e for e in events if e["event"] == "success"]
                assert all(e.get("session") == "fixture-session" for e in admission + usage)
                assert all(e["consumer"] == "fixture-consumer" and e["role"] == "agent/probe" for e in admission)
                if args.negative_gate:
                    assert len(admission) == len(gates) == 2 and not usage
                    assert all(e["actual"] == "probe-paid" and e["choice"] == "probe-codex" for e in gates)
                else:
                    assert len(admission) == len(usage) == 36 and all(e.get("usage") for e in usage)
                    assert len(gates) >= len(admission) and all(e["actual"] == e["choice"] for e in gates)
                admission_ids = {e["call_id"] for e in admission if e["call_id"]}
                success_ids = {e["call_id"] for e in usage if e["call_id"]}
                print(f"CALL IDS admission={len(admission_ids)} success={len(success_ids)} "
                      f"matched={len(admission_ids & success_ids)}")
                print(f"PASS metadata admissions={len(admission)} gates={len(gates)} usage={len(usage)}")
            finally:
                gateway.terminate()
                gateway.wait(timeout=20)
                print(log.read_text(), file=sys.stderr)


if __name__ == "__main__":
    main()
