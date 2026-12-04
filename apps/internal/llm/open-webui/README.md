# Open WebUI

Ausführliche Doku (Architektur, Hintergrund): Trilium `Projects → Kubernetes Cluster → AI-Infrastruktur`.

Open WebUI is available at `https://chat.liske.cc` and uses LiteLLM
as its only model backend. It runs on a regular worker and does not request the
Intel GPU.

## Secrets

Replace every placeholder in `open-webui-secret.yaml`:

- `OPENAI_API_KEY`: the LiteLLM virtual key for OWUI
- `WEBUI_SECRET_KEY`: output of `openssl rand -hex 32`
- `WEBUI_ADMIN_EMAIL`: email used to sign in
- `WEBUI_ADMIN_PASSWORD`: a strong initial admin password
- `POSTGRES_PASSWORD`: output of `openssl rand -hex 32`

Then encrypt the manifest:

```bash
sops --encrypt --in-place apps/internal/llm/open-webui/open-webui-secret.yaml
```

## Storage

- PostgreSQL: 5 GiB Longhorn volume with hourly and daily backups
- Open WebUI data, uploads and local caches: 20 GiB Longhorn volume with daily
  backups

## Verification

```bash
curl -sI https://chat.liske.cc | head -1
```

Sign-in works with the admin credentials from `open-webui-secret.yaml`.
