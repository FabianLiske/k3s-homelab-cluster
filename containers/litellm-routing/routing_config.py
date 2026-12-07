"""Read and validate the routing policy."""
import json
import os
from pathlib import Path

CONFIG_PATH = Path(os.environ.get("ROUTING_CONFIG", "/etc/llm-routing/policy.json"))


def read_config(path=CONFIG_PATH):
    config = json.loads(Path(path).read_text())
    if type(config.get("version")) is not int or config["version"] != 2:
        raise ValueError("Unsupported routing policy version")
    stale = config.get("stale_seconds")
    if type(stale) is not int or stale <= 0:
        raise ValueError("Invalid stale_seconds")
    thresholds = config.get("thresholds")
    if not isinstance(thresholds, dict):
        raise ValueError("Invalid thresholds")
    for key in ("five_hour", "weekly"):
        value = thresholds.get(key)
        if type(value) not in (int, float) or not 0 < value <= 100:
            raise ValueError(f"Invalid threshold: {key}")
    return config
