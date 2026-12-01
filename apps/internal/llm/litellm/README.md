# LiteLLM

LiteLLM exposes the OpenAI-compatible gateway at
`https://llm.liske.cc` with explicit names for local and external models:

| Public model name | Backend model | Service |
| --- | --- | --- |
| `local/qwen-3.8-27b` | `Qwen/Qwen3.8-27B-FP8` | vLLM on `wk-5` |
| `local/qwen-3-embedding-0.6b` | `Qwen/Qwen3-Embedding-0.6B` | CPU Text Embeddings Inference on `wk-5` |
| `external/openrouter/jev-1.14` | `typesafe/jev-1.14` | OpenRouter Decisions API |
| `external/codex/gpt-6.2-sol` | `chatgpt/gpt-6.2-sol` | Codex Responses API, dedicated team |
| `external/supervisor` | `external/codex/gpt-6.2-sol` | Native LiteLLM alias, same Codex deployment and team |
| `external/openrouter/deepseek-v4.1-flash-1017` | `openrouter/deepseek/deepseek-v4.1-flash-1017` | OpenRouter Chat Completions, same team |

The gateway uses `ghcr.io/berriai/litellm:v1.111.0`. See the
[release notes](https://github.com/BerriAI/litellm/releases/tag/v1.111.0).

The Qwen chat route defaults to `presence_penalty: 0.5`. Clients can override
this per request. This default is applied by LiteLLM; direct requests to vLLM
bypass it. Other sampling parameters retain the backend defaults.

Use `local/<model-family-and-version>-<size>` for future local models, with
`embedding` in the name for embedding models. The old public aliases
`local-chat` and `local-embedding` were retired on 2026-11-04. Clients and
model-restricted virtual keys must use the new public names; the API endpoint
stays the same. Upstream served-model IDs are independent of these public names.

For LiteLLM cost tracking, `local/qwen-3.8-27b` still carries the cloud-equivalent
reference price from FP8 Qwen3.6-27B (USD 0.30 per million input tokens, USD
3.20 per million output tokens, checked 2026-09-04) as a placeholder — no
confirmed SiliconFlow listing for Qwen3.8-27B was available yet at update time.
Re-check and update once real pricing shows up; the requests themselves continue
to run exclusively on the local vLLM backend.

## Master key

Replace the placeholder in `litellm-secret.yaml` before deployment. The value
must start with `sk-`. Generate a suitable key with:

```bash
printf 'sk-%s\n' "$(openssl rand -hex 32)"
```

An example manifest is available in `litellm-secret.example.yaml`. It is not
included by Kustomize and is never deployed.

To encrypt the real secret with the repository's SOPS configuration:

```bash
sops --encrypt --in-place apps/internal/llm/litellm/litellm-secret.yaml
```

## OpenRouter decisions (Jev)

Before deploying this change, add `OPENROUTER_API_KEY` under `stringData` in
the existing encrypted `litellm-secret.yaml`. Preserve `LITELLM_MASTER_KEY`.
Open the secret in SOPS so it is encrypted again when saved:

```bash
sops apps/internal/llm/litellm/litellm-secret.yaml
```

The example manifest documents the required field. The deployment requires
this secret field before its new pod can start.

The deployment injects the key as `OPENROUTER_API_KEY`; `configmap.yaml`
references it through `os.environ/OPENROUTER_API_KEY`. Clients authenticate
with their LiteLLM virtual key and request `external/openrouter/jev-1.14`. Add that alias
to any model-restricted virtual keys that should be allowed to use Jev.

Jev returns structured decisions and probabilities. Use `/v1/systemone` for
TypeSafe's `state`/`questions` format or `/v1/decisions` for OpenAI's Decisions
format. `/v1/chat/completions` cannot serve this model, so selecting it in an
ordinary chat client is insufficient. LiteLLM forwards requests to OpenRouter's
`/api/alpha/decisions` endpoint. The decision routes require LiteLLM v1.104.2
or later; v1.104.3 adds OpenRouter's reported `usage.cost` to cost tracking.
See [LiteLLM's OpenRouter decision integration](https://docs.litellm.ai/docs/providers/openrouter#decisions-jev).

After deployment, test with a LiteLLM key allowed to use `external/openrouter/jev-1.14`:

```bash
curl --fail-with-body -sS https://llm.liske.cc/v1/systemone \
  -H "Authorization: Bearer ${LITELLM_API_KEY}" \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "external/openrouter/jev-1.14",
    "state": "The database is reachable and all service health checks passed.",
    "questions": {
      "healthy": {
        "type": "noul",
        "instructions": "Is the service healthy according to the supplied state?"
      }
    }
  }' | jq
```

The response contains an `answers.healthy.noul` probability. Local chat and
embedding routes keep their existing backends; no fallback to OpenRouter is
configured. Additional OpenRouter models can reuse the same secret through
explicit entries in `model_list`.

## Internal gateway and MCP access

Consumers use LiteLLM's ClusterIP service inside the cluster, or
`https://llm.liske.cc` through the internal ingress at `172.26.20.151`.
The ingress accepts the routed LANs (`172.26.0.0/16`) and cluster pod network
(`10.42.0.0/16`). API-key authentication and MCP key/team permissions still
apply. New VPN or LAN source networks need an explicit update to the ingress
allowlist and, for MCP access, `mcp_internal_ip_ranges`.

MCP server IDs are pinned to the values generated by LiteLLM before the
v1.108.3 upgrade. That version honors the explicit `server_id` in the config;
the previous v1.98.0 generated IDs from the server parameters instead. Keeping
the original IDs preserves existing virtual-key permissions. The
`pricecheck` entry was assigned its ID at creation time, so it has no
legacy value to preserve:

| MCP server | Pinned server ID |
| --- | --- |
| `trilium` | `3443536f864b3d65b442c264ce89fdb1` |
| `unifi` | `3181b9c1beb0e557065efba1b66fa71e` |
| `pricecheck` | `50b034efbad7bffc47c2aec18ef26397` |

Keep these IDs stable when changing server URLs, authentication settings or
LiteLLM versions. Clients continue to use `/mcp/trilium`, `/mcp/unifi` and
`/mcp/pricecheck`.
When changing `configmap.yaml`, also bump the deployment's
`llm.rohrbom.be/config-revision` annotation so the pod restarts and loads it.

All three MCP servers explicitly set `available_on_public_internet: false`.
LiteLLM considers the above LAN/pod networks and loopback internal. It trusts
forwarded client IPs only from the edge node's pod network (`10.42.10.0/24`),
where `ingress-20` runs. That ingress overwrites `X-Forwarded-For` with its
actual peer address; `mcp_xff_num_trusted_hops: 1` selects the rightmost entry.
`trusted_proxy_ranges` configures the same proxy boundary for Admin UI sign-in
rate limiting. If ingress scheduling or header handling changes, review these
ranges and the hop count together. Do not expand proxy trust to all pod/private
networks. `PROXY_BASE_URL` declares the canonical HTTPS origin for generated
URLs and secure-cookie detection, including for clients using the ClusterIP.

The MCP backends keep their respective access controls and existing
ingress NetworkPolicies. UniFi MCP and Trilium keep their bearer-token
authentication. UniFi MCP permits only LiteLLM pods in `svc-llm`. The
pricecheck MCP has no token authentication; its only protection is the
ClusterIP-only service and a network policy that permits only LiteLLM
pods in `svc-llm`. Trilium permits LiteLLM plus the public ingress for
its web UI; Kubernetes network rules cannot distinguish HTTP paths on
their shared port. The public Trilium ingress therefore returns 404 for
`/mcp`, case variants, trailing slashes and subpaths using NGINX's
normalized URI. LiteLLM reaches `/mcp` directly through the in-cluster
Trilium service.

After applying changes, check that LAN clients can still use LiteLLM
and all three MCPs with their existing keys, and requests without a
key return 401. Verify
that the public Trilium UI loads while `/mcp`, `/mcp/`, `/MCP` and
`/mcp/anything` all return 404. Forwarding headers supplied by a caller must
not allow a public client IP to be classified as internal.

## PostgreSQL

LiteLLM uses PostgreSQL for its admin UI, virtual keys and persistent usage
data. Replace the placeholder in `litellm-database-secret.yaml` with a URL-safe
password:

```bash
openssl rand -hex 32
```

Then encrypt it:

```bash
sops --encrypt --in-place apps/internal/llm/litellm/litellm-database-secret.yaml
```

The database uses a 5 GiB Longhorn volume with hourly and daily backups. It is
only exposed inside the cluster.

## API test

```bash
curl -s https://llm.liske.cc/v1/models \
  -H 'Authorization: Bearer <LITELLM_MASTER_KEY>' | jq
```

```bash
curl -s https://llm.liske.cc/v1/chat/completions \
  -H 'Authorization: Bearer <LITELLM_MASTER_KEY>' \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "local/qwen-3.8-27b",
    "messages": [{"role": "user", "content": "Antworte nur mit: LiteLLM läuft"}],
    "max_tokens": 64
  }' | jq
```

Test the embedding route and verify Qwen's 1024-dimensional output:

```bash
curl -s https://llm.liske.cc/v1/embeddings \
  -H 'Authorization: Bearer <LITELLM_MASTER_KEY>' \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "local/qwen-3-embedding-0.6b",
    "input": "LiteLLM routet dieses Embedding lokal."
  }' | jq '.data[0].embedding | length'
```

Virtual keys for clients that use both chat and embeddings must allow
`local/qwen-3.8-27b` and `local/qwen-3-embedding-0.6b`. Replace the old names
in existing model allowlists through LiteLLM's key management API or admin UI;
the virtual key itself does not need to be rotated.

## ChatGPT subscription via Codex OAuth

`external/codex/gpt-6.2-sol` uses `chatgpt/gpt-6.2-sol` via `/v1/responses`.
GPT-6.2 Sol is listed for Codex by OpenAI and is in the installed 1.111.0
LiteLLM model registry. Confirm entitlement and quota with the intended Plus
account after authorization. [OpenAI model selection](https://developers.openai.com/api/docs/guides/model-selection)

The team-scoped route uses team ID `725cde18-e062-42ab-a2f7-f69c4e44b5c3`.
Create this dedicated team after deployment and before issuing its first key.
Keep existing keys and teams outside this team. Proxy administrators can reach
team deployments under LiteLLM's admin rules. These shell examples use Bash and
assume `LITELLM_MASTER_KEY` and later `CODEX_SUPERVISOR_KEY` are already set
through your password manager or a silent prompt. Keep shell tracing off.

```bash
curl -fsS https://llm.liske.cc/team/new \
  -H @<(printf 'Authorization: Bearer %s\n' "$LITELLM_MASTER_KEY") \
  -H 'Content-Type: application/json' \
  --data '{"team_id":"725cde18-e062-42ab-a2f7-f69c4e44b5c3","team_alias":"codex-supervisor","models":["external/codex/gpt-6.2-sol","external/openrouter/deepseek-v4.1-flash-1017"]}' \
  | jq -e '{team_id, models}'
```

If the team already exists, confirm its ID and set the canonical model names on its
model list in the Admin UI. Create a dedicated AI API virtual key in that
team with the explicit alias or aliases its client needs. An existing
Codex-only key requires an explicit DeepSeek grant before it can call that
route. Grant the canonical Codex model to use `external/supervisor`. Both
names share the same deployment, auth file and parallel request limit.
Set the key's RPM and TPM limits as needed.
Before bootstrapping OAuth, run the Responses request below with an existing
non-admin key, including a key with broad model access if one exists. Expect
a model access or model routing rejection. An upstream OAuth error means the
request reached the provider and the isolation check failed.

### Initial authorization and reauthentication

After Flux applies the manifests, wait for the deployment. Enable device-code
authorization in the intended ChatGPT account's security settings. For
reauthentication, pause Codex consumers and let in-flight requests finish
before running the same command. Run one bootstrap session at a time.

```bash
kubectl -n svc-llm rollout status deployment/litellm --timeout=5m
kubectl -n svc-llm exec -it deployment/litellm -c litellm -- sh -ec '
  umask 077
  exec python -c "
import json
import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from litellm.llms.chatgpt.authenticator import Authenticator

logging.disable(logging.CRITICAL)
target = Path(os.environ[\"CHATGPT_TOKEN_DIR\"]) / \"auth.json\"
try:
    with TemporaryDirectory(prefix=\"device-login-\", dir=target.parent) as tmp:
        pending = Path(tmp) / \"auth.json\"
        Authenticator(auth_file=str(pending)).get_access_token()
        with pending.open() as handle:
            state = json.load(handle)
        if not all(state.get(key) for key in (\"access_token\", \"refresh_token\", \"id_token\")):
            raise ValueError
        pending.chmod(0o600)
        pending.replace(target)
except Exception:
    raise SystemExit(\"Device authorization or auth-state save failed.\") from None
print(\"ChatGPT OAuth state saved.\")
"
'
```

Open the verification URL printed in your terminal, sign in with the intended
account and enter the displayed device code. Keep the code private. The Python
process runs synchronously on its own main thread inside the existing
container. It stages the new state on the same PVC and replaces the previous
file only after successful authorization and validation. The return value from
`get_access_token()` is discarded. The proxy reads the file on the next
request, so reauthentication requires no gateway restart.

The gateway uses `/var/lib/litellm/chatgpt/auth.json`. Its private directory is
owned by UID/GID `65532:65532` with mode `0700`. The process starts with umask
`0077`, and the init container repairs the mode of an existing file to
`0600`. The separate `litellm-chatgpt-auth` claim has no recurring backup
labels. The regular Longhorn backup jobs use explicit volume assignment and
have no default group. If the PVC is lost, repeat device authorization.

LiteLLM 1.111.0 refreshes on demand starting 60 seconds before expiry. Its
authenticator reads and directly overwrites the JSON without a file lock or
atomic replacement. A single replica and `Recreate` avoid overlap during
Deployment rollouts, and the route sets `max_parallel_requests: 1` and
`num_retries: 0` to limit overlapping routed attempts per proxy process.
This limiter covers router attempts, so other processes, direct calls to the
authenticator and out-of-band provider access can still race. Keep the PVC
dedicated to this gateway and quiesce consumers during reauthentication.
Treat a missing, invalid or rejected state as a signal to reauthenticate.

### Responses smoke tests

These tests use the dedicated virtual key. The first request checks the
non-streamed Responses path with a reasoning parameter. The second checks SSE
text deltas and a completion event. The tool test requires the model to emit a
structured function call.

```bash
codex_responses() {
  curl -fsS -N https://llm.liske.cc/v1/responses \
    -H @<(printf 'Authorization: Bearer %s\n' "$CODEX_SUPERVISOR_KEY") \
    -H 'Content-Type: application/json' --data-binary @-
}

codex_responses <<'JSON' | jq -e '.output[] | select(.type == "message") | .content[] | select(.type == "output_text") | .text'
{"model":"external/supervisor","input":[{"role":"user","content":"Reply with OK."}],"reasoning":{"effort":"medium"}}
JSON

codex_responses <<'JSON' | grep -E '^event: response\.(output_text\.delta|completed)$'
{"model":"external/codex/gpt-6.2-sol","input":[{"role":"user","content":"Count from one to five."}],"stream":true}
JSON

codex_responses <<'JSON' | jq -e '.output[] | select(.type == "function_call" and .name == "lookup_status") | {name,call_id,arguments}'
{"model":"external/codex/gpt-6.2-sol","input":[{"role":"user","content":"Call lookup_status with service gateway."}],"tools":[{"type":"function","name":"lookup_status","description":"Look up a service status","parameters":{"type":"object","properties":{"service":{"type":"string"}},"required":["service"],"additionalProperties":false},"strict":true}],"tool_choice":{"type":"function","name":"lookup_status"}}
JSON
```

Verify both named SSE event types are present. Check the first response
completes successfully with `reasoning.effort: medium`. The provider may omit
reasoning details. For functional tool integration, the client executes the
function and can send back a `function_call_output` referencing the returned
`call_id`, with the prior input and output items in context. The Codex adapter
sets upstream `store: false`, so use explicit context for that follow-up.

### Persistence check after a pod restart

Run the following during a maintenance window. It restarts the single-replica
gateway, including its other routes. Compare pod UIDs and PVC binding before
and after. Check metadata only, then repeat the Responses test without
running device authorization again.

```bash
show_codex_state() {
  kubectl -n svc-llm get deployment/litellm -o name
  kubectl -n svc-llm get pods -l app.kubernetes.io/name=litellm,app.kubernetes.io/component=gateway \
    -o custom-columns=NAME:.metadata.name,UID:.metadata.uid
  kubectl -n svc-llm get pvc litellm-chatgpt-auth \
    -o custom-columns=CLAIM:.metadata.name,VOLUME:.spec.volumeName,STATUS:.status.phase
  kubectl -n svc-llm exec deployment/litellm -c litellm -- sh -ec '
    test -s "$CHATGPT_TOKEN_DIR/auth.json"
    stat -c "%a %u:%g %n" "$CHATGPT_TOKEN_DIR" "$CHATGPT_TOKEN_DIR/auth.json"
  '
}
show_codex_state
kubectl -n svc-llm rollout restart deployment/litellm
kubectl -n svc-llm rollout status deployment/litellm --timeout=5m
show_codex_state
```

Expect a new pod UID, the same bound volume and modes `700` and `600`
with `65532:65532` in both checks. To verify refresh independently from
ordinary reuse, repeat a single request after the access token naturally
expires and compare the file modification time with `stat -c "%y"`.

## DeepSeek supervisor via OpenRouter

`external/openrouter/deepseek-v4.1-flash-1017` uses `/v1/chat/completions` and the existing
`OPENROUTER_API_KEY` from `litellm-secrets`. It uses the Codex supervisor team
ID and has its own explicit model grant. The public OpenRouter endpoint API
confirmed the model ID and listed 56 active endpoints advertising reasoning,
reasoning effort, tools and tool choice out of 57 entries on 2026-12-01.
Endpoint availability and capability declarations can change.
[OpenRouter endpoint API](https://openrouter.ai/api/v1/models/deepseek/deepseek-v4.1-flash-1017/endpoints)

The deployment sends `extra_body.reasoning.effort: max` directly to
OpenRouter. LiteLLM 1.111.0 rewrites its generic `reasoning_effort: max`
to `xhigh`, which DeepSeek's native API maps to `high`. Change the
deployment's `extra_body.reasoning.effort` to configure the default. The
catalog advertises parameter names. The effective effort mapping still
depends on the OpenRouter backend.
[OpenRouter reasoning](https://openrouter.ai/docs/guides/best-practices/reasoning-tokens)
· [DeepSeek effort levels](https://api-docs.deepseek.com/guides/thinking_mode/)

OpenRouter tries cheaper providers first with `provider.sort: price`.
`require_parameters: true` filters for the parameters in each request,
including tools and tool choice when provided. `allow_fallbacks: true`
allows another eligible provider for the same model. To enforce a rate
ceiling, add `max_price` inside this model's existing
`litellm_params.extra_body.provider` block. For example, the following limits
rates to USD 0.15 per million prompt tokens and USD 0.60 per million
completion tokens. The deployed configuration leaves the ceiling unset.
An overly low ceiling can leave zero eligible providers. A rate ceiling
does not bound total spend.
[OpenRouter provider routing](https://openrouter.ai/docs/guides/routing/provider-selection#max-price)

```yaml
max_price:
  prompt: 0.15
  completion: 0.60
```

### DeepSeek smoke tests

These are billable inference requests. Run them after rollout with a
supervisor virtual key explicitly authorized for DeepSeek in
`DEEPSEEK_SUPERVISOR_KEY`. Before the inference tests, use `GET /v1/models`
with that key and with an existing non-admin key outside the team. Check
that the alias is visible only to the authorized key. Confirm the
selected upstream and usage in OpenRouter Activity after inference.

```bash
deepseek_chat() {
  curl -fsS -N https://llm.liske.cc/v1/chat/completions \
    -H @<(printf 'Authorization: Bearer %s\n' "$DEEPSEEK_SUPERVISOR_KEY") \
    -H 'Content-Type: application/json' --data-binary @-
}

deepseek_chat <<'JSON' | jq -e '{text: .choices[0].message.content, finish: .choices[0].finish_reason, reasoning_tokens: .usage.completion_tokens_details.reasoning_tokens} | select(.finish == "stop" and (.text | length > 0))'
{"model":"external/openrouter/deepseek-v4.1-flash-1017","messages":[{"role":"user","content":"Calculate 17 times 19. Return the number."}],"max_tokens":1024}
JSON

deepseek_chat <<'JSON' | awk '/^data: \{/ { frames++ } /^data: \[DONE\]\r?$/ { done = 1 } END { exit !(frames && done) }'
{"model":"external/openrouter/deepseek-v4.1-flash-1017","messages":[{"role":"user","content":"Count from one to five."}],"stream":true,"max_tokens":1024}
JSON

deepseek_chat <<'JSON' | jq -e '.choices[0].message.tool_calls[] | select(.function.name == "lookup_status") | {name: .function.name, arguments: (.function.arguments | fromjson)}'
{"model":"external/openrouter/deepseek-v4.1-flash-1017","messages":[{"role":"user","content":"Call lookup_status for gateway."}],"tools":[{"type":"function","function":{"name":"lookup_status","description":"Look up a service status","parameters":{"type":"object","properties":{"service":{"type":"string"}},"required":["service"],"additionalProperties":false}}}],"tool_choice":{"type":"function","function":{"name":"lookup_status"}},"max_tokens":1024}
JSON
```

Reasoning token counts are optional provider telemetry. A successful response
alone cannot verify which native effort the backend used. For the tool test,
expect `lookup_status` with `service: gateway`.

### Optional future fallback from Codex to DeepSeek

The two aliases are currently selected explicitly by the client. A future
server-side fallback can use the dedicated team's Router Settings
`fallbacks` mapping from `external/codex/gpt-6.2-sol` to
`external/openrouter/deepseek-v4.1-flash-1017`. Give the calling key access to both and
first verify the same API operation works on both routes, including
reasoning and tool payloads. In particular, test the Responses path to
DeepSeek before applying a router fallback for a Responses client. If the
client uses each route's documented API, implement the switch client-side:
retry only selected transient failures before any streamed output or tool
execution, convert the Responses input and tool definitions to Chat
Completions, and send the new request to the DeepSeek alias. Test with a
simulated Codex failure before enabling automatic switching.
[LiteLLM team router settings](https://docs.litellm.ai/docs/proxy/keys_teams_router_settings)
