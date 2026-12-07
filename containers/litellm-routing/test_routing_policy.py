import copy
import json
import tempfile
import unittest
from pathlib import Path

from routing_config import read_config
from routing_policy import quota_denial


class QuotaTests(unittest.TestCase):
    def setUp(self):
        self.now = 1000000
        self.sample = {"status": "ok", "workspace_fingerprint": "hash", "account_fingerprint": "hash",
                       "observed_at": self.now, "buckets": {"codex": {"blocked": False, "windows": {
                           "300": {"used_percent": 89, "resets_at": self.now + 100},
                           "10080": {"used_percent": 79, "resets_at": self.now + 100}}}}}

    def check(self, sample=None):
        return quota_denial(self.sample if sample is None else sample, self.now, "hash", 90, 180,
                            weekly_threshold=80)

    def test_thresholds(self):
        self.assertIsNone(self.check())
        for window, reason, threshold in (("300", "quota_five_hour", 90), ("10080", "quota_weekly", 80)):
            for value in (threshold, threshold + 1):
                sample = copy.deepcopy(self.sample)
                sample["buckets"]["codex"]["windows"][window]["used_percent"] = value
                self.assertEqual(self.check(sample), reason)
        sample = copy.deepcopy(self.sample)
        sample["buckets"]["codex"]["windows"]["10080"]["used_percent"] = 90
        self.assertEqual(quota_denial(sample, self.now, "hash", 90, 180), "quota_weekly")

    def test_invalid_observations(self):
        cases = []
        for path, value, reason in [
            (("status",), "error", "quota_unavailable"),
            (("account_fingerprint",), "other", "quota_binding"),
            (("workspace_fingerprint",), "other", "quota_binding"),
            (("observed_at",), self.now - 180, "quota_stale"),
            (("observed_at",), self.now + 6, "quota_invalid"),
            (("observed_at",), True, "quota_invalid"),
            (("buckets", "codex", "blocked"), True, "quota_blocked"),
            (("buckets", "codex", "windows", "300", "used_percent"), 101, "quota_invalid"),
            (("buckets", "codex", "windows", "10080", "used_percent"), -1, "quota_invalid"),
            (("buckets", "codex", "windows", "300", "resets_at"), self.now, "quota_reset_pending"),
            (("buckets", "codex", "windows", "300", "resets_at"), self.now + 18061, "quota_invalid"),
        ]:
            sample = copy.deepcopy(self.sample)
            target = sample
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            cases.append((sample, reason))
        missing = copy.deepcopy(self.sample)
        del missing["buckets"]["codex"]["windows"]["10080"]
        cases.extend(((missing, "quota_invalid"), ({}, "quota_invalid")))
        for sample, reason in cases:
            with self.subTest(reason=reason, sample=sample):
                self.assertEqual(self.check(sample), reason)
        sample = copy.deepcopy(self.sample)
        sample["observed_at"] = self.now + 5
        self.assertIsNone(self.check(sample))


class ConfigTests(unittest.TestCase):
    def check(self, config):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "policy.json"
            path.write_text(json.dumps(config))
            return read_config(path)

    def test_valid(self):
        policy = {"version": 2, "stale_seconds": 180, "thresholds": {"five_hour": 90, "weekly": 90.5}}
        self.assertEqual(self.check(policy), policy)

    def test_invalid(self):
        base = {"version": 2, "stale_seconds": 180, "thresholds": {"five_hour": 90, "weekly": 90}}
        for key, value in (("version", 1), ("version", True), ("stale_seconds", 0),
                           ("stale_seconds", 1.5), ("thresholds", None)):
            config = copy.deepcopy(base)
            config[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.check(config)
        for field in ("five_hour", "weekly"):
            for value in (0, 101, True, None, "90"):
                config = copy.deepcopy(base)
                config["thresholds"][field] = value
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    self.check(config)


if __name__ == "__main__":
    unittest.main()
