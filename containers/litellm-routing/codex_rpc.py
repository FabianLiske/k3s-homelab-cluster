"""Isolated Codex App Server JSON-RPC and sanitized quota snapshots."""
import asyncio
import hashlib
import json
import math
import os
import stat
import time
from contextlib import asynccontextmanager


class Unavailable(Exception):
    """Sanitized failure reason safe to publish."""


@asynccontextmanager
async def app_server(binary, state):
    env = {
        "PATH": os.environ.get("PATH", os.defpath),
        "HOME": str(state),
        "CODEX_HOME": str(state),
        "XDG_CONFIG_HOME": str(state / "config"),
        "XDG_DATA_HOME": str(state / "data"),
        "XDG_CACHE_HOME": str(state / "cache"),
    }
    process = await asyncio.create_subprocess_exec(
        binary, "-c", 'cli_auth_credentials_store="file"', "app-server",
        cwd=state, env=env, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        limit=1024 * 1024,
    )
    rpc = Rpc(process)
    try:
        await rpc.call("initialize", {"clientInfo": {"name": "homelab_quota_collector", "version": "0.1.0"}})
        await rpc.send({"method": "initialized"})
        yield rpc
    finally:
        if process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), 3)
            except TimeoutError:
                process.kill()
                await process.wait()


class Rpc:
    def __init__(self, process):
        self.process = process
        self.sequence = 0

    async def send(self, message):
        self.process.stdin.write(json.dumps(message).encode() + b"\n")
        await self.process.stdin.drain()

    async def receive(self):
        line = await self.process.stdout.readline()
        if not line:
            raise Unavailable("app_server_closed")
        return json.loads(line)

    async def call(self, method, params=None):
        self.sequence += 1
        request = {"id": self.sequence, "method": method}
        if params is not None:
            request["params"] = params
        async with asyncio.timeout(15):
            await self.send(request)
            while True:
                message = await self.receive()
                if message.get("id") == self.sequence and "method" not in message:
                    if "error" in message:
                        raise Unavailable("quota_rpc_error" if method == "account/rateLimits/read" else "rpc_error")
                    return message["result"]


def init_state(path):
    path.mkdir(mode=0o700)
    (path / ".quota-probe").touch(mode=0o600, exist_ok=False)


def checked_state(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise Unavailable("state_directory_not_private")
    if not (path / ".quota-probe").is_file():
        raise Unavailable("state_directory_not_initialized")
    return path.resolve()


def fingerprint(value):
    return hashlib.sha256(value.encode()).hexdigest() if isinstance(value, str) and value else None


def normalize(account, result, observed_at):
    if (account.get("account") or {}).get("type") != "chatgpt":
        raise Unavailable("chatgpt_login_required")
    buckets = result.get("rateLimitsByLimitId")
    if not buckets and isinstance(result.get("rateLimits"), dict):
        single = result["rateLimits"]
        buckets = {single["limitId"]: single}
    if not isinstance(buckets, dict) or not buckets:
        raise Unavailable("no_quota_buckets")
    normalized = {}
    for bucket, snapshot in buckets.items():
        windows = {}
        for slot in ("primary", "secondary"):
            window = snapshot.get(slot)
            if not isinstance(window, dict):
                continue
            minutes, used, reset = (window.get(k) for k in ("windowDurationMins", "usedPercent", "resetsAt"))
            if (type(minutes) is int and minutes > 0 and type(used) in (int, float)
                    and math.isfinite(used) and 0 <= used <= 100
                    and type(reset) is int and reset > observed_at):
                windows[str(minutes)] = {"used_percent": used, "resets_at": reset}
        if snapshot.get("limitId") not in (None, bucket):
            raise Unavailable("quota_bucket_mismatch")
        normalized[bucket] = {
            "windows": windows,
            "blocked": bool(snapshot.get("rateLimitReachedType") or snapshot.get("spendControlReached")),
        }
    if not any(item["windows"] for item in normalized.values()):
        raise Unavailable("no_usable_windows")
    workspace = account.get("workspaceRouting") or {}
    quota_account = fingerprint(result.get("accountId"))
    workspace_account = fingerprint(workspace.get("chatgptAccountId"))
    if quota_account and workspace_account and quota_account != workspace_account:
        raise Unavailable("workspace_quota_mismatch")
    return {
        "status": "ok",
        "observed_at": observed_at,
        "account_fingerprint": quota_account,
        "workspace_fingerprint": workspace_account,
        "login_fingerprint": fingerprint(account["account"].get("email")),
        "plan": account["account"].get("planType"),
        "buckets": normalized,
    }


async def poll(rpc, refresh=False):
    account = await rpc.call("account/read", {"refreshToken": refresh})
    if (account.get("account") or {}).get("type") != "chatgpt":
        raise Unavailable("chatgpt_login_required")
    result = await rpc.call("account/rateLimits/read")
    return normalize(account, result, int(time.time()))


async def login(rpc):
    result = await rpc.call("account/login/start", {"type": "chatgptDeviceCode"})
    if result.get("verificationUrl") != "https://auth.openai.com/codex/device":
        raise Unavailable("unexpected_verification_origin")
    print(f"Visit {result['verificationUrl']} and enter {result['userCode']}.", flush=True)
    async with asyncio.timeout(900):
        while True:
            message = await rpc.receive()
            params = message.get("params", {})
            if message.get("method") == "account/login/completed" and params.get("loginId") == result["loginId"]:
                if not params.get("success"):
                    raise Unavailable("device_login_failed")
                return
