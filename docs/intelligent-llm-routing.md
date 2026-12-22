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
| `codex/gpt-astra` | `chatgpt/gpt-6.2-astra` |
| `codex/gpt-terra` | `chatgpt/gpt-6.1-terra` |
| `codex/gpt-luna` | `chatgpt/gpt-6-luna` |
| `openrouter/deepseek-flash` | `openrouter/deepseek/deepseek-v4.1-flash-1017` |
| `openrouter/glm` | `openrouter/z-ai/glm-5.3` |
| `openrouter/glm-flash` | `openrouter/z-ai/glm-5.3-flash` |
| `openrouter/solar-mini` | `openrouter/upstage/solar-mini-4-5` |
| `openrouter/jev` | `openrouter/typesafe/jev-1.14` |

Eight aliases target existing groups to keep a single deployment per
direct route and preserve IDs, concurrency and provider settings. The old
versioned names remain usable. Legacy `external/supervisor` still targets
direct Sol and must stay outside supervisor role grants. The stable Jev
group accepts both the old name and `agent/decision` through the Decision
API (`/v1/systemone` or `/v1/decisions`). Keep it out of chat smoke tests.

### Release checks

```sh
git diff --check
kubectl kustomize apps >/dev/null
python3 -B -m unittest discover -s tools/llm-routing
python3 -B -m unittest discover -s containers/litellm-routing -p 'test_*.py'
ROUTING_TEST_IMAGE=$(awk '/gateway@/{print $2}' apps/internal/llm/litellm/deployment.yaml) containers/litellm-routing/run-native-tests.sh
```

The local apps render contained 226 resources. Four routing unit tests and
two catalog/client tests passed. The native suite logged 96 passes with the pinned image,
a disposable database and mock upstreams. The direct groups and alias
map come from the manifest. The failure simulations use test role groups.

1. Recheck Flux revision, gateway readiness, catalog and grants before
   deployment. At baseline the live ConfigMap matched e7c8bff. Two keys
   explicitly listed versioned Jev and two allowed all proxy models.
   No dedicated agent-only key was evident. Verify supervisor identity
   and effective restrictions separately. A configured role default alone
   cannot enforce that boundary. Stop if privileges or revisions differ
   from the approved plan.
2. With explicit deployment approval and a safe restart window, release
   only the isolated alias changes via Flux. Check revision
   `stable-direct-aliases-v1`, readiness and the smoke catalog. Check old
   and stable names with application keys. Preserve existing grants and
   add only equivalent family grants where needed. Keep the supervisor
   limited to its agent roles. Obtain separate approval for ACL changes,
   client writes and any inference or provider cost.
3. Stop clients and privately back up their files and ACL mappings. Run
   `python3 tools/llm-routing/migrate_clients.py /private/new-directory`
   with a new directory outside the repository. Output may contain
   credentials. Review privately and install config.yaml in ~/.hermes,
   opencode.jsonc in ~/.config/opencode and model.json in
   ~/.local/state/opencode, preserving permissions. Recheck the picker,
   recent choices, favorites, variants and role defaults after restart.
   Check other profiles, saved sessions and any PVC separately. Retire
   legacy names only after all consumers and ACLs are verified.
4. On unexpected denial, provider, cost or readiness failure, quiesce
   clients and restore client files and grants first. Revert only the
   alias catalog and revision via approved GitOps to
   `minimal-quota-routing-v1`. Recheck readiness, old names and ACLs.
   Preserve auth state, storage, schema, policy and image.

### Separate upgrade candidates

The public OpenRouter endpoint listings on 2026-12-22 support a separate
review of these pins. No paid inference or pin change was performed.

- [DeepSeek Flash 1214](https://openrouter.ai/api/v1/models/deepseek/deepseek-v4.1-flash-1214/endpoints)
  would use `openrouter/deepseek/deepseek-v4.1-flash-1214`. Relace listed
  1,048,576 context and 943,718 output tokens with tools, tool choice and
  reasoning at USD 0.02/0.10 per million input/output tokens. Prices and
  limits vary by provider. Validate max reasoning effort, streaming and
  tool calls through the existing chat adapter under the USD 0.40/1.50 caps.
  The shared anchor also changes the paid coder fallback.
- [Jev 1.16](https://openrouter.ai/api/v1/models/typesafe/jev-1.16/endpoints)
  would use `openrouter/typesafe/jev-1.16`. TypeSafe lists 262,144 context
  and 235,929 maximum completion tokens, unchanged from 1.14. The endpoint
  quote was USD 0.021/0 per million input/output tokens with a 50% discount.
  Recheck prices, question limits, response schema and decision quality
  against representative fixtures before updating the shared Decision route.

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
