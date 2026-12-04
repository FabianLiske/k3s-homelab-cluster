# Intelligent LLM routing operations

The production implementation uses the existing LiteLLM service, OAuth inference PVC, virtual keys and PostgreSQL instance. The routing database `litellm_routing` has separate gateway and collector roles and is isolated from LiteLLM’s own database. The collector runs Codex App Server 0.173.0 with a separate OAuth session on `codex-quota-collector-auth`. It publishes sanitized quota snapshots and exposes Prometheus metrics on a private ClusterIP service.

## Model catalog

| Alias | Codex OAuth target | OpenRouter target | Five-hour usage | Weekly usage |
| --- | --- | --- | ---: | ---: |
| `agent/supervisor` | `chatgpt/gpt-6.2-sol` | `z-ai/glm-5.3` | 80% | 90% |
| `agent/coder` | `chatgpt/gpt-6.1-terra` | `deepseek/deepseek-v4.1-flash-1017` | 90% | 80% |
| `agent/worker` | `chatgpt/gpt-6-luna` | `z-ai/glm-5.3-flash` | 90% | 60% |
| `agent/lightweight` | `chatgpt/gpt-6-luna` | `upstage/solar-mini-4-5` | 90% | 40% |
| `agent/decision` | Static role | `typesafe/jev-1.14` | | |

The authenticated Codex endpoint completed requests for the exact upstream IDs `gpt-6.1-terra` and `gpt-6-luna`. They are also available for manual selection as `external/codex/gpt-6.1-terra` and `external/codex/gpt-6-luna`. Astra is available for explicit selection only. `external/supervisor` remains an explicit Sol synonym. The explicit `external/openrouter/*` names and `agent/decision` remain in the catalog.

## Admission and fallback

LiteLLM loads its model catalog directly from the [gateway ConfigMap](../apps/internal/llm/litellm/configmap.yaml). Each managed `external/...` alias has one deployment, and each dynamic `agent/...` group has a Codex and an OpenRouter deployment. Each alias can be granted independently to a LiteLLM virtual key. A grant on the agent alias permits the callback to choose either deployment in that group. [`policy.json`](../apps/internal/llm/litellm/routing/policy.json) holds quota thresholds, model eligibility and usage protection settings. Update the deployment's config revision when editing the gateway ConfigMap so the gateway reloads it. The PostgreSQL transaction selects and reserves one candidate, and the final LiteLLM hook checks the same permit on each invocation, including during protocol translation.

Both Codex windows must match the configured workspace and have a future reset time. Codex is eligible while the used percentage is below the role's threshold in each window. Reaching either window's threshold excludes Codex. Snapshots become stale after 180 seconds. After a reset, new Codex admissions wait for the next valid observation. Manual Codex aliases use the account limit of 100%, the same snapshot verification and the shared concurrency and rate controls. They never select OpenRouter. A transient Codex failure can cool the account down for subsequent requests. The gateway makes one upstream attempt per request. A started response is never replayed to the other provider.

The gateway can admit eight simultaneous Codex requests in total. The model limits are one for Sol, four for Terra, six for Luna, and one for manual Astra. Each model shares its limit across the direct alias and every agent role that uses that model. The Codex account admits up to 150 requests per rolling minute and 160 million token units per rolling hour. The same OAuth session and quota windows apply to all models. The gateway serializes token refresh on its existing OAuth state file and publishes the refreshed credentials atomically.

Workload profiles can override request and token limits on Codex admissions through `codex_limits`. Usage continues to be counted across both providers. OpenRouter admissions use the base profile, including its spend limits. The default Codex profile allows 24 million token units per minute and 160 million per hour and session, with 150 requests per minute, 3,600 per hour and 2,400 per session.

For Chat Completions and Responses, callable function tools and portable text history are supported. The gateway binds recognized run or session identifiers to the authenticated consumer. For ordinary text requests it prefers the last completed route for 30 minutes. A provider-specific continuation on a dynamic role uses the last completed route for the same consumer, session and role while its record remains in the routing database, which normally retains 14 days. The provider must still be eligible at the time of the request. Media is admitted only on a Codex route in the initial policy. `agent/decision`, embeddings and the local model use the existing paths.

