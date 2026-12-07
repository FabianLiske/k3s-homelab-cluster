"""Run inside the pinned container with --network none."""
import http.client
import json
import socket
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY = "fixture-consumer-key"
MASTER = "sk-fixture-isolated-a98eba39d13d477a95596024171929ea"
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
        faults = json.dumps(context)
        if provider == "codex":
            for code in (400, 401, 429, 500):
                if f"probe-error-{code}" in faults:
                    self.send_error(code, "fixture failure")
                    return
            if "probe-timeout" in faults:
                time.sleep(3)
                return
        if provider == "paid" and "probe-paid-unavailable" in faults:
            self.send_error(500, "fixture unavailable")
            return
        faults = json.dumps(context)
        if data.get("stream") and ("probe-interrupt-stream" in faults or "probe-client-abort" in faults):
            self.interrupted_stream(data, provider, delayed="probe-client-abort" in faults)
            return
        if provider == "codex" and self.path == "/codex/responses":
            self.responses_api(data, tools, "codex answer")
        elif provider == "paid" and self.path == "/paid/responses":
            self.responses_api(data, tools, "paid answer")
        elif provider == "paid" and self.path == "/paid/chat/completions":
            self.paid(data, tools)
        else:
            self.send_error(404)

    def interrupted_stream(self, data, provider, delayed=False):
        if provider == "codex":
            chunk = event("response.output_text.delta", item_id="msg_probe",
                          output_index=0, content_index=0, delta="partial answer")
        else:
            chunk = {"id": "chatcmpl-mock", "created": 1, "model": data["model"],
                     "object": "chat.completion.chunk", "choices": [{
                         "index": 0, "delta": {"role": "assistant", "content": "partial answer"},
                         "finish_reason": None,
                     }]}
        wire = f"data: {json.dumps(chunk)}\n\n".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(wire) + 100))
        self.end_headers()
        self.wfile.write(wire)
        self.wfile.flush()
        if delayed:
            time.sleep(2)
        self.close_connection = True
        self.connection.shutdown(socket.SHUT_WR)

    def responses_api(self, data, tools, text):
        item = (
            {"type": "function_call", "id": "fc_probe", "call_id": "call_probe",
             "name": "lookup", "arguments": '{"key":"abc"}', "status": "completed"}
            if tools else
            {"type": "message", "id": "msg_probe", "role": "assistant", "status": "completed",
             "content": [{"type": "output_text", "text": text, "annotations": []}]}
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
                                     output_index=0, content_index=0, delta=text))
        events = [
            event("response.created", response={**response, "output": [], "status": "in_progress"}),
            event("response.output_item.added", output_index=0, item=item),
            delta,
            event("response.output_item.done", output_index=0, item=item),
            event("response.completed", response=response),
        ]
        if data.get("stream"):
            self.send(events, stream=True)
        else:
            self.send(response)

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


def request(route, data=None, key=KEY, headers=None, include_headers=False):
    req = urllib.request.Request(
        "http://127.0.0.1:18400" + route, data=json.dumps(data).encode() if data is not None else None,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 **(headers or {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as reply:
            result = (reply.status, reply.read().decode())
            return (*result, dict(reply.headers)) if include_headers else result
    except urllib.error.HTTPError as error:
        result = (error.code, error.read().decode())
        return (*result, dict(error.headers)) if include_headers else result
