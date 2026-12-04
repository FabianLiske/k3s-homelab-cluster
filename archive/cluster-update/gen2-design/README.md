# Cluster Update Service

> **ARCHIVIERT / VERALTET:** Diese Dokumentation ist ueberholt und wird nicht mehr gepflegt. Sie dient nur als historische Referenz und bleibt dauerhaft im Repo (keine Migration nach Trilium). Kontext: `archive/cluster-update/README.md`.


Eigenständiger, lokal betriebener Dienst für wiederaufnahmefähige Update-Scans.
Der Preview-Finder rendert aktive Kustomize-Roots aus einem verifizierten Git-Remote
und Branch, extrahiert Workloads, HelmReleases und erkannte Ingress-Zuordnungen,
fragt begrenzte Registry-/Chartquellen ab und kann optional read-only Livezustand
erfassen. Quellenantworten und Bewertungsresultate werden mit Ablaufzeit in SQLite
zwischengespeichert. Vorschläge bleiben immer ungefreigegeben.

## Entwicklung

```sh
uv sync
uv run cluster-updates serve
uv run cluster-updates scan
uv run cluster-updates status
uv run cluster-updates doctor
uv run cluster-updates scan --wait
uv run cluster-updates scan --mode publish
uv run cluster-updates report <job-id> --format markdown
uv run cluster-updates reassess <proposal-id> --idempotency-key <stable-key>
uv run cluster-updates execution prepare <proposal-id> --idempotency-key <stable-key>
uv run cluster-updates execution status <execution-id>
uv run cluster-updates execution publish <execution-id>
uv run cluster-updates execution cancel <execution-id>
uv run cluster-updates backup --output /sicherer/pfad/cluster-updates.sqlite3
uv run cluster-updates restore --input /sicherer/pfad/cluster-updates.sqlite3 --state-dir /tmp/cluster-updates-restored
uv run cluster-updates migrate --check
# Nur bei nötigem Schema-Upgrade und mit neuem Backupziel:
uv run cluster-updates migrate --apply --backup /sicherer/pfad/pre-migration.sqlite3
```

Entwicklungschecks:

```sh
uv run ruff check src tests tools
uv run ruff format --check src tests tools
uv run mypy
uv run pytest -q
```

Der Markdown-Report beginnt mit nach Dringlichkeit und Risiko sortierten
Vorschlägen. Er zeigt Ziel und Editstelle, Bewertungs-, Freigabe- und Lifecycle-Status,
koordinierte Auswirkungen, konfigurierte Exposition, validierte Findings und
belegte Breaking Changes und Migrationen samt Quellenzitaten sowie Unsicherheiten.
Unvollständige Quellenabdeckung bleibt sichtbar; externe Erreichbarkeit wird als
ungeprüft ausgewiesen. Screening-Ausgaben erscheinen nur nach erfolgreicher
Validierung. Technisch mögliche Ausführung wird ausdrücklich als nicht freigegeben
gekennzeichnet.

Standardmäßig liegen State und Socket unter den XDG-Pfaden des Benutzers. Für
lokale Entwicklung können `CLUSTER_UPDATES_STATE_DIR` und
`CLUSTER_UPDATES_RUNTIME_DIR` gesetzt werden. Der Standardscan läuft mit
`--mode preview` (Default): Er ändert weder Repo noch Cluster, legt keine
Kanban-Karten an und sendet keine Benachrichtigungen. `scan --mode publish`
(`--publish` bleibt veraltetes Alias) reiht nur aktive, vollständig
bewertete Vorschläge zur atomar gesperrten Ticketanlage ein und funktioniert
nur mit `CLUSTER_UPDATES_PUBLISH_ENABLED=true`. Ein partieller Gesamtscan
darf geeignete Einzelvorschläge veröffentlichen; Abdeckungslücken bleiben im
Job und im Report sichtbar. Wiederholte Scans, parallele Aufträge und
Neustarts erzeugen keine doppelten Karten: Eine bereits offene, per
Body-Markern (`proposal_id`/`proposal_revision`) verknüpfte Karte in einem
nicht-terminalen Status (einschließlich `ready`, `running`, `review`) wird
übernommen statt neu angelegt. Die Zuordnung der Karten erfolgt an das
validierte Hermes-Profil `hermes.execution_profile` (Environment
`CLUSTER_UPDATES_HERMES_EXECUTION_PROFILE`, Standard `cluster-updates`), nicht
mehr an den hartkodierten Wert `default`; dasselbe Profil dient der
gesondert geschützten Execution-Claimprüfung.

