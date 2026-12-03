# LiteLLM routing foundation experiments

The collector and mock gateway test run independently. Nothing here is loaded by the cluster's Kustomizations. This directory contains test credentials only. Never mount or copy the existing LiteLLM OAuth volume into the experiment.

## Isolated Codex collector

Requires Linux, Python 3.11+ and a Codex binary. The experiment used Codex CLI 0.173.0. Pass a **new** directory with an existing parent to `init`. The collector uses private file credentials, isolates home/XDG/Codex paths for its subprocess, and takes an exclusive lock in that state directory.

```sh
state=$(mktemp -d)
python3 experiments/llm-routing/collector.py init --state "$state/collector"
python3 experiments/llm-routing/collector.py login --state "$state/collector"
python3 experiments/llm-routing/collector.py watch --state "$state/collector"
```

Run `login` interactively and enter the displayed device code yourself on the OpenAI verification page. Select the same account and workspace that you authorized for LiteLLM. Keep device codes and the isolated state directory private. A missing or expired login produces an unavailable observation. Reauthenticate with the watch process stopped. The same state directory supports `once` for one read. Use `--output /path/to/snapshot.json` for atomic replacement into an existing writable directory. Keep stdout device prompts private and do not send them to centralized logs. The snapshot reports a hash of the account identifier when the RPC supplies it and separately hashes the account-read email. A matching email alone gives no proof of workspace equality. The snapshot carries per-bucket windows keyed by duration, UTC reset timestamps and observation time. A successful response may still omit a required window; any future consumer must require the expected account/bucket/windows and check age and reset timestamps. An RPC failure publishes unavailable rather than extending the previous sample.

The collector uses the [Codex App Server protocol](https://learn.chatgpt.com/docs/app-server), with no direct calls to the private usage endpoint.

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s experiments/llm-routing -v
```