## Protection settings

Existing native virtual-key budgets and ACLs remain in force. Before rollout, 61 of 67 key records had a native maximum budget and none had native RPM or TPM values. Routing adds a rolling hour and day, a minute rate limit and an optional session under the authenticated consumer. For an alias-bound key, the alias is the stable consumer identifier. For other keys the gateway uses authenticated user or key identity. The database stores HMACs of consumer and session identifiers. Establish dedicated named virtual keys when consumer attribution or a separate quota profile matters.

| Limit | Default |
| --- | ---: |
| Request body and max output | 2 MiB of metered input, 64,000 output tokens maximum, 16,384 default |
| Per-consumer requests | OpenRouter 240/minute and 3,600/hour. Codex 150/minute and 3,600/hour |
| Per-consumer token units | OpenRouter 16 million/minute and 200 million/hour. Codex 24 million/minute and 160 million/hour |
| Per-consumer OpenRouter reservation | USD 8 per rolling day |
| Per-session counts inside a consumer | OpenRouter 160 million token units, 2,400 requests and USD 6 per rolling day. Codex 160 million token units and 2,400 requests per rolling day |
| All managed OpenRouter routes | USD 15 per rolling day |
| Codex account | 8 in flight, 150 requests/minute, 160 million token units/hour |
| Warning | 75% of each applicable consumer or session limit |

Before dispatch, token limits reserve estimated input tokens: UTF-8 bytes for replayable input and tool schemas plus 4,096 bytes of adapter overhead, divided by four and rounded up, plus the requested output token cap. Once the provider reports a token total, the minute, hour, session and Codex account limits use that total. Upstream 401, 403 and 429 failures settle tokens and cost to zero; 5xx failures and timeouts retain the reservation when usage is unavailable. The reservation otherwise applies while token usage is unavailable. Dollar caps are the primary runaway-spend guard. The gateway reserves OpenRouter spend at the configured maximum prices before dispatch. The session, consumer and global cost limits use the reported charge once it is recorded and keep the reservation when a charge is unavailable. The same price ceilings are passed to OpenRouter’s provider selection. The LLM dashboard charts the provider-reported cost of settled managed OpenRouter requests by route. The ledger can retain a conservative reservation and a Codex slot after an interrupted or ambiguous request. Adjust the defaults based on working sessions and actual spend. To grant a workload extra headroom, add a named profile assigned to its native key alias in `consumer_profiles`. Global ceilings and account concurrency continue to apply. A `policy.json` edit rolls the gateway via a generated ConfigMap name. Never commit key values or OAuth state with the policy.

## Health and troubleshooting

The existing Grafana **LLM** dashboard shows quota windows, time until reset, collector freshness, route and reason, usage, spend, warnings and rejections. Consumer and session IDs are excluded from Prometheus labels. LiteLLM's native spend logs record the requested group, actual model and provider, token counts, and OpenRouter charge. The managed-route Grafana panels use the routing callback's provider-reported cost. Some canceled streams lack authoritative provider usage. Use OpenRouter's Activity view to reconcile those calls.

```bash
kubectl -n svc-llm get deploy litellm codex-quota-collector
kubectl -n svc-llm logs deploy/codex-quota-collector --tail=50
kubectl -n svc-llm logs deploy/litellm --tail=100
kubectl -n svc-llm exec deploy/codex-quota-collector -- python /opt/llm-routing/collector.py once
```

A collector TCP health probe checks that the process is serving metrics. Check `codex_quota_collector_healthy` and `time() - codex_quota_observed_timestamp_seconds` for source and publication health. `quota_binding` indicates a credential or workspace mismatch. `quota_stale` and `quota_unavailable` permit covered text roles to select OpenRouter before dispatch. `continuation_session_required` and `continuation_provider_unavailable` reject provider-owned continuation that has no safe route. `policy_state_unavailable` stops managed inference when PostgreSQL admission cannot be recorded. Check the `llm-routing-bootstrap-v1` Job and PostgreSQL health. Use named reason labels to distinguish these cases from native virtual-key restrictions or provider errors.

