# Minimal quota-based LiteLLM routing

This document describes the prepared v2 configuration, not proof of a live
rollout. The gateway image and policy must be deployed together.

## Goal and rules

The four managed groups `agent/supervisor`, `agent/coder`, `agent/worker`
and `agent/lightweight` prefer the Codex subscription while both quota windows
are below their thresholds. The version 2 policy sets both thresholds to 90%.
A fresh observation below both thresholds permits Codex; reaching either
threshold selects OpenRouter for new requests. A fresh observation after reset
returns traffic to Codex automatically. Decisions are per request.

`agent/decision` remains an alias for the direct OpenRouter decision model;
`external/*` and `local/*` remain direct routes, outside managed routing.
Virtual keys still enforce native model ACLs.

## Stable direct aliases

Prepared against Flux main e7c8bff. The alias migration changes the catalog
and pod revision only. Keep the verified gateway digest, v2 policy, order,
fallback and collector unchanged. The quota hook ignores direct requests.
OpenRouter price caps live in provider request parameters and are independent
of both the quota decision and reported usage costs.

| Public family under `external/` | Existing provider pin |
|---|---|
| `codex/gpt-sol` | `chatgpt/gpt-6.2-sol` |
| `codex/gpt-astra` | `chatgpt/gpt-6.3-astra` |
| `codex/gpt-terra` | `chatgpt/gpt-6.1-terra` |
| `codex/gpt-luna` | `chatgpt/gpt-6-luna` |
| `openrouter/deepseek-flash` | `openrouter/deepseek/deepseek-v4.1-flash-1214` |
| `openrouter/kimi-k3.2-flash` | `openrouter/moonshotai/kimi-k3.2-flash` |
| `openrouter/solar-mini` | `openrouter/upstage/solar-mini-4-5` |
| `openrouter/jev` | `openrouter/typesafe/jev-1.16` |

Each family is a single LiteLLM model_name. Only litellm_params.model
contains the provider version. Direct deployment IDs follow the stable
names, so dashboards grouping by deployment ID will see a one-time split.
Role IDs and shared YAML anchors stay unchanged. Versioned public names
disappear at cutover. The only supervisor entry is `agent/supervisor`.
Use `external/codex/gpt-sol` for direct Sol access. Use agent/decision or external/openrouter/jev through the
Decision API (/v1/systemone or /v1/decisions).

Revision v2 removes the redundant supervisor shortcut. To roll back just
that removal restore the v1 alias map and `stable-direct-aliases-v1`
revision together, keeping all stable direct names.

### Release checks

```sh
git diff --check
kubectl kustomize apps >/dev/null
python3 -B -m unittest discover -s tools/llm-routing
python3 -B -m unittest discover -s containers/litellm-routing -p 'test_*.py'
ROUTING_TEST_IMAGE=$(awk '/gateway@/{print $2}' apps/internal/llm/litellm/deployment.yaml) containers/litellm-routing/run-native-tests.sh
```

The local apps render contained 226 resources. Four routing unit tests and
two catalog/client tests passed. The native suite uses the pinned image,
a disposable database and mock upstreams. The direct groups and alias
map come from the manifest. The failure simulations use test role groups.

1. Recheck Flux revision, readiness, catalog and grants. At baseline the
   live ConfigMap matched e7c8bff. The relevant all-proxy-models keys
   already cover the new names. They do not enforce role-only access.
   Two other keys explicitly listed versioned Jev. Identify their consumers
   and migrate any active grants and requests to external/openrouter/jev
   during cutover. Obtain approval for ACL and client writes separately.
2. Arrange an approved restart window. Quiesce clients, privately back up
   client files and grants, then run
   `python3 tools/llm-routing/migrate_clients.py /private/new-directory`
   outside the repository. Output may contain credentials. Review privately.
   Include other profiles, saved sessions and any PVC in the inventory.
