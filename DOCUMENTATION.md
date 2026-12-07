# Dokumentations-Übersicht

Checkliste aller Doku-Dateien in diesem Repo (Stand: 2026-12-02).

## Root

- [x] [`README.md`](README.md) – Einstieg: Cluster Setup, verweist auf den Setup-Guide
- [x] `temp.md` – Update-Tracker (erledigt & gelöscht, Inhalt im Git-History)
- [ ] `DOCUMENTATION.md` – diese Übersicht

## docs/ – Aktive Dokumentation

- [x] [`docs/intelligent-llm-routing.md`](docs/intelligent-llm-routing.md) – quota routing design, operations and rollout

- [x] ~~`docs/setup.md`~~ – veraltet; Setup-Doku konsolidiert in Trilium („Neue Cluster-Node aufsetzen"), gelöscht (2026-12-02)
- [x] ~~`docs/commands.md`~~ – nur Files auflisten & Zeilen zählen; als unnütz erachtet, gelöscht (2026-12-02)
- [x] ~~`docs/sops.md`~~ – nach Trilium migriert („SOPS & Secrets"), gelöscht (2026-12-03)
- [x] [`docs/dashboards.md`](docs/dashboards.md) – Grafana-Dashboard-Übersicht (eigene + UniFi-Imports), neu geschrieben (2026-12-02)
- [x] ~~`docs/k3s-rolling-upgrade.md`~~ – nach Trilium migriert (Runbook „K3s Rolling-Upgrade"), gelöscht (2026-12-03)
- [x] ~~`docs/gameserver-pelican.md`~~ – nach Trilium migriert („Game-Server"), gelöscht (2026-12-03)
- [x] ~~`docs/minecraft-paper-pelican.md`~~ – Paper läuft nicht mehr; ersetzt durch generisches ~~`docs/gameserver-generic.md`~~ (inzwischen ebenfalls nach Trilium migriert („Game-Server") und gelöscht, 2026-12-03)
- [x] ~~`docs/homepage.md`~~ – veraltet, gelöscht (2026-12-02)
- [x] [`docs/image-compressor.md`](docs/image-compressor.md) – Image Compressor – auf Betriebs-Minimum reduziert (2026-12-02)
- [x] ~~`docs/media-ui-setup.md`~~ – nach Trilium migriert („Media-Stack"), gelöscht (2026-12-03)
- [x] [`docs/pi-oled.md`](docs/pi-oled.md) – Pi OLED DaemonSet (SSD1306-OLED, `ops-monitoring`) – geprüft, akkurat (2026-12-02)
- [ ] [`docs/dashboards.md`](docs/dashboards.md) + [`docs/pi-oled.md`](docs/pi-oled.md) – bleiben im Repo, bis der Monitoring-Abschnitt in Trilium gebaut ist
- [x] ~~`docs/vaultwarden-copy.md`~~ – One-off-Migration Docker Volume → Cluster; abgeschlossen, gelöscht (2026-12-02)
- [x] ~~`docs/vllm-power-bench.md`~~ – optimales GPU-Powerlimit gefunden; Doku + Tooling (`tools/vllm_power_bench.py`, Tests, Gitignore-Einträge) gelöscht (2026-12-02)

## docs/archive/ – Archivierte Medien-Doku

- [x] [`docs/archive/README.md`](docs/archive/README.md) – auf verbleibendes Archiv (nur audiobook-importer) eingedampft (2026-12-03)
- [x] [`docs/archive/audiobook-importer-design.md`](docs/archive/audiobook-importer-design.md) – bleibt vorerst liegen; Ticket für Ideen-Management in Trilium angelegt (2026-12-03)
- [x] [`docs/archive/media-node.md`](docs/archive/media-node.md) – gelöscht (2026-12-03): Node aufgelöst, Zielbild obsolet
- [x] [`docs/archive/media-storage-zfs.md`](docs/archive/media-storage-zfs.md) – gelöscht (2026-12-03): ZFS-Umbau wurde zwar ausgeführt, aber HDDs inzwischen im TrueNAS, Node existiert nicht mehr

## apps/ – App-READMEs

- [x] [`apps/internal/home-assistant/README.md`](apps/internal/home-assistant/README.md) – Home Assistant (Container) – geprüft gegen Live-Cluster, Domain auf `ha.liske.cc` korrigiert (2026-12-03)
- [x] [`apps/internal/llm/litellm/README.md`](apps/internal/llm/litellm/README.md) – geprüft gegen Live-Config (2026-12-03): Modell-Tabelle aktualisiert (GLM-5.3/Flash, Solar-Mini, Router-Aliase), Versionsnennungen entfernt, Jev-Abschnitt → generischer OpenRouter-Abschnitt inkl. Eigenheiten, MCP-Sektion generisch (5 Server, Momentaufnahme), config-revision-Annotation auf `llm.liske.cc` umgestellt, DeepSeek-Kapitel entfernt; Codex-OAuth unverändert (kürzlich eingerichtet)
- [x] [`apps/internal/llm/open-webui/README.md`](apps/internal/llm/open-webui/README.md) – geprüft, eine kleine Anpassung durch den User (2026-12-03)
- [x] [`apps/internal/llm/tests/README.md`](apps/internal/llm/tests/README.md) – verifiziert gegen Live-Cluster (wk-5 GPU allocatable=2, llm-storage-PVC, Job-Manifest) – keine Änderung nötig (2026-12-03)
- [x] [`apps/internal/llm/vllm/README.md`](apps/internal/llm/vllm/README.md) – geprüft, `local-chat`-Alias aus Doku entfernt (wird nicht mehr genutzt; LiteLLM routet über die echte Modell-ID) (2026-12-03)
- [ ] [`apps/internal/rag/README.md`](apps/internal/rag/README.md) – RAG-Infrastruktur (svc-rag) *(vorerst übersprungen)*
- [x] [`apps/public/share.rohrbom.be/README.md`](apps/public/share.rohrbom.be/README.md) – verifiziert (Ingress-Host, 100Gi PVC + daily backup, 20GiB-Upload-Limit via MAXIMAL_UPLOAD_SIZE, Live-Curl 200) – keine Änderung nötig (2026-12-03)

## Phase B – Migration der Doku nach Trilium (2026-12-03)

Zielstruktur: `Projects/Kubernetes Cluster` in Trilium – Abschnitte Übersicht (v3pHOvNlCeMI, komplett neu geschrieben nach Ticket `uTjHCNErmHqo`, Ticket erledigt), Netzwerk & Infrastruktur, Storage, SOPS & Secrets, AI-Infrastruktur, Apps, Runbooks, Referenz. Alle Inhalte gegen den Live-Cluster verifiziert; keine Keys in Notizen; Repo bleibt Quelle der Konfiguration (Pfadreferenzen in den Notizen).

- [x] Übersicht + Netzwerk & Infrastruktur (Nodes, VLANs, MetalLB/VIPs, Ingress) – inkl. Korrektur alter Fakten (IngressClass `nginx-mon`, wk-4 nur PreferNoSchedule, Pi 5 statt älter, Ubuntu 26.04 auf edge-1)
- [x] AI-Infrastruktur (LiteLLM, vLLM, Open WebUI, MCP-Server) – RAG nur Stub, Inhalte folgen separat
- [x] Apps (Media-Stack als Soll-Konzept mit `#status=soll`, Home Assistant, Jirafeau, Game-Server)
- [x] Runbooks (bestehende Node-Setup-Note + neue Runbooks „K3s Rolling-Upgrade", „Seerr-URLs ändern")
- [x] Referenz (Nodes/IPs, VIPs, 26 Domains, API-Zugriffsmuster, 33 Namespaces), Storage (inkl. Longhorn-Backup-Label-Zuordnung), SOPS (29 Secret-Dateien)
- [ ] RAG & Knowledge-Pipeline – Inhalte noch nicht migriert (zusammen mit `apps/internal/rag/README.md` + `containers/knowledge-pipeline/README.md` oben)
- [x] Gelöschte Repo-Dateien: docs/media-ui-setup.md, docs/k3s-rolling-upgrade.md, docs/sops.md, docs/gameserver-pelican.md, docs/gameserver-generic.md (git rm, Inhalt in Trilium + Git-History) (2026-12-03)

## containers/ – Container-Projekte

- [ ] [`containers/knowledge-pipeline/README.md`](containers/knowledge-pipeline/README.md) – Knowledge Pipeline (zwei Komponenten in einem Image) *(vorerst übersprungen)*

## archive/ – Archivierte Stacks & Designs

- [x] [`archive/cluster-update/README.md`](archive/cluster-update/README.md) – bleibt im Repo, Archiv-Banner vorhanden (2026-12-03)
- [x] [`archive/cluster-update/LESSONS.md`](archive/cluster-update/LESSONS.md) – bleibt, Archiv-Banner ergänzt (2026-12-03)
- [x] [`archive/cluster-update/gen2-design/README.md`](archive/cluster-update/gen2-design/README.md) – bleibt, Archiv-Banner ergänzt (2026-12-03)
- [x] [`archive/cluster-update/gen2-design/CLUSTER-UPDATE-SERVICE-DESIGN.md`](archive/cluster-update/gen2-design/CLUSTER-UPDATE-SERVICE-DESIGN.md) – bleibt, Archiv-Banner ergänzt (2026-12-03)
- [x] [`archive/cluster-update/gen2-design/IMPLEMENTATION-PLAN.md`](archive/cluster-update/gen2-design/IMPLEMENTATION-PLAN.md) – bleibt, Archiv-Banner ergänzt (2026-12-03)
- [x] [`archive/cluster-update/gen2-design/MIGRATION.md`](archive/cluster-update/gen2-design/MIGRATION.md) – bleibt, Archiv-Banner ergänzt (2026-12-03)
- [x] [`archive/hermes/README.md`](archive/hermes/README.md) – bleibt im Repo, Archiv-Banner vorhanden (2026-12-03)
- [x] [`archive/ntfy.rohrbom.be/README.md`](archive/ntfy.rohrbom.be/README.md) – bleibt im Repo, Archiv-Banner vorhanden (2026-12-03)
- [x] [`archive/paperless-ngx/README.md`](archive/paperless-ngx/README.md) – bleibt im Repo, Archiv-Banner vorhanden (2026-12-03)
- [x] [`archive/qbittorrent-backup/README.md`](archive/qbittorrent-backup/README.md) – bleibt im Repo, Archiv-Banner vorhanden (2026-12-03)
