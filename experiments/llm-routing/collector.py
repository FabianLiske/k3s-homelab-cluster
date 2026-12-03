"""Isolated Codex App Server quota probe. Standard library only."""
import argparse
import asyncio
import fcntl
import hashlib
import json
import math
import os
import signal
import stat
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path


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
        await rpc.call("initialize", {"clientInfo": {"name": "quota_probe", "version": "0.1.0"}})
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


def publish(path, snapshot):
    if path is None:
        print(json.dumps(snapshot), flush=True)
        return
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as handle:
        pending = Path(handle.name)
        try:
            json.dump(snapshot, handle)
            handle.flush()
            os.replace(pending, path)
        finally:
            pending.unlink(missing_ok=True)


async def run(args):
    state = checked_state(args.state)
    while True:
        try:
            async with app_server(args.codex, state) as rpc:
                if args.action == "login":
                    await login(rpc)
                while True:
                    snapshot = await poll(rpc, refresh=args.action == "refresh")
                    publish(args.output, snapshot)
                    if args.action != "watch":
                        return 0
                    await asyncio.sleep(args.interval)
        except (Unavailable, OSError, TimeoutError, ValueError, TypeError, KeyError, AttributeError) as error:
            reason = str(error) if isinstance(error, Unavailable) else "app_server_unavailable"
            publish(args.output, {"status": "unavailable", "reason": reason})
            if args.action != "watch":
                return 1
            await asyncio.sleep(args.interval)


async def main_async(args):
    task = asyncio.create_task(run(args))
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, task.cancel)
    try:
        return await task
    except asyncio.CancelledError:
        return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "login", "once", "watch", "refresh"))
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--interval", type=float, default=60)
    args = parser.parse_args()
    if not math.isfinite(args.interval) or args.interval < 1:
        parser.error("--interval must be at least one second")
    os.umask(0o077)
    try:
        if args.action == "init":
            init_state(args.state)
            return 0
        state = checked_state(args.state)
        with (state / ".collector.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise Unavailable("collector_already_running") from exc
            return asyncio.run(main_async(args))
    except (Unavailable, OSError) as exc:
        parser.exit(1, f"{exc if isinstance(exc, Unavailable) else 'state or output path unavailable'}\n")


if __name__ == "__main__":
    raise SystemExit(main())
