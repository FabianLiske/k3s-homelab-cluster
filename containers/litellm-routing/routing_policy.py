"""Pure quota observation validation shared by gateway and collector."""

QUOTA_WINDOWS = {"300": 18000, "10080": 604800}


def quota_denial(observation, now, expected, five_hour_threshold, max_age, *, weekly_threshold=None):
    try:
        if observation["status"] != "ok":
            return "quota_unavailable"
        if not expected or any(observation[name] != expected for name in ("workspace_fingerprint", "account_fingerprint")):
            return "quota_binding"
        observed_at = observation["observed_at"]
        if type(observed_at) is not int or observed_at <= 0:
            return "quota_invalid"
        age = now - observed_at
        if age >= max_age:
            return "quota_stale"
        if age < -5:
            return "quota_invalid"
        bucket = observation["buckets"]["codex"]
        if type(bucket["blocked"]) is not bool:
            return "quota_invalid"
        for duration, seconds in QUOTA_WINDOWS.items():
            entry = bucket["windows"][duration]
            use, reset = entry["used_percent"], entry["resets_at"]
            if (type(use) not in (int, float) or not 0 <= use <= 100
                    or type(reset) is not int or reset > observed_at + seconds + 60):
                return "quota_invalid"
            if reset <= now:
                return "quota_reset_pending"
        if bucket["blocked"]:
            return "quota_blocked"
        thresholds = (
            ("300", "quota_five_hour", five_hour_threshold),
            ("10080", "quota_weekly", five_hour_threshold if weekly_threshold is None else weekly_threshold),
        )
        for duration, reason, threshold in thresholds:
            if bucket["windows"][duration]["used_percent"] >= threshold:
                return reason
    except (KeyError, TypeError, OverflowError):
        return "quota_invalid"
    return None

