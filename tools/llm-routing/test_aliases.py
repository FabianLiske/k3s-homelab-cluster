import json
from pathlib import Path
import unittest
from unittest.mock import patch

import yaml

import migrate_clients as clients
import smoke


ROOT = Path(__file__).resolve().parents[2] / "apps/internal/llm/litellm"


class AliasTests(unittest.TestCase):
    def test_catalog(self):
        config = yaml.safe_load(yaml.safe_load((ROOT / "configmap.yaml").read_text())["data"]["config.yaml"])
        aliases = config["router_settings"]["model_group_alias"]
        models = config["model_list"]
        direct = {m["model_name"]: m["litellm_params"] for m in models
                  if m["model_name"].startswith("external/")
                  and (m.get("model_info") or {}).get("mode") not in ("embedding", "audio_speech")}
        self.assertEqual(set(direct), set(clients.RENAMES.values()))
        self.assertEqual(sum(m["model_name"] in direct for m in models), 8)
        self.assertEqual(aliases, {"agent/decision": "external/openrouter/jev"})
        self.assertNotIn("external/supervisor", direct)
        self.assertTrue(set(clients.RENAMES).isdisjoint(direct.keys() | aliases.keys()))
        self.assertEqual(direct["external/codex/gpt-sol"]["model"], "chatgpt/gpt-6.2-sol")
        self.assertEqual(direct["external/openrouter/jev"]["model"], "openrouter/typesafe/jev-1.16")
        self.assertEqual(direct["external/codex/gpt-astra"]["model"], "chatgpt/gpt-6.3-astra")
        self.assertEqual(direct["external/openrouter/deepseek-flash"]["model"],
                         "openrouter/deepseek/deepseek-v4.1-flash-1214")
        self.assertEqual(direct["external/openrouter/kimi-k3.2-flash"]["model"],
                         "openrouter/moonshotai/kimi-k3.2-flash")
        roles = {"agent/supervisor": ("codex/gpt-sol", "openrouter/kimi-k3.2-flash"),
                 "agent/coder": ("codex/gpt-terra", "openrouter/deepseek-flash"),
                 "agent/worker": ("codex/gpt-luna", "openrouter/deepseek-flash"),
                 "agent/lightweight": ("codex/gpt-luna", "openrouter/solar-mini")}
        for name, pair in roles.items():
            deployments = [m for m in models if m["model_name"] == name]
            self.assertEqual(len(deployments), 2)
            for order, (entry, family) in enumerate(zip(deployments, pair), 1):
                expected = dict(direct["external/" + family], order=order)
                if name == "agent/supervisor" and order == 1:
                    expected["max_parallel_requests"] = 8
                self.assertEqual(entry["litellm_params"], expected)
        catalog = {m["model_name"] for m in models} | aliases.keys()
        def response(path, *_):
            if path == "/v1/models":
                return json.dumps({"data": [{"id": name} for name in catalog]})
            return json.dumps({"id": 1, "result": {"tools": [{"name": group + "-test"} for group in smoke.MCP_GROUPS]}})
        with patch.object(smoke, "request", response):
            smoke.gateway_checks("fixture")
            catalog.add("external/codex/gpt-6.2-sol")
            with self.assertRaises(RuntimeError):
                smoke.gateway_checks("fixture")
            catalog.remove("external/codex/gpt-6.2-sol")
            catalog.remove("external/codex/gpt-sol")
            with self.assertRaises(RuntimeError):
                smoke.gateway_checks("fixture")

    def test_clients(self):
        old = "external/codex/gpt-6.2-sol"
        new = "external/codex/gpt-sol"
        text = '// settings\n' + json.dumps({"provider": {"litellm": {"models": {old: {"name": "Sol"}}}}})
        state = {"recent": [{"providerID": "litellm", "modelID": old}],
                 "favorite": [{"providerID": "other", "modelID": old}], "variant": {"litellm/" + old: "high"}}
        updated, state = clients.migrate(text, state)
        self.assertEqual(state["recent"][0]["modelID"], new)
        self.assertEqual(state["favorite"][0]["modelID"], old)
        self.assertEqual(state["variant"], {"litellm/" + new: "high"})
        self.assertEqual(clients.migrate(updated, state)[0], updated)
        hermes = f"custom_providers:\n- models:\n    agent/supervisor: {{}}\n    {old}: {{}}\n"
        with_shortcut = hermes + "    external/supervisor: {}\n"
        self.assertEqual(clients.migrate_hermes(with_shortcut), hermes.replace(old, new))
