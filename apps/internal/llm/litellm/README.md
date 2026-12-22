# LiteLLM

Ausführliche Doku (Architektur, Hintergrund): Trilium `Projects → Kubernetes Cluster → AI-Infrastruktur`.

LiteLLM exposes the OpenAI-compatible gateway at `https://llm.liske.cc` with
explicit names for local and external models. `configmap.yaml` is the
authoritative source for models (`model_list`), aliases and MCP servers
(`mcp_servers`). Naming convention for future local models:
`local/<model-family-and-version>-<size>`, with `embedding` in the name for
embedding models. The gateway uses the LiteLLM image pinned in
`deployment.yaml`; check the tag there for the currently deployed release.

## Managed routing

The prepared quota router prefers Codex for `agent/supervisor`, `agent/coder`,
`agent/worker` and `agent/lightweight`, with an ordered OpenRouter fallback.
`agent/decision` remains a direct OpenRouter alias. Direct `external/*` and
`local/*` models remain unchanged. See [routing design and operations](../../../../docs/intelligent-llm-routing.md)
for quotas, fail-safe behavior, validation and the two-step rollout.

## Master key

The master key lies in `litellm-secret.yaml` (SOPS-encrypted, under
`stringData`, value must start with `sk-`). Example manifest:
`litellm-secret.example.yaml` (not included by Kustomize, never deployed).
Generate a value with:

```bash
printf 'sk-%s\n' "$(openssl rand -hex 32)"
```

Read or edit the secret with `sops apps/internal/llm/litellm/litellm-secret.yaml`;
encrypt a new file in place with `sops --encrypt --in-place` on the same path.

## OpenRouter-Modelle hinzufügen

Alle OpenRouter-Modelle teilen sich den API-Key aus `litellm-secret.yaml`
(`OPENROUTER_API_KEY`): das Deployment injiziert ihn, und `configmap.yaml`
referenziert ihn über `os.environ/OPENROUTER_API_KEY`.

Ein neues OpenRouter-Modell braucht einen `model_list`-Eintrag in
`configmap.yaml`:

```yaml
- model_name: external/openrouter/<oeffentlicher-name>
  litellm_params:
    model: openrouter/<anbieter>/<modell-id>
    api_key: os.environ/OPENROUTER_API_KEY
```

Konventionen:

* Öffentlicher Name: `external/openrouter/<name>`, damit Clients an der
  Präfix erkennbar extern geroutete Modelle
* `model_info.mode` passend setzen (`chat`, `embedding`, …)
* Nach Änderungen an `configmap.yaml` die Annotation
  `llm.rohrbom.be/config-revision` am Deployment bumpen, damit der Pod
  die neue Config lädt

Den neuen öffentlichen Namen an model-restricted Virtual Keys vergeben,
die das Modell nutzen dürfen (Admin UI oder Key-Management-API); leere
Modelllisten und `all-proxy-models` erlauben neue Modelle automatisch.

Test nach dem Rollout:

```bash
curl -s https://llm.liske.cc/v1/models \
  -H 'Authorization: Bearer <LITELLM_MASTER_KEY>' | jq '.data[].id'
curl -s https://llm.liske.cc/v1/chat/completions \
  -H 'Authorization: Bearer <LITELLM_MASTER_KEY>' \
  -H 'Content-Type: application/json' \
  -d '{"model": "external/openrouter/<oeffentlicher-name>",
       "messages": [{"role": "user", "content": "Reply with OK."}]}' | jq
```

## Internal gateway and MCP access

In-cluster consumers use LiteLLM's ClusterIP service; LAN clients use
`https://llm.liske.cc` through the internal ingress. API-key authentication
and MCP key/team permissions still apply.

MCP servers are entries under `mcp_servers` in `configmap.yaml` (authoritative
list). Fields: `url` (in-cluster endpoint ending in `/mcp`), `transport: "http"`
(Streamable HTTP), `available_on_public_internet: false` (required for all
servers), `auth_type`/`auth_value` (bearer token from a SOPS secret via
`os.environ/…`; omit both for backends without auth), `timeout` (only for slow
tool calls, LiteLLM default: 60 s). Set `server_id` once at creation and never
change it afterwards — virtual-key permissions reference these IDs.

After changes to `configmap.yaml`, bump the `llm.rohrbom.be/config-revision`
annotation on the deployment. Netzwerk-/Sicherheitskontext und Inventar:
Trilium `Kubernetes Cluster → AI-Infrastruktur → MCP-Server`.

## PostgreSQL

LiteLLM uses PostgreSQL for its admin UI, virtual keys and persistent usage
data. Backend manifests: `postgresql-deployment.yaml` with `postgresql-pvc.yaml`
— 5 GiB Longhorn volume with hourly and daily backups, exposed only inside the
cluster.

## API test

```bash
curl -s https://llm.liske.cc/v1/models \
  -H 'Authorization: Bearer <LITELLM_MASTER_KEY>' | jq '.data[].id'
```

Requests without a valid key return `401` on every endpoint.

## Stable direct names

Use the [family catalog and migration procedure](../../../../docs/intelligent-llm-routing.md#stable-direct-aliases)
after activation. Versioned examples below remain compatible. Keep the
supervisor on agent roles and grant direct choices only to entitled clients.

## ChatGPT subscription via Codex OAuth

`external/codex/gpt-6.2-sol` uses `chatgpt/gpt-6.2-sol` via `/v1/responses`.
GPT-6.2 Sol is listed for Codex by OpenAI and is in the LiteLLM model
registry. Confirm entitlement and quota with the intended Plus
account after authorization. [OpenAI model selection](https://developers.openai.com/api/docs/guides/model-selection)

Create an AI API virtual key per application in the Admin UI and select
its allowed models explicitly. Grant `external/codex/gpt-6.2-sol` to allow
both that name and `external/supervisor`. They share the same deployment,
auth file and parallel request limit. Grant
`external/openrouter/deepseek-v4.1-flash-1017` separately. Empty model lists
and `all-proxy-models` allow new proxy models by default.

Use `GET /v1/models` to check the application key's catalog before running
inference. The shell examples assume Bash and a key loaded from your password
manager or a silent prompt. Keep shell tracing off.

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

LiteLLM refreshes on demand starting 60 seconds before expiry. Its
authenticator reads and directly overwrites the JSON without a file lock or
atomic replacement. A single replica and `Recreate` avoid overlap during
Deployment rollouts, while the direct Sol route retains `max_parallel_requests: 1`. Managed
supervisor requests do not share that cap, so concurrent refreshes, other
processes and out-of-band provider access can still race. Keep the PVC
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
