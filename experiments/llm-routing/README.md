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

## Native quota-router contract

`probe.py` supplies the mock HTTP upstreams used by
`containers/litellm-routing/native_test.py`; it is not a standalone probe.
The historical single-role probe helpers were removed with the v2 quota router.

With the candidate gateway image and the exact PostgreSQL image already
available locally, run:

```sh
ROUTING_TEST_IMAGE=llm-routing-gateway:test containers/litellm-routing/run-native-tests.sh
```

The runner uses `--pull never`, bootstraps a disposable PostgreSQL instance
with the production bootstrap SQL, and shares its network-disabled namespace
with the gateway and mock upstreams. It creates real virtual keys and a fixture
catalog; it does not contact production or perform live inference. The test
writes quota observations as the disposable DB superuser. Its synthetic
`auth.json` contains account ID `fixture-account`; both quota fingerprints and
`ROUTING_ACCOUNT_SHA256` are the SHA-256 of that ID. Quota changes wait for
the gateway's five-second cache to expire.

The matrix checks threshold and invalid-quota failover, ordered native provider
fallback for Chat and Responses, streaming interruption, provider-owned state,
direct aliases, and absence of new attempt rows. `local/test` uses the paid
mock adapter as a stand-in to test that the unmanaged model group is untouched;
it does not exercise a real local inference backend. A permission revocation
simulates a quota database read failure rather than a full database outage.
The fallback header is checked when exposed by the pinned LiteLLM image.
