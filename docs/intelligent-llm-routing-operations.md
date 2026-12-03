# Intelligent LLM routing operations

The production implementation uses the existing LiteLLM service, OAuth inference PVC, virtual keys and PostgreSQL instance. The routing database `litellm_routing` has separate gateway and collector roles and is isolated from LiteLLM’s own database. The collector runs Codex App Server 0.173.0 with a separate OAuth session on `codex-quota-collector-auth`. It publishes sanitized quota snapshots and exposes Prometheus metrics on a private ClusterIP service.

## Model catalog

| Alias | Codex OAuth target | OpenRouter target | Threshold in either quota window |
| --- | --- | --- | ---: |
| `agent/supervisor` | `chatgpt/gpt-6.2-sol` | `z-ai/glm-5.3` | 90% |
| `agent/coder` | `chatgpt/gpt-6.2-terra` unavailable in the verified account catalog | `deepseek/deepseek-v4.1-flash-1017` | 80% |
| `agent/worker` | `chatgpt/gpt-6.2-luna` unavailable in the verified account catalog | `z-ai/glm-5.3-flash` | 60% |
| `agent/lightweight` | `chatgpt/gpt-6.2-luna` unavailable in the verified account catalog | `upstage/solar-mini-4-5` | 40% |
| `agent/decision` | Static role | `typesafe/jev-1.14` | |

The authenticated App Server model list on 2026-12-03 offered `gpt-6.2-sol`, `gpt-6.2-astra`, `gpt-6.1-terra` and `gpt-6-luna`, among other slugs. Both GPT-6.2 entries advertised text and image inputs. The exact requested Terra and Luna entries were absent with hidden entries included. Their requested aliases are declared unavailable in policy and are omitted from model discovery. GPT-6.1 Terra and GPT-6 Luna require a separate mapping decision. Astra is available for explicit selection only. `external/supervisor` remains an explicit Sol synonym. The explicit `external/openrouter/*` names and `agent/decision` remain in the catalog.

## Admission and fallback

The gateway reads [`policy.json`](../apps/internal/llm/litellm/routing/policy.json) and generates the LiteLLM catalog from the existing config at startup. Native virtual-key model and MCP permissions continue to apply. Functional aliases retain their native paid group mapping for existing key ACLs. The callback admits the configured Codex deployment only for the matching functional alias. The explicit paid alias continues to admit its paid deployment exclusively. The PostgreSQL transaction selects and reserves one candidate, and the final LiteLLM hook checks the same permit on each invocation, including during protocol translation.

Both the 300-minute and 10,080-minute Codex windows must match the configured workspace, be under the role threshold and have a future reset time. Snapshots become stale after 180 seconds. After a reset, new Codex admissions wait for the next valid observation. Manual Codex aliases use the account limit of 100%, the same snapshot verification and the shared concurrency and rate controls. They never select OpenRouter. A transient Codex failure can cool the account down for subsequent requests. The gateway makes one upstream attempt per request. A started response is never replayed to the other provider.

For Chat Completions and Responses, callable function tools and portable text history are supported. The gateway binds recognized run or session identifiers to the authenticated consumer and uses the last completed route for 30 minutes. Stable IDs are optional for ordinary text requests. Provider-specific continuation on a dynamic role requires a recent session pin and a still-eligible provider. If that provider loses quota or capacity, the request fails rather than transferring opaque state. Media is admitted only on a Codex route in the initial policy. Use explicit aliases for provider-specific behavior that the gateway can safely meter. `agent/decision`, embeddings and the local model use the existing paths.

## Protection settings

Existing native virtual-key budgets and ACLs remain in force. Before rollout, 61 of 67 key records had a native maximum budget and none had native RPM or TPM values. Routing adds a rolling hour and day, a minute rate limit and an optional session under the authenticated consumer. For an alias-bound key, the alias is the stable consumer identifier. For other keys the gateway uses authenticated user or key identity. The database stores HMACs of consumer and session identifiers. Establish dedicated named virtual keys when consumer attribution or a separate quota profile matters.

| Limit | Initial default |
| --- | ---: |
| Request body and max output | 2 MiB of metered input, 64,000 output tokens maximum, 16,384 default |
| Per-consumer requests | 90/minute and 1,200/hour |
| Per-consumer token units | 8 million/minute and 50 million/hour |
| Per-consumer OpenRouter reservation | USD 8 per rolling day |
| Per-session counts inside a consumer | 35 million token units, 600 requests, USD 4 per rolling day |
| All managed OpenRouter routes | USD 15 per rolling day |
| Codex account | 1 in flight, 35 requests/minute, 42 million token units/hour |
| Warning | 75% of each applicable consumer or session limit |

Token units reserve UTF-8 bytes for replayable input and tool schemas, 4,096 units for adapter overhead and the requested output cap. Larger reported usage also counts toward the limits. This deliberately conservative meter is distinct from provider token counts. Payable reservations use the configured maximum prompt and completion prices and are retained for the rolling window even when observed cost is lower. The same per-token ceilings are passed to OpenRouter’s provider selection. The LLM dashboard charts the provider-reported cost of settled managed OpenRouter requests by route. The existing LiteLLM spend panels remain available. The ledger can retain a conservative reservation and a Codex slot after an interrupted or ambiguous request. Adjust the defaults based on working sessions and actual spend. To grant a workload extra headroom, add a named profile assigned to its native key alias in `consumer_profiles`. Global ceilings and account concurrency continue to apply. A `policy.json` edit rolls the gateway via a generated ConfigMap name. Never commit key values or OAuth state with the policy.

## Health and troubleshooting

The existing Grafana **LLM** dashboard shows both quota windows, time until reset, collector freshness, accepted routes, OpenRouter selection causes, recorded usage and spend, and warning and rejection rates. Consumer and session IDs are excluded from Prometheus labels. Native LiteLLM metrics and spend logs are still available. The managed-route cost panels use the routing callback’s provider-reported cost because the native spend series did not reflect the live Responses smoke requests. Some canceled streams lack authoritative provider Usage. Treat those spend panels as incomplete and use OpenRouter’s Activity view for reconciliation.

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
