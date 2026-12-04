# Home Assistant

Ausführliche Doku (Hintergrund, Soll-Konzept): Trilium `Projects → Kubernetes Cluster → Apps`.

- Zweck: Home Assistant (Container, `ghcr.io/home-assistant/home-assistant`, Image-Tag in `deployment.yaml`), erreichbar unter `https://ha.liske.cc`.
- Keine Secret-Datei; nur TLS-Secret `ha-tls` via cert-manager (siehe `ingress.yaml`).
- Storage: `/config` auf PVC `home-assistant-config`, 10 GiB Longhorn RWO (`longhorn-2r`), `prune: disabled`; Ingress-NetPol (`netpol-ingress.yaml`) erlaubt nur Namespace `ingress-20` auf Port 8123.
- Ersteinrichtung (einmalig, manuell):

  ```bash
  kubectl -n svc-home-assistant port-forward svc/home-assistant 8123:8123
  ```

  `http://127.0.0.1:8123` öffnen, Onboarding abschließen. Dann Settings > System > Network > HTTP server: **Trust X-Forwarded-For** an, **Trusted proxies** `10.42.0.0/16`. Speichern startet Neustart; neue Settings bestätigen (sonst Rollback nach 5 min).
- Verifikation: `kubectl -n svc-home-assistant get deploy,pod,pvc,ingress` und `https://ha.liske.cc` aufrufen.
- Upgrade-Handgriff: `image:`-Tag in `deployment.yaml` auf nächste stabile Version setzen.