Ein abgeschlossener Publish-Lauf reiht genau eine Abschlussbenachrichtigung ein
(Aktion `notification.publish_summary`, Dedupe-Schlüssel `publish-summary:<job-id>`,
FIFO hinter allen Kartenoperationen desselben Laufs). Gesendet wird erst, wenn
jede Kartenoperation dieses Laufs einen eindeutigen Endzustand erreicht hat
(succeeded/failed/ambiguous); solange Operationen noch laufen, vertagt sich der
Eintrag als `card_operations_pending`, ohne einen begrenzten Versuch zu
verbrauchen. Für den Versand müssen beim Verarbeitungszeitpunkt das Gate
`gates.publish_notifications_enabled` (Environment
`CLUSTER_UPDATES_PUBLISH_NOTIFICATIONS_ENABLED`) und ein explizit
konfigurierter Zielwert `hermes.notification_target` (Environment
`CLUSTER_UPDATES_HERMES_NOTIFICATION_TARGET`, Format
`platform[:chat_id[:thread_id]]` gemäß `hermes send --to`) aktiv sein; ein
nachträglich deaktiviertes Gate stoppt bereits eingereihte Einträge mit dem
terminalen Status `failed` (`notification_gate_disabled`), ein fehlendes Ziel
bleibt innerhalb des Budgets erneut zu versuchen. Der Versand persistiert den
Zustellversuch zuvor (Status `sending`); stirbt der Prozess zwischen externem
Versand und dauerhafter Bestätigung, wird der Eintrag beim nächsten Start
bewusst sichtbar als terminaler `ambiguous` mit `in_flight_at_restart` geparkt
und nicht automatisch erneut gesendet. Zustellergebnisse werden klassifiziert:
`success`/`skipped` beendet den Eintrag (die `message_id` wird abgelegt),
Usage-Fehler und nicht erreichbare CLI beweisen, dass nichts gesendet wurde,
und werden mit Backoff wiederholt, während mehrdeutige Zustellfehler den
Eintrag im sichtbaren terminalen Status `ambiguous` parken. Alle Outbox-
Einträge unterliegen einem begrenzten Versuchs-Budget (Standard 8); danach
stehen sie terminal unter `failed` im Status. Beendete Kartenoperationen
(`failed`/`ambiguous`) erhalten in einem späteren Lauf ein neues begrenztes
Budget (`rearmed_after_terminated_run`); erfolgreiche Operationen werden nie
erneut ausgeführt. Es gilt keine Exactly-once-Garantie: Mehrdeutigkeiten
bleiben manuell abzugleichen. Der Inhalt unterscheidet neu angelegte, bereits
vorhandene (vor diesem Lauf angelegt), aktualisierte, obsolet markierte und
bewusst übersprungene Kartenoperationen sowie ausstehende, fehlgeschlagene
(mit Versuchszahl) und mehrdeutige Operationen, benennt die
Abdeckungslücken des Scans, verweist auf den Report
(`cluster-updates report <job-id>`) und endet stets mit „Keine automatische
Freigabe; keine Updates ausgeführt.“. Preview-Läufe erzeugen weder Karten noch
Benachrichtigungen. Die Hermes-Bridge bleibt weiterhin separat über
`CLUSTER_UPDATES_HERMES_BRIDGE_ENABLED=true` zuschaltbar; alle Publish-,
Notification- und Execution-Gates sind standardmäßig aus.

`CLUSTER_UPDATES_REPO_DIR` wählt den Flux-Checkout. Optional bindet
`CLUSTER_UPDATES_KUBE_CONTEXT` einen zuvor verifizierten Kontext für read-only
Live-Beobachtungen ein. Ohne diese Variable bleibt Clusterzugriff deaktiviert.
Das konfigurierte `origin`-Remote und der Branch müssen zu
`CLUSTER_UPDATES_EXPECTED_REMOTE` und `CLUSTER_UPDATES_EXPECTED_BRANCH` passen;
der Dienst scannt genau `HEAD` und ignoriert uncommittete Änderungen.
Unvollständiges Rendern, Registrybudgets und ungeklärte SourceBindings werden im
Coverage-Status ausgewiesen; ein Preview-Bericht ist keine Updatefreigabe. Das
persistent gezählte `source_http`-Tagesbudget beträgt standardmäßig 500 Requests
und lässt sich mit `CLUSTER_UPDATES_SOURCE_HTTP_DAILY_REQUESTS` zwischen 0 und
5000 konfigurieren.
Die Fallgrenzen stehen in der [Unterstützungsmatrix](docs/support-matrix.md).

