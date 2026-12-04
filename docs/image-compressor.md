# Image Compressor

Statische Vite/React-App (Upstream: `abue-ammar/image-compressor`), ausgeliefert über unprivileged Nginx auf Port `8080`.

- **URL:** `https://compressor.liske.cc`
- **Namespace:** `svc-image-compressor`
- **Image:** `ghcr.io/fabianliske/k3s-homelab-cluster/image-compressor:latest`
- **Container-Build:** `containers/image-compressor/` (baut das Upstream-Repo aus GitHub)
- **Image-Build:** GitHub Actions (`.github/workflows/build-image-compressor-image.yaml`), Push auf `main` mit Änderungen unter `containers/image-compressor/`
- **Manifeste:** `apps/internal/image-compressor/`, via Flux aktiviert

## Prüfen

```bash
kubectl get deploy,pods,svc,ingress -n svc-image-compressor
kubectl logs -n svc-image-compressor deploy/image-compressor
```
