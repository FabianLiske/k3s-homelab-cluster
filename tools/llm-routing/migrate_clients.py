"""Stage Hermes and OpenCode picker and saved selections in a new private directory."""
import argparse
import json
from pathlib import Path
import re

import yaml

RENAMES = {
    "external/codex/gpt-6.2-sol": "external/codex/gpt-sol",
    "external/codex/gpt-6.2-astra": "external/codex/gpt-astra",
    "external/codex/gpt-6.1-terra": "external/codex/gpt-terra",
    "external/codex/gpt-6-luna": "external/codex/gpt-luna",
    "external/openrouter/deepseek-v4.1-flash-1017": "external/openrouter/deepseek-flash",
    "external/openrouter/glm": "external/openrouter/kimi-k3.2-flash",
    "external/openrouter/glm-5.3": "external/openrouter/kimi-k3.2-flash",
    "external/openrouter/glm-flash": "external/openrouter/deepseek-flash",
    "external/openrouter/glm-5.3-flash": "external/openrouter/deepseek-flash",
    "external/openrouter/solar-mini-4-5": "external/openrouter/solar-mini",
    "external/openrouter/jev-1.14": "external/openrouter/jev",
}
LABELS = {
    "gpt-sol": "GPT Sol", "gpt-terra": "GPT Terra", "gpt-luna": "GPT Luna", "gpt-astra": "GPT Astra",
    "deepseek-flash": "DeepSeek Flash", "kimi-k3.2-flash": "Kimi K3.2 Flash", "solar-mini": "Solar Mini",
    "jev": "Jev",
}


def parse(text):
    # The local JSONC file uses full-line comments. Reject unsupported syntax.
    return json.loads(re.sub(r"(?m)^[ \t]*//.*$", "", text))


def migrate(text, state):
    config = parse(text)
    models = config["provider"]["litellm"]["models"]
    for old, new in RENAMES.items():
        if old not in models:
            continue
        if new in models:
            raise ValueError(f"Picker collision for {new}")
        entry = models[new] = models.pop(old)
        text = text.replace(json.dumps(old), json.dumps(new))
        if "name" in entry:
            name = entry["name"]
            label = LABELS[new.split("/")[-1]] + (" (Codex OAuth)" if "/codex/" in new else " (OpenRouter)")
            text = text.replace(json.dumps(name), json.dumps(label))
            entry["name"] = label
    for field in ("model", "small_model"):
        for old, new in RENAMES.items():
            if config.get(field) == "litellm/" + old:
                config[field] = "litellm/" + new
                text = text.replace(json.dumps("litellm/" + old), json.dumps(config[field]))
    if parse(text) != config:
        raise ValueError("Unexpected edit outside the LiteLLM picker or defaults")
    for field in ("recent", "favorite"):
        for item in state.get(field, []):
            if item.get("providerID") == "litellm":
                item["modelID"] = RENAMES.get(item["modelID"], item["modelID"])
    for field in ("variant", "speed"):
        values = state.get(field, {})
        for old, new in RENAMES.items():
            source, dest = "litellm/" + old, "litellm/" + new
            if source in values:
                if dest in values and values[dest] != values[source]:
                    raise ValueError(f"Conflicting {field} for {new}")
                values[dest] = values.pop(source)
    return text, state


def migrate_hermes(text):
    config = yaml.safe_load(text)
    for provider in config["custom_providers"]:
        models = provider.get("models", {})
        if "agent/supervisor" not in models:
            continue
        if "external/supervisor" in models and ("external/codex/gpt-sol" in models or "external/codex/gpt-6.2-sol" in models):
            if models["external/supervisor"] != {}:
                raise ValueError("Review custom settings on the retired Supervisor shortcut")
            del models["external/supervisor"]
            text = re.sub(r"(?m)^[ \t]+external/supervisor:[ \t]*\{\}[ \t]*\n", "", text)
        for old, new in RENAMES.items():
            if old in models:
                if new in models:
                    raise ValueError(f"Hermes collision for {new}")
                models[new] = models.pop(old)
                text = re.sub(rf"(?m)^([ \t]+){re.escape(old)}:", rf"\g<1>{new}:", text)
    if yaml.safe_load(text) != config:
        raise ValueError("Unexpected edit outside the Hermes model catalog")
    return text


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--home", type=Path, default=Path.home())
    args = parser.parse_args()
    text, state = migrate((args.home / ".config/opencode/opencode.jsonc").read_text(),
                          json.loads((args.home / ".local/state/opencode/model.json").read_text()))
    hermes = migrate_hermes((args.home / ".hermes/config.yaml").read_text())
    args.output.mkdir(mode=0o700)
    (args.output / "config.yaml").write_text(hermes)
    (args.output / "opencode.jsonc").write_text(text)
    (args.output / "model.json").write_text(json.dumps(state, indent=2) + "\n")
