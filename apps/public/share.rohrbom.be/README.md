# Jirafeau

Ausführliche Doku (Hintergrund, Soll-Konzept): Trilium `Projects → Kubernetes Cluster → Apps`.

- Zweck: Datei-Sharing (Jirafeau), öffentlich unter `https://share.rohrbom.be` (Uploads mit geteiltem Upload-Passwort, Downloads via Link).
- Secret: `apps/public/share.rohrbom.be/jirafeau-secret.yaml` (SOPS, Age-Key via `SOPS_AGE_KEY_FILE=./age.cluster.key`), Felder in `stringData`: `ADMIN_PASSWORD`, `UPLOAD_PASSWORD`.
- Storage/Limits: PVC `jirafeau-data`, 100 GiB Longhorn (`longhorn-2r`), tägliches Backup (`backup-daily`); Upload-Limit `MAXIMAL_UPLOAD_SIZE: "20480"` (20 GiB) in `configmap.yaml`.
- Verifikation:

  ```bash
  curl -I https://share.rohrbom.be/
  kubectl -n svc-jirafeau get deploy,pod,pvc,ingress,certificate
  kubectl -n svc-jirafeau logs deploy/jirafeau
  ```

- Admin-Interface: `https://share.rohrbom.be/admin.php` (Login mit `ADMIN_PASSWORD`).