3. With deployment approval, release the isolated catalog and revision via
   Flux. Verify stable-direct-aliases-v2, readiness, stable model visibility
   and absence of old names. Install staged config.yaml in ~/.hermes,
   opencode.jsonc in ~/.config/opencode and model.json in
   ~/.local/state/opencode, preserving permissions. Recheck the picker,
   recent choices, favorites, variants and role defaults before resuming.
   Obtain separate approval for inference and provider costs.
4. On unexpected denial, provider, cost or readiness failure, quiesce
   clients and restore client files and grants first. Revert only the
   alias catalog and revision via approved GitOps to
   `minimal-quota-routing-v1`. Recheck readiness, old names and ACLs.
   Preserve auth state, storage, schema, policy and image.

### Upstream revision astra-63-jev-116-deepseek-1214

The three direct groups use the pins in the table above. No client changes
are needed. [Astra 6.3](https://developers.openai.com/api/docs/models/gpt-6.3-astra)
uses the Codex Responses adapter. [Jev 1.16](https://openrouter.ai/typesafe/jev-1.16)
also serves `agent/decision` on the Decision API.
[DeepSeek Flash 1214](https://openrouter.ai/deepseek/deepseek-v4.1-flash-1214)
also serves the paid `agent/coder` fallback through the shared YAML anchor.
The Codex primary remains Terra. Price caps and quota thresholds are unchanged.

Check the live model mappings after deployment. Catalog and mock tests cannot
confirm subscription entitlement, actual charges or model quality. For an
approved rollback revert the pin commit, restoring Astra 6.2, Jev 1.14,
DeepSeek 1017 and `stable-direct-aliases-v2` together. Keep the stable names.

### Upstream revision kimi-k32-supervisor-deepseek-worker

The GLM 5.3 direct aliases retire; `external/openrouter/kimi-k3.2-flash`
replaces them. The managed supervisor fallback moves from GLM 5.3 to Kimi
K3.2 Flash; the worker fallback moves from GLM 5.3 Flash to DeepSeek Flash
1214 (shared anchor with the coder fallback). Order, `model_info` ID prefixes,
the quota hook, collector and policy are unchanged, so the gateway image and
policy ConfigMap stay as they are. Clients that still request
`external/openrouter/glm` or `external/openrouter/glm-flash` must switch to
the new alias or to `agent/*`; `tools/llm-routing/migrate_clients.py` maps the
retired names to Kimi K3.2 Flash and DeepSeek Flash respectively. Price caps:
Kimi K3.2 Flash 0.35/1.3 USD per million tokens. For rollback restore the
previous commit's catalog and revision together.

## Order chain and evidence

Each managed group contains a Codex deployment with `litellm_params.order: 1`
and an OpenRouter deployment with `order: 2`. The hook filters deployments
when Codex is ineligible; otherwise native LiteLLM selects the first order.
`num_retries: 0` and `max_fallbacks: 1` allow one same-group fallback without
retrying the first deployment. No client-visible fallback group or model-name
rewrite is necessary. A Codex error before output may cause a paid OpenRouter
attempt, including for client errors such as 400. A started stream must not be
replayed or mixed with a second provider.

The design is based on inspection of the pinned LiteLLM router source:
`litellm_types/router.py` and `types/litellm_params.py` define `order`,
`utils.py` reads and selects it, and `router_rust/core.py` implements the
order fallback and per-attempt deployment filter. A prior local runtime probe
observed Codex preference, a Codex-to-OpenRouter hop before the first chunk,
and no hop after content. These probes are not evidence for the new image or
for the Responses endpoint: the native contract suite on the exact candidate
digest is the deployment gate, and must be repeated for image upgrades.

## Quota and fail-safe

The collector writes the subscription observation to `llm_routing.quota`.
The gateway reads it using a read-only role with short timeouts and a five
second cache. `quota_denial` validates status, account/workspace fingerprint,
freshness, both windows, percentages, reset timestamps and blocked state.
The gateway also checks its inference account against the configured account
fingerprint; collector and inference OAuth credentials remain separate.

Missing, stale, malformed, blocked or mismatched data and database errors
exclude Codex and select OpenRouter, rather than blocking all requests. A
past reset remains ineligible until a fresh collector observation arrives.
OpenRouter being unavailable does not permit a quota-ineligible Codex attempt.
Paid traffic can therefore increase during a prolonged collector outage.
Use an independent OpenRouter spending limit as a backstop.

The API requires complete client-supplied context. Provider-owned continuation
state is rejected before dispatch, while `reasoning_details` is allowed.
Client routing overrides are rejected. Tool results can continue with matching
`call_id` and explicit history; upstream Codex storage remains disabled.

## Components

- `apps/internal/llm/litellm/configmap.yaml`: catalog, native order and aliases.
- `apps/internal/llm/litellm/routing/policy.json`: freshness and thresholds.
- `containers/litellm-routing/`: gateway hook, quota validation and collector.
- `tools/llm-routing/smoke.py`: health, model, MCP and optional inference checks.
- PostgreSQL retains the quota and existing schema; the new gateway does not
  write a routing attempt ledger. The collector code is unchanged.
- Grafana shows collector health, quota, eligibility, routing and native spend.

Unit tests: `python3 -m unittest discover -s containers/litellm-routing -p 'test_*.py'`.
The native contract suite runs
`ROUTING_TEST_IMAGE=<candidate> containers/litellm-routing/run-native-tests.sh`
against a disposable PostgreSQL and the pinned image, without external network
access.

## Operations

Check `llm_routing_codex_eligible`,
`llm_routing_requests_total{role,provider,reason}` and quota errors alongside
collector health and observation age. Native `litellm_spend_metric_total`
provides spend telemetry; it is not a budget enforcement mechanism. An alert
for `codex_quota_collector_healthy == 0` or an observation older than 300s
should warn that traffic can be paid. Verify alert configuration separately.

Investigate stale observations, account mismatches and auth failures without
printing OAuth state or credentials. For gateway reauthentication, quiesce
consumers and follow the device authorization procedure in the
[LiteLLM README](../apps/internal/llm/litellm/README.md); the collector uses
separate credentials. Preserve both auth PVCs. The direct Sol alias retains
its existing concurrency cap; managed supervisor does not share that cap.
Concurrent refresh remains a risk and requires operational care.

Live health/model/MCP checks require cluster-read authorization. The routed
smoke checks the quota snapshot; `--model ... --provider ...` creates a
short-lived key and sends inference, potentially incurring cost. Obtain
separate inference approval. The provider header is checked when exposed;
otherwise the quota precondition is not proof of actual provider selection.

## Two-step rollout and rollback

1. Merge only gateway implementation/tests first, retaining the old deployment
   image and policy. Build and publish the candidate image using the workflow.
2. Verify its immutable digest and run the complete native contract suite
   against that exact image, including Responses, streaming, ACL and fail-safe
   cases. Obtain independent review before activation.
3. Replace the deliberately invalid digest placeholder in `deployment.yaml`
   with the verified digest. Commit the image, policy, catalog, revision,
   dashboard, smoke and docs together. Push/reconciliation is production
   deployment and requires separate authorization. The policy ConfigMap hash
   changes and the catalog revision triggers a restart.
4. After authorized deployment, check readiness, models, MCP, logs, metrics and
   collector freshness; separately approve inference and any paid threshold
   test. Observe natural threshold/reset transitions. A render is not live proof.

If activation fails, revert the entire second commit to restore the previous
image, policy and catalog together. Retain the database, schema and collector
PVCs. Do not mix the old image with policy v2. Stop and investigate unexpected
provider selection, stale quota, failed contract tests or cost spikes.

## Non-goals

No session pinning, routing-specific concurrency admission, token reservations,
usage ledger, consumer profiles, budget management or settlement. LiteLLM's
native limits and external provider controls still apply. No mid-stream
continuation, automatic cluster mutation or unauthorised live inference.