For aggregate operator inspection, use the PostgreSQL pod under existing cluster access controls.

```bash
kubectl -n svc-llm exec deploy/litellm-postgresql -- psql -X -U litellm -d litellm_routing -c \
  'SELECT role, provider, count(*), sum(actual_tokens), sum(actual_microusd) FROM llm_routing.attempt WHERE admitted_at > now() - interval '\''1 hour'\'' GROUP BY role, provider ORDER BY role, provider;'
```

## Collector OAuth maintenance

The collector periodically attempts credential refresh and keeps its files on a single-writer PVC. For reauthentication against the configured workspace, start the App Server device flow inside the collector pod. The login command briefly takes the collector state lock and verifies the account binding. If a scheduled poll holds the lock, retry after that poll ends.

```bash
kubectl -n svc-llm exec -it deploy/codex-quota-collector -- python /opt/llm-routing/collector.py login
```

Open the printed OpenAI device URL, enter the device code and sign in to the intended workspace. Confirm a fresh observation in Grafana. Inference credentials use the separate [LiteLLM OAuth runbook](../apps/internal/llm/litellm/README.md).

An already authorized independent App Server session can initialize an empty collector PVC with `collector.py import-session` through `kubectl exec -i` and stdin. The source must have come from the isolated collector, with its local poller stopped. After the import the Kubernetes copy owns refresh. Never send the auth file to Git, a container build, or a terminal stream visible to others.

## Deployment and rollback

The first production deployment on December 3, 2026 used separate collector and gateway GitOps stages. The collector stage reached healthy Flux status at `5c8deab`. The supervisor pilot activated at `ba94bdb` after the collector had written a fresh account-bound observation. Flux enabled the remaining role policies at `0ab1fbf` after the live supervisor fallback and post-reset return to Codex passed. The source and image digests are recorded in the Flux-managed deployments.

GitHub Actions publishes gateway and collector images from the routing source. Pin each published digest in Kubernetes before activating it. Build the apps and monitoring Kustomizations and run the [native isolated test](../containers/litellm-routing/run-native-tests.sh) on the candidate gateway image. Roll out the additive PostgreSQL job, collector and scrape target first. Wait for the database job to finish and the collector to publish fresh state before switching the gateway. Enable Codex selection for `agent/supervisor` first. Use an isolated synthetic quota fixture or a short reviewed threshold change for fallback checks.

Run the [smoke check](../tools/llm-routing/smoke.py) from the repository root before and after the gateway rollout. The default checks gateway health, model discovery and MCP tool discovery. The `--routed` form also checks Astra discovery and the freshness and account binding of the stored quota snapshot.

```bash
kubectl -n svc-llm exec -i deploy/litellm -c litellm -- python - \
  < tools/llm-routing/smoke.py
kubectl -n svc-llm exec -i deploy/litellm -c litellm -- python - --routed \
  < tools/llm-routing/smoke.py
```

To verify a selected route end to end, add `--model agent/supervisor --provider codex --tool` to the routed invocation. The script makes one capped streaming request with a short-lived virtual key, checks the requested function call and verifies the selected provider in the admission ledger. Use an explicit model alias to verify manual selection. An OpenRouter inference check incurs provider usage.

For a policy regression, first disable the affected role’s Codex selection in `policy.json` and reconcile Flux apps. For a gateway regression, revert the gateway integration and activation commits on `main`, preserve the collector and database objects and reconcile Flux apps. The preceding gateway image can run against the original config, service, inference PVC and virtual keys. PostgreSQL routing data remains available for diagnosis after the revert. A rollback to the original gateway also restores its original routing behavior and relies on its native budget controls. Keep the collector PVC and SQL schema through rollback. After restoring PostgreSQL from backup, verify current reservations and the provider spend window before re-enabling managed routing.
