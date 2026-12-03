import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from collector import Unavailable, checked_state, init_state, normalize

HERE = Path(__file__).parent
ACCOUNT = {"account": {"type": "chatgpt", "email": "fixture@example.test", "planType": "plus"}}
FAKE = """#!/usr/bin/env python3
import json, os, sys, time
from pathlib import Path
assert os.environ["HOME"] == os.environ["CODEX_HOME"] == os.getcwd()
assert 'cli_auth_credentials_store="file"' in sys.argv
for line in sys.stdin:
    call = json.loads(line)
    match call["method"]:
        case "initialized":
            continue
        case "initialize":
            result = {}
        case "account/login/start":
            assert call["params"] == {"type": "chatgptDeviceCode"}
            result = {"loginId": "fixture-login", "verificationUrl": "https://auth.openai.com/codex/device",
                      "userCode": "FAKE-CODE"}
            print(json.dumps({"id": call["id"], "result": result}), flush=True)
            print(json.dumps({"method": "account/login/completed",
                              "params": {"loginId": "fixture-login", "success": True}}), flush=True)
            continue
        case "account/read":
            if call["params"]["refreshToken"]:
                Path("refresh-requested").touch()
            result = {"account": {"type": "chatgpt", "email": "fixture@example.test", "planType": "plus"},
                      "workspaceRouting": {"chatgptAccountId": "fixture-account"}}
        case "account/rateLimits/read":
            if Path("rpc-error").is_file():
                print(json.dumps({"id": call["id"], "error": {"code": 401, "message": "sensitive fake error"}}), flush=True)
                continue
            result = {"accountId": "fixture-account", "rateLimitsByLimitId": {"codex": {
                "primary": {"usedPercent": 7, "windowDurationMins": 300, "resetsAt": int(time.time()) + 600},
                "secondary": {"usedPercent": 17, "windowDurationMins": 10080, "resetsAt": int(time.time()) + 3600},
            }}}
        case _:
            raise AssertionError(call["method"])
    print(json.dumps({"id": call["id"], "result": result}), flush=True)
"""


class CollectorTest(unittest.TestCase):
    def test_missing_and_expired_windows(self):
        for primary in (None, {"usedPercent": 10, "windowDurationMins": 300, "resetsAt": 99}):
            with self.assertRaisesRegex(Unavailable, "no_usable_windows"):
                normalize(ACCOUNT, {"rateLimits": {"limitId": "codex", "primary": primary}}, 100)

    def test_state_requires_private_initialized_directory(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaisesRegex(Unavailable, "state_directory_not_initialized"):
                checked_state(Path(root))
            state = Path(root) / "collector"
            init_state(state)
            state.chmod(0o755)
            with self.assertRaisesRegex(Unavailable, "state_directory_not_private"):
                checked_state(state)

    def test_device_login_protocol(self):
        with tempfile.TemporaryDirectory() as root:
            state = Path(root) / "auth"
            init_state(state)
            binary = Path(root) / "fake"
            binary.write_text(FAKE)
            binary.chmod(0o700)
            result = subprocess.run(
                [sys.executable, str(HERE / "collector.py"), "login", "--state", str(state), "--codex", str(binary)],
                capture_output=True, text=True, timeout=10, check=True,
            )
            prompt, snapshot = result.stdout.splitlines()
            self.assertIn("FAKE-CODE", prompt)
            self.assertEqual(json.loads(snapshot)["status"], "ok")

    def test_workspace_mismatch_is_unavailable(self):
        account = {**ACCOUNT, "workspaceRouting": {"chatgptAccountId": "workspace-a"}}
        result = {"accountId": "workspace-b", "rateLimits": {"limitId": "codex", "primary": {
            "usedPercent": 1, "windowDurationMins": 300, "resetsAt": 200,
        }}}
        with self.assertRaisesRegex(Unavailable, "workspace_quota_mismatch"):
            normalize(account, result, 100)

    def test_refresh_uses_app_server_rpc(self):
        with tempfile.TemporaryDirectory() as root:
            state = Path(root) / "auth"
            init_state(state)
            binary = Path(root) / "fake"
            binary.write_text(FAKE)
            binary.chmod(0o700)
            result = subprocess.run(
                [sys.executable, str(HERE / "collector.py"), "refresh", "--state", str(state), "--codex", str(binary)],
                capture_output=True, text=True, timeout=10, check=True,
            )
            self.assertTrue((state / "refresh-requested").is_file())
            sample = json.loads(result.stdout)
            self.assertTrue(sample["account_fingerprint"])
            self.assertEqual(sample["account_fingerprint"], sample["workspace_fingerprint"])

    def test_watch_repeats_and_replaces_snapshot_on_rpc_failure(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            state = root / "auth"
            init_state(state)
            binary = root / "fake"
            binary.write_text(FAKE)
            binary.chmod(0o700)
            output = root / "snapshot.json"
            command = [sys.executable, str(HERE / "collector.py"), "watch", "--state", str(state),
                       "--codex", str(binary), "--output", str(output), "--interval", "1"]
            with subprocess.Popen(command, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}) as process:
                try:
                    first = self.wait_for(output, lambda sample: sample.get("status") == "ok")
                    self.assertEqual(set(first["buckets"]["codex"]["windows"]), {"300", "10080"})
                    self.assertNotIn("fixture@example", json.dumps(first))
                    self.assertNotIn("fixture-account", json.dumps(first))
                    self.wait_for(output, lambda sample: sample.get("observed_at", 0) > first["observed_at"])
                    (state / "rpc-error").touch()
                    rejected = self.wait_for(output, lambda sample: sample.get("status") == "unavailable")
                    self.assertEqual(rejected, {"status": "unavailable", "reason": "quota_rpc_error"})
                finally:
                    process.terminate()
                    self.assertEqual(process.wait(timeout=10), 0)

    def wait_for(self, path, predicate):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if path.exists():
                sample = json.loads(path.read_text())
                if predicate(sample):
                    return sample
            time.sleep(0.05)
        self.fail(f"Expected state not reached at {path}")


if __name__ == "__main__":
    unittest.main()
