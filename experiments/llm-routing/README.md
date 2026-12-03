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

When supplied by App Server, a separate hash of the selected workspace ID is included and must match the quota account ID. To check a managed credential refresh explicitly, stop the watcher and run the `refresh` action against the same isolated state. It requests `account/read(refreshToken=true)` once and then reads quota. Routine polling leaves proactive refresh off.

The collector uses the [Codex App Server protocol](https://learn.chatgpt.com/docs/app-server), with no direct calls to the private usage endpoint.

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s experiments/llm-routing -v
```

## Network-isolated LiteLLM contract probe

The runner uses the deployed image digest, disables networking except for in-container loopback, and mounts only this directory read-only. The Python harness starts two mock HTTP paths and LiteLLM inside that same container. The configured models exercise the ChatGPT and OpenRouter adapters, including their cross-format translations. The harness creates a synthetic OAuth file in the container's temporary filesystem because Chat through the Codex adapter asks the authenticator for a token even when given a fixture API key. Only the fixture-auth function knows the synthetic bearer. Do not copy fixture credentials or the test auth hook into a production config.

```sh
docker pull ghcr.io/berriai/litellm@sha256:ce00096d012719d58c52cecfa373f7c6256dd1b0ff08f6fa607e10e9628f1f46
experiments/llm-routing/run-probe.sh
LITELLM_RUST=0 experiments/llm-routing/run-probe.sh
LITELLM_RUST=1 experiments/llm-routing/run-probe.sh
LITELLM_RUST_FIRST=1 experiments/llm-routing/run-probe.sh
experiments/llm-routing/run-probe.sh --negative-gate
```

The runner asserts the exact number and destination of mock dispatches per request, including zero dispatches for a bad key or opaque continuation. Negative mode deliberately feeds the router a deployment that the policy excluded and expects both API formats to fail with zero mock calls. A deployment hook invocation alone does not count as upstream dispatch. [Results and next gates](../../docs/intelligent-llm-routing-validation.md).

## Native key and PostgreSQL probe

Pull the same LiteLLM digest as above and PostgreSQL 17.12, then run the native harness.

```sh
docker pull docker.io/library/postgres@sha256:97fb53376be3e4fb1a8a61421daa69dcc3bf2fa39bda3259f5245f9a455af1a9
experiments/llm-routing/run-native-probe.sh
```

The runner starts PostgreSQL on a network-disabled container and shares its loopback namespace with the test gateway. It publishes no ports and cleans up the disposable instances. The native run exercises real generated virtual keys, role discovery, model and route ACLs, concurrent session attribution, injected request overrides and streaming failures. The same test explicitly distinguishes mock upstream calls from callback counts. The fixture alias and keys are test-only.