Die versionierte YAML-Konfiguration liegt standardmäßig unter
`$XDG_CONFIG_HOME/cluster-update-service/config.yaml` (sonst
`~/.config/cluster-update-service/config.yaml`). Eine abweichende Datei kann mit
`CLUSTER_UPDATES_CONFIG_FILE` festgelegt werden. Das Schema `schema_version: 1`
ist in [`examples/config.yaml`](examples/config.yaml) dokumentiert; unbekannte
oder doppelte Schlüssel, Modi und nicht aufgelöste Pfadvariablen werden beim
Laden abgewiesen.
Nur `${HOME}`, `${XDG_CONFIG_HOME}` und `${XDG_RUNTIME_DIR}` sind als
Pfadvariablen erlaubt. Vorhandene `CLUSTER_UPDATES_*`-Variablen überschreiben
ihren jeweiligen YAML-Wert. Qwen-/Jev-Endpunkte und Modellaliases können in YAML
stehen; auch das Codex-Modell ist dort wählbar. Zugangsschlüssel bleiben
Environment-Werte, damit keine Secrets in der Konfigurationsdatei stehen.
Provider-Endpunkte benötigen HTTPS; HTTP ist nur für Loopback-Adressen zulässig.

Die Approval-Bridge akzeptiert nur authentifizierte, deduplizierte Hermes-Ereignisse,
deren Proposal-Hash, Revision und Ressourcenumfang mit dem aktuellen Report
übereinstimmen. Lokale Execution-Vorbereitung ist zusätzlich hinter
`CLUSTER_UPDATES_EXECUTION_ENABLED=true` gesperrt und setzt eine aktive Hermes-
Bridge, einen expliziten read-only Kubernetes-Kontext, die erwartete Cluster-UID
und `CLUSTER_UPDATES_HERMES_KANBAN_DB` voraus. Die Claim-Prüfung liest Task und
aktuellen `task_runs`-Lease ausschließlich read-only; Task, Profil, Laufstatus,
Claim-Lock und Ablaufzeit müssen übereinstimmen. Der CLI-Befehl `execution prepare`
verlangt einen Idempotency-Key und exakt genehmigte Ressourcen. Der Worker prüft Preflight,
Quellpins, Patchumfang und erneutes Rendering und kann einen lokalen Commit in
einem isolierten Worktree erzeugen. Ein separater `execution publish`-Aufruf
führt nach erneuter Approval- und Claim-Prüfung einen Fast-Forward-Push mit
Remote-Head-Abgleich aus; mehrdeutige Ergebnisse bleiben in Reconciliation. Der
Aufruf bleibt bis zu einem freigegebenen Pilotupdate gesperrt. Die schreibenden
Execution-API-Routen verlangen zusätzlich `CLUSTER_UPDATES_BRIDGE_TOKEN`; für CLI-
Aufrufe kann der Token als Environment-Wert oder über die owner-private Datei
`~/.config/cluster-update-service/bridge.token` bereitgestellt werden. Dienst,
CLI und Plugin unterstützen `CLUSTER_UPDATES_BRIDGE_TOKEN_FILE` als Pfad-Override;
die Datei muss Modus `0600` haben und für den Userdienst wie für Hermes lesbar
sein. Vor einem Commit lässt sich ein Lauf
über `POST /v1/executions/{execution_id}/cancel` abbrechen. Die Ausführung bleibt
bis zur gesonderten Freigabe aus; der frühere Legacy-Executor wurde inzwischen
entfernt und wird nicht mehr als Ausführungsbesitzer verwendet. Der Hermes-Pluginadapter beobachtet Unblocks über den
vorhandenen Dispatch-Tick-Hook und liest den Kanban-Ereignislog ausschließlich
read-only. Hermes benötigt dafür den Bridge-Token und eine erreichbare lokale
Service-API.

Das Hermes-Plugin für Scan, Status, Report, Diagnose und einmalige Qwen-
Reparaturanalyse liegt unter `src/cluster_updates/hermes_plugin`. Das
Scan-Tool wählt über den Parameter `mode` ausdrücklich `preview` (Standard,
lesend, ohne Karten und ohne Benachrichtigungen) oder `publish` (hinter dem
dienstseitigen Publish-Gate); API und CLI kennen dieselbe Auswahl. Die
Reparaturanalyse bleibt read-only: sie kann Diagnose und optional einen
Versions-Patchvorschlag erstellen. Dafür muss der Tag im aktuellen Scan vollständig
belegt und der exakte Quellwert im isolierten Worktree vorhanden sein. Der Vorschlag
erweitert keine Freigabe und wird nicht angewendet. Tagesbudget und
Zeitlimit lassen sich mit `CLUSTER_UPDATES_QWEN_REPAIR_DAILY_CALLS` (Standard 3)
und `CLUSTER_UPDATES_QWEN_REPAIR_TIMEOUT_SECONDS` (Standard 180, maximal 600)
begrenzen. Plugin und CLI-Toolset sind ausschließlich im normalen Hermes-Profil
`cluster-updates` registriert. Der bestehende Hauptgateway bedient dieses Profil;
ein eigener Profilgateway wird nicht gestartet. Sieben Service-Tools und
`on_kanban_dispatch_tick` wurden am 2026-11-09 live ohne Ladefehler bestätigt.
Das Hauptprofil lädt keine Cluster-Plugins mehr. Der bisherige Updater samt Cron,
eigenständigem Gateway, Board und Karten wurde auf Betreiberwunsch entfernt.
Der Backend-Userdienst bleibt erhalten; ein neues Board und ein produktiver
Ausführungsweg sind noch nicht eingerichtet. Profilaufruf: `hermes -p cluster-updates`.
Details und offene Live-Abnahmen stehen im
[Integrationsstatus](docs/integration-contract.md).

