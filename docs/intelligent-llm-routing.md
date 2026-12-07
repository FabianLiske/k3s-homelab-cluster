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