Nach einer Qwen-Reparaturanalyse mit `invalid_output` kann Hermes optional eine
einmalige GPT-Zweitmeinung anfordern (`cluster_updates_escalate_repair`). Die Route
ist mit `CLUSTER_UPDATES_GPT_ESCALATION_ENABLED=true` standardmäßig ausgeschaltet.
Sie sendet die ursprünglichen redigierten Diagnosebelege über das isolierte
`cluster-updates-escalation`-Hermes-Profil an `openai-codex` / `gpt-6.1-sol`; der
Worker erzwingt einen Turn ohne Tools und reserviert ein persistentes Tagesbudget.
Antworten werden gegen ein enges JSON-Schema und die erlaubten Belegreferenzen
geprüft. Das Ergebnis ist nur eine Empfehlung zur Betreiberprüfung und kann weder
Patches anwenden noch Freigaben ändern. Das isolierte Profil wurde mit `--no-skills`
und ohne Alias angelegt und wird vom laufenden Hermes-Multiplexer verwaltet; ein eigener
Gateway wurde nicht gestartet. Ein synthetischer Livevertrag bestätigte
`openai-codex` / `gpt-6.1-sol` in einem Tool-freien Turn; die Service-Eskalation
bleibt standardmäßig deaktiviert.

Der synthetische Live-Vertragstest wird nur explizit mit
`uv run python tools/live_assessment_contract.py --live` gestartet und sendet
höchstens einen Request je Provider. Jev `/v1/systemone` wurde mit dem dedizierten
Cluster-Updater-Key erfolgreich bestätigt. Qwen `local/qwen-3.8-27b` ist im
LiteLLM-Modellkatalog sichtbar, aber zwei synthetische Requests liefen nach 180 bzw.
60 Sekunden in einen Timeout. Die vLLM-Logs zeigten langsame Completion-Generierung.
Qwen3-Denkmodus ist im Request deaktiviert, JSON-Ausgaben sind auf 1.800 Tokens
begrenzt und Modellclaims werden streng gegen Quotes und erlaubte Kategorien
validiert. Der synthetische Gold-Fall besteht live. Ein integrierter Node-Exporter-
Preview lieferte sechs validierte Findings und eine vollständige Jev-Kategorisierung
in rund 100 Sekunden, einschließlich einer budgetierten Qwen-Korrektur. Ein voller
Cluster-Preview bewertete sechs von 14 Vorschlägen vollständig. Der aktuelle
Vollscan enthält 15 Einträge: 7 aktive Vorschläge (1 vollständig, 4 pending
Release-Evidence, 2 pending Assessment), 7 wegen partieller Versionsabdeckung als
`candidate_set_unconfirmed` erhaltene Ziele und 1 `not_in_current_candidate_set`.
Der read-only Live-Abgleich ordnete 64/64 Repo-Komponenten zu und listete 24
zusätzliche Live-Workloads mit Images und Replikazuständen. Ziele ohne vollständige
Quellenabdeckung werden nicht als veraltet ausgegeben.
Komponentenprüfungen bestätigten seitdem zusätzlich die offiziellen Upstreams für
Calibre-Web-Automated und Intels XPUM-Daemon sowie die vollständige Trilium-Release-
Coverage. Calibre bleibt wegen seines BusyBox-Init-Containers pending; Trilium und
XPUM bleiben wegen nicht validierter Qwen-Antworten pending. BusyBox ist nun exakt
an das offizielle Docker-Image-Packaging gebunden; für den Zieltag `1.38.0` fehlen
dort Release-Tags. Der Paperless-Advisory-Lookup bleibt wegen HTTP 404 der GitHub-
API offen, obwohl beide Advisory-Seiten im offiziellen Repository sichtbar sind.
Der Assessmentpfad ist damit live belegt, aber nicht jede Quelle oder jeder Vorschlag.
Die installierte
User-Unit bezieht die Providerwerte aus
`~/.config/cluster-update-service/service.env` (0600); diese Datei und ihr Secret
gehören nicht ins Repository.

Das Projektrepository wird separat initialisiert. Das im Arbeitsverzeichnis
vorhandene `.git` ist eine geschützte, leere Metadatenablage und wird nicht verändert.
