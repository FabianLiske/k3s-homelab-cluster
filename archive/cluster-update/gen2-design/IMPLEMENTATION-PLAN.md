# Umsetzungsplan: Cluster Update Service

Aktueller Hoststand nach der Bereinigung am 2026-11-09, 20:50 CET:
Der alte Hermes-Updater einschließlich Cron, eigenständigem Gateway, Profil,
Plugin/Hook-Anbindung, Board und Karten wurde auf Betreiberwunsch entfernt.
Das neue Plugin ist ausschließlich im normalen Profil `cluster-updates` installiert;
dieses wird zusammen mit `cluster-updates-escalation` vom vorhandenen Hauptgateway
bedient. Es gibt keinen eigenen Profilgateway. Der Backend-Userdienst bleibt aktiv.
Die Service-Env bindet `CLUSTER_UPDATES_HERMES_EXECUTION_PROFILE=cluster-updates`;
der bisherige Kanban-DB-Override wurde entfernt, ein neues Board wurde nicht angelegt.
Publish, Bridge-Worker, Execution und GPT-Eskalation bleiben deaktiviert.
Live geprüft: Hauptgateway und Backend bereit, sieben Plugin-Tools ohne Ladefehler,
kein Altprozess und kein Altboard. Es wurde kein neuer Scan oder Modellaufruf gestartet.
Ältere Bestandsaufnahmen unten dokumentieren den Stand vor dieser Bereinigung.

Stand: 2026-11-09. Grundlage: `CLUSTER-UPDATE-SERVICE-DESIGN.md`, Version 1.0.
Status: Der Preview-Dienst ist implementiert, installiert und aktiv. Der Vollscan
und zusätzliche Komponentenläufe sind dokumentiert. Der aktuelle Vollscan fand
64 Komponenten und lieferte 15 Proposal-Einträge: 7 aktive, 7 wegen partieller
Quellenabdeckung unbestätigte Kandidatenmengen und 1 veralteten Eintrag. Die
Live-Inventarparität ist 64/64; 24 zusätzliche Live-Workloads bleiben explizit
ausgewiesen. Release-/Advisory-Evidence, Qwen-Ausgabequalität, Hermes-Livevertrag
und die Produktivabnahme bleiben teilweise offen. Stand:
2026-11-09.

Live-Nachprüfung am 2026-11-09 um 07:06 UTC: User-Service `active`, Datenbank
`ready`, keine aktiven Jobs. Der jüngste Scan `ec641386-3de6-417b-84be-4708ad4cd702`
bleibt `partial`; die Tagesbudgets stehen bei `source_http` 500/500 und Qwen
24/24. Ein neuer Live-Scan wurde deshalb nicht angefordert. Der Hermes-Gateway
läuft weiterhin; die isolierte Plugin-Validierung startet ihn nicht.
Nach dem Laden der OCI-Allowlist blieben Dienstbereitschaft und HTTP-403-Schutz
unverändert; es gibt weiterhin keine aktiven Jobs.
Am 2026-11-09 um 08:14 CET wurde der Userdienst nach der Readiness-Änderung
neu gestartet. Der Live-Endpunkt meldet HTTP 200 mit Datenbank, Migration und
Hintergrundworkern auf `ready`; externe Provider werden separat als
`not_checked` ausgewiesen.
Die Readiness-Regressionsprüfung deckt Startphase, valide Migration/Worker und
abweichende Migrationschecksummen ab. Die vollständige Suite besteht jetzt mit
280 Tests; Ruff-Lint, Ruff-Format und Compileall sind nach der Änderung sauber.
Discovery-, Kustomize-, Kubernetes- und Managed-Git-Subprozesse laufen jetzt in
eigenen Prozessgruppen; Timeout und Ausgabelimit beenden die Gruppe kontrolliert.
Nach dem Code-Update wurde der Userdienst um 08:23 CET neu gestartet. Readiness
meldet DB, Migration und Worker `ready`; Status hat keine aktiven Jobs, und die
Quellen-/Qwen-Tagesbudgets blieben unverändert ausgeschöpft.
Um 08:34 CET wurde das aktivierte Service-Plugin per Hermes-Control-Socket im
laufenden Haupt-Gateway geladen. `tools.list` bestätigt sieben Service-Tools und
den weiter bestehenden Legacy-Executor im Toolset; `plugins.list` bestätigt
`tools=7`, `hooks=1`, `error=""`. Die Tools gelten ab der nächsten Session. Das
separate Profil `cluster-updater` bleibt standalone und wird von diesem Gateway
nicht bedient. Queue und Budgets blieben unverändert.
Der Hook verwendet jetzt die Hermes-Home-API und das dokumentierte Boardlayout
statt `hermes_cli.kanban_db`; Hermes' Plugin-Validator ist ohne Warnungen grün.
Der damalige Hook wurde per Control-Socket neu geladen; `plugins.list` bestätigte
sieben Tools, einen Hook und keinen Pluginfehler. Nach der aktuellen Korrektur auf
Hermes' gemeinsame Default-Home-API samt `HERMES_KANBAN_HOME`-Override ist der
isolierte Validator erneut ohne Warnungen grün. Am 2026-11-09 um 07:50 UTC meldete
der dokumentierte Control-Socket-Reload `reloaded=true` und zwei neu verdrahtete
Adapter; `cluster-update-service` aktivierte `on_kanban_dispatch_tick` und stellte
seine sieben Tools für neue Sessions zurück. Es wurden keine Tickets oder Scans
ausgelöst.

Um 09:40 CET wurde die versionierte YAML-Konfiguration `schema_version: 1`
implementiert und der Preview-Dienst neu gestartet. Um 09:58 CET wurden
Qwen-/Jev-Endpunkte, Qwen-/Jev-Modellaliases und Codex-Modellalias aus YAML an
Screening, Kategorisierung, Reassessment und Reparaturanalyse angeschlossen. Felder und Typen sind strikt;
unbekannte/duplizierte Schlüssel, relative Pfade sowie nicht erlaubte
Pfadvariablen werden abgewiesen. Qwen-/Jev-Zugangsschlüssel bleiben im Environment.
Der Host nutzt weiter seine geschützte Environment-Datei und keine YAML-Datei.
Die Suite besteht mit 294 Tests; Ruff, Format, Compileall, Lockfile-Prüfung und
sdist-/Wheel-Build sind sauber. Mypy ist als Entwicklungsabhängigkeit ergänzt;
`uv run mypy` prüft die Service-Module. Die Beispielkonfiguration lädt mit allen
Schreibgates aus.

Die API-Clientrolle ist aktiviert: privater Token mit Modus `0600`, erfolgreicher
CLI- und Hermes-Adapter-Statusaufruf sowie HTTP 403 ohne Token. Bridge-Endpunkte
behalten ihre zusätzliche Bridge-Token-Prüfung.

Am 2026-11-09 um 10:15 CET wurde der Userdienst nach den Typ- und Watcher-Korrekturen neu
gestartet. `uv run mypy` meldet keine Fehler in 38 Modulen; Ruff-Lint und Format,
Compileall, Offline-Lockprüfung sowie sdist-/Wheel-Build sind sauber. Die
Status-API meldet die Datenbank bereit, keine aktiven Jobs oder Ausführungen;
der letzte Scan bleibt `partial`, Qwen und HTTP-Quellenbudget sind ausgeschöpft.
Nach der Korrektur des Rollout-Watchers bestehen die vollständigen 294 Tests erneut.

Um 10:34 CET wurde der CLI-Markdown-Report erweitert: Vorschläge werden nach
Dringlichkeit/Risiko sortiert und mit Ziel, Editstelle, Lifecycle, Assessment,
explizitem Freigabestatus, koordiniertem Umfang, Exposition, validierten Findings,
belegten Breaking Changes,
Migrationen und Unsicherheiten ausgegeben. Screening-Ergebnisse erscheinen erst
nach erfolgreicher Validierung; alle externen Texte werden vor Ausgabe escaped. Die vollständige Suite
besteht jetzt mit 295 Tests; Ruff, Mypy (einschließlich untypisierter Funktionen),
Compileall und Offline-Lockprüfung sind grün. Die Preview-API bleibt unverändert.
Der installierte CLI-Befehl wurde gegen den gespeicherten Preview
`ec641386-3de6-417b-84be-4708ad4cd702` ausgeführt: 15 Vorschlagsabschnitte und
drei validierte Findings erschienen. Eine anschließende Statusabfrage bestätigte
Datenbank `ready`, keine aktiven Jobs/Executions und unveränderte ausgeschöpfte
Qwen-/HTTP-Budgets.

Die Discovery-Reports erfassen jetzt je Lauf Cache-Lookups, Treffer, Misses,
Rate-Limit-Signale pro Adapter-Namespace und angenommene Budgetreservierungen nach
Kategorie. Die Änderung wurde
mit Fakes geprüft und in den laufenden Dienst geladen; ein neuer Scan zur Prüfung
der Live-Metrikfelder blieb wegen ausgeschöpfter Tagesbudgets aus.

## Ziel und Reihenfolge

Erstes nutzbares Ergebnis ist ein lokal startbarer Finder im Preview-Modus. Der
Preview-Dienstkern, dynamische Flux-Discovery, begrenzte Quellenadapter und die
Grundlagen für Bewertung/Bridge sind implementiert. Vollständige Provenienz,
Release-Coverage und Live-Provider-/Hermes-Verträge fehlen noch; deshalb ist dies
noch kein produktiv migrierter Finder.

Abhängigkeiten: **0 → 1 → 2a → 2b → 3 → 4 → 5**. Innerhalb jeder Etappe einen
vollständigen kleinen Ablauf demonstrieren, bevor weitere Fälle ergänzt werden.
Tests, Redaction, Fehlerverträge und Betriebsdokumentation gehören in die jeweilige
Etappe und werden nicht bis zum Schluss aufgeschoben.

## Bereits lesend festgestellt

- Vom Betreiber bestätigtes Flux-Repo: `/srv/dev/cluster/k3s-homelab-cluster`.
  Dieser Checkout ist die Bestandsquelle für die Integration; der neue Dienst
  wird getrennt in `/srv/dev/cluster/cluster-update-service` entwickelt.
  Repo-Pfad, erwartetes Remote und Branch werden konfiguriert; Remote und Branch
  sind vor der Integration noch zu verifizieren.
- Das Projekt enthält ein `.git`-Verzeichnis, das nicht als nutzbares Git-Repository
  initialisiert ist. Die geschützte Metadatenablage wurde nicht überschrieben.
- Lokales Python: 3.14.4; uv: 0.12.15. Die unterstützte Projekt-Pythonversion erst
  nach Dependency-Prüfung festschreiben.
- `hermes --print-runtime-command` nennt einen verwalteten Python-3.14.9-Interpreter
  und lädt den Quellpfad `/home/faba/.hermes/hermes-agent`. Das verifiziert den
  Launcherpfad, noch nicht den laufenden Gateway-Prozess oder seine API-Verträge.
- Der lokale Cluster-Einstieg `clusters/k3s-homelab/kustomization.yaml` bindet
  Flux-System, Infrastruktur, Apps und Monitoring ein. Parent-Patches und
  HelmReleases kommen im Repo vor. Der vollständige aktive Graph ist noch zu prüfen.
- Die bestehende Updater-Dokumentation bestätigt Katalogbindung, Dispatcher-/Claim-
  Prüfungen und die externe Route für vLLM, LiteLLM samt Datenbank und Intel-GPU.
- Die lokale LiteLLM-Dokumentation beschreibt getrennte Jev-Schnittstellen
  `/v1/systemone` und `/v1/decisions`. Der tatsächlich laufende Vertrag bleibt zu testen.

Das Flux-Remote (`git@github.com:FabianLiske/k3s-homelab-cluster.git`) und Branch
`main` wurden lesend verifiziert. Der aktive Preview-Scan verwendet einen
Commit-Archiv-Snapshot; fremde uncommittete Änderungen bleiben außen vor. Der Flux-
Checkout ist dirty und wurde nicht verändert. Live-Modellaufrufe sind auf
synthetische Vertragstests begrenzt: Jev erfolgreich, Qwen nach dem konfigurierten
Timeout ohne Antwort. Kanban-Schreibaktionen, Clusteränderungen und
Scheduleränderungen wurden nicht ausgeführt.

## Etappe 0 – Bestand, Verträge und Projektbasis

**Arbeit**

- Repo-/Clusteridentität, Branch, Flux-Roots, lokalen Datenträger und systemd-
  Userbetrieb einschließlich Hostabhängigkeiten lesend prüfen.
- Aktive Hermes-Runtime, Pluginregistrierung, atomare blocked-Ticketerstellung,
  Prioritätswerte, Idempotenz, Claim, Completion und Approval-Herkunft prüfen.
  Einen asynchronen Eskalationsvertrag für später dokumentieren.
- Bestehende `plan.py`, `registry.py`, `gitops.py`, `cluster.py`, `pipeline.py`
  und `routing.py` samt relevanten Tests auf wiederverwendbare Teile untersuchen.
  Keine direkte Einbettung von `cluster_update_execute({})` in den neuen Daemon.
- Repräsentative sanitierte Fixtures auswählen: einfaches Deployment,
  Mehrcontainer-/Init-Container-Dienst, StatefulSet/PV, HelmRelease, Parent-Patch,
  öffentlicher Ingress, nullskalierter Dienst und eigenes Image.
- `pyproject.toml`, `src/`-Layout, eigene `.venv`, `.python-version`, `uv.lock`,
  pytest, Ruff und Typechecker einrichten. Alle Pfade konfigurierbar halten.
- `docs/integration-contract.md`, Unterstützungsmatrix und `MIGRATION.md` beginnen.
  Nicht verifizierte Verträge ausdrücklich offen lassen; zuerst Fakes verwenden.

**Abnahme:** reproduzierbare Installation und Checks; jeder Integrationsvertrag
hat einen Nachweis oder einen konkret benannten offenen Prüfpunkt. Produktiver
Bestand unverändert. Kein unbekanntes Hermes-Flag als Implementierungsannahme.

## Etappe 1 – Dauerhafter Dienstkern

**Arbeit**

- Domain-IDs, kanonische Hashes, Jobzustände, Fehlercodes und striktes Configschema
  festlegen. Domain unabhängig von FastAPI und Hermes halten.
- SQLite-Repositories und nummerierte Migrationen einführen: zunächst Jobs,
  Schritte, Events, persistente Budgets und Idempotenz; weitere fachliche Tabellen
  mit den folgenden Etappen ergänzen. WAL, Foreign Keys, FULL-Durability und
  kurze Transaktionen über einen kontrollierten DB-Executor.
- Worker mit atomarem Claim, Lease/Heartbeat, Prozess-Lock, Backoff, Cancel,
  Wiederaufnahme und getrennten Parallelitätslimits bauen. Deduplikation aktiver
  Scans und dauerhafte Request-Idempotenz getrennt behandeln.
- FastAPI/Uvicorn über Unix-Socket, Client-/Bridge-Rollen und CLI-Client umsetzen.
  Zunächst Scan, Status, Job/Events, Report, Cancel, Doctor und Wartungsbefehle.
- Fake-Scan durch Queue, Worker und Report führen; API bleibt bei langsamen
  Aufgaben bedienbar. SIGTERM und Wiederanlauf ausdrücklich berücksichtigen.
- Backup/Restore sowie systemd-Service-/Timer-Vorlagen vorbereiten und validieren.
  Schemaänderungen als explizite Wartung behandeln.

**Abnahme:** gleichzeitige identische Requests ergeben einen aktiven Job;
abweichender Payload bei gleicher Idempotency-ID ergibt Konflikt. Angenommene
Jobs und verbrauchte Budgets überstehen Neustarts. Ein langsamer Fake blockiert
weder API noch Heartbeats. Restore in separatem State-Verzeichnis funktioniert.

## Etappe 2a – Aktives Inventar und Provenienz

**Arbeit**

- Git-/Kubernetes-Ports mit definierter Snapshotbasis implementieren. Vom
  verifizierten Flux-/Kustomize-Einstieg aus aktive Referenzen verfolgen.
- Effektive Ressourcen rendern und wirksame Versionsfelder auf Dokument,
  YAML-Pfad und Quellpin zurückführen. Parent-Overrides früh als Durchstich testen.
- Deployment, StatefulSet, DaemonSet, Job, CronJob, Pod und HelmRelease erkennen;
  Init-Container einbeziehen und Helm-Children nicht doppelt vorschlagen.
- Stabile Ressourcen-/Komponentenidentitäten, gemeinsame Quellpins und getrennte
  Repo-, Live- und Runtime-Beobachtungen persistieren.
- Lifecycle und Vollständigkeit je Scope berechnen. Fehlende Ressourcen nur bei
  ausreichendem Abwesenheitsnachweis retirieren; unmanaged und Drift sichtbar machen.
  Der read-only Live-Abgleich bindet Helm-Children an ihre Flux-HelmRelease-Labels,
  zeigt nicht zugeordnete Live-Workloads mit Identität, Image und Replikazustand und
  gleicht komponentenbegrenzte Scans gegen das vollständige Repo-Inventar ab.
- Expositionsgraph und belegte technische Bedeutung erfassen. Persönliche
  Bedeutung bleibt ein optionaler Override.
- Remote Bases, Substitutionen, SOPS und valuesFrom gemäß Unterstützungsmatrix
  behandeln; nicht auflösbare Fälle sichtbar blockieren, ohne Secrets zu entschlüsseln.
  Flux-HelmRelease-`valuesFrom` wird im Preview ohne Inhalte als ungelöste externe
  Konfiguration ausgewiesen.

**Abnahme:** eingebundener neuer Dienst wird automatisch erkannt, Archivkopie nicht;
Parent-Patch liefert den effektiven Pin und die richtige Quellstelle. Unvollständige
Snapshots erzeugen kein Fehl-Retirement. Nullskalierung bleibt erhalten.

## Etappe 2b – Versionen, Quellen und technische Preview

**Arbeit**

- VersionSource-/ReleaseSource-Verträge, deklarative SourceBindings und
  Evidence-Ablage mit Inhalts-Hash, Abrufzeit und Coverage umsetzen.
- Adapter schrittweise: Docker Hub, OCI/GHCR, Helm-HTTP-Index, Helm-OCI für
  öffentliche gebundene Repositories, GitHub-Releases/
  offizielle Changelogs und begrenzte HTML-/Feed-Quellen. Für GHSA-/CVE-IDs, die
  in gebundenen GitHub-Release-Notes stehen, ist ein begrenzter Lookup über
  GitHubs Advisory-API implementiert. Private OCI-Charts sowie Rangeauflösung
  bleiben sichtbare Coverage-Lücken.
- GitHub-Releaseabdeckung gegen die paginierten Git-Tags desselben gebundenen Repos
  prüfen; fehlende Releaseobjekte, leere Notes, ein nicht gefundener Zieltag und
  Budget-/Paginationende sind Evidenzlücken, keine vollständige Bewertung.
- Auth-Challenges, Redirectregeln, Pagination, Cache, Rate-Limits, persistente
  Cursor und Request-/Größenbudgets einbauen.
- SemVer-/CalVer-/Variantenregeln, konkrete Tags, Plattformnachweis und Trennung
  von neuester Version und zulässigem Ziel implementieren. Eigene Builds erhalten.
- Release-Spanne von belegter Baseline bis Ziel inklusive Zwischenreleases sammeln;
  gemischte Laufzeitversionen und fehlende Zuordnungen explizit darstellen.
- Inventar, Kandidaten, Lücken und Fehler als JSON-/Markdown-Preview ausgeben.

**Abnahme:** vollständiger deterministischer Scan durch API/CLI mit Fakes und
repräsentativen lesenden Quellen funktioniert. Fehler oder Budgetende erscheinen
als unvollständig; kein erfundenes „aktuell“, kein konstruierter Zieltag.
Diese technische Preview besitzt noch keine vollständige Modellpriorisierung.

## Etappe 3 – Belegte Bewertung und priorisierte Preview

**Arbeit**

- Versionierte Faktenpakete, Prompts, Qwen-Schemata und Chunk-Aggregation bauen.
  Screening ohne Shell-, Schreib- oder Browsertools; höchstens begrenzte Korrektur
  und definierte Evidenznachfrage innerhalb persistenter Budgets.
- Source-IDs, Quotes, Releases, Advisory-Zuordnung und Betroffenheit validieren.
  Fachliche Gegenbeispiele in einem versionierten Gold-Set erfassen.
- Jev über den verifizierten Decision-/System-One-Vertrag anbinden und Ausgaben
  auf getrennte Dimensionen für Dringlichkeit, Risiko und Security abbilden.
- Deterministische Regeln begrenzen Modellentscheidungen; fehlendes Jev ergibt
  pending oder ausdrücklich vorläufige Policy-Bewertung.
- Unveränderliche Proposal-Revisionen und getrennte Bewertungsrevisionen einführen.
  Quellenänderungen dürfen eine neue Bewertung, aber keine stille Zieländerung auslösen.
- Tokenverbrauch, Dauer, Korrekturen, Providerfehler und Kosten soweit verfügbar
  messen. Begrenzte Live-Vertragstests separat von Offline-Tests durchführen.

**Abnahme / erster Produktmeilenstein:** automatisch entdeckte Dienste liefern
belegte, priorisierte Updatevorschläge mit vollständigem Report oder sichtbaren
Lücken. Zwischenrelease-Security-Fixes gehen nicht verloren; unbelegte Claims
werden nicht bestätigt. Neustart und Providerausfall sind demonstriert.
Preview erzeugt keine Kanban-, Git- oder Cluster-Schreibaktionen. GPT bleibt aus.

## Etappe 4 – Hermes-Bridge und produktiver Finder

**Arbeit**

- Kleine Hermes-Integration für Scan, Status, Report und Neubewertung umsetzen.
- Outbox/Inbox mit Operations-ID, Ack, Replay-Schutz und Wiederabgleich bauen.
  Keine direkten Zugriffe des Daemons auf Hermes' interne Datenbank.
- Tickets atomar blocked anlegen; Priorität, Evidence, Unsicherheit und Report-ID
  direkt verfügbar machen. Bei verlorenem Ack vorhandene Karte wiederfinden.
- Bestehende Karten zuordnen, Legacy-Ziele erhalten, neue Bewertungen separat
  ergänzen und retired Vorschläge als obsolet behandeln.
- Legacy-Executor bleibt alleiniger Ausführungsbesitzer. Neu entdeckte, von ihm
  nicht unterstützte Dienste erhalten `execution_support=pending`.
- Preview-Vergleich, ersten Publish-Lauf und konkreten Cutover-/Rollbackablauf
  vorbereiten. Alten Cronjob und neuen Timer koordiniert umstellen, sobald die
  produktive Umstellung beauftragt ist.

**Aktuelle Bridge-Korrektur:** Ticket-Create/Edit/Obsolete übergeben das Zielboard
jetzt explizit als `--board cluster-updates`. Neue Karten setzen zusätzlich
`--assignee default` und `--workspace dir:<konfiguriertes Flux-Repo>`; damit greift
Hermes' Default-Workspace nicht versehentlich. CLI-Aufrufsyntax ist im lokalen
Hermes-Parser gegengeprüft und durch Fakes abgedeckt. Nach `hermes pm repair`
laufen die echte CLI und `kanban create --help`; kein Ticket-Create/Edit/Obsolete
wurde ausgelöst. Ein veralteter Resume-Versuch des separaten `cluster-updater`-
Gateways endete mit fehlendem `hermes_cli`, der Haupt-Gateway blieb aktiv.
Live-Ticketvertrag und Publish bleiben deaktiviert.

Die Bridge liest beim Publish das `cluster-updates`-Board über Hermes' JSON-CLI,
um vorhandene Legacy-Karten zuzuordnen. Ein live read-only Aufruf lieferte 36
Karten. Wiederverwendung verlangt eine stabile ID oder exakte Quellordner-Alias,
Image-Repository, Baseline und einen blockierten, noch nicht verknüpften
Kartenstatus. Mehrdeutige oder beanspruchte Treffer erzeugen keine zweite Karte;
der Outbox-Fehler bleibt sichtbar. Einzelne Image-Proposals tragen die bisherigen
`image_repository`-, `current_ref`- und `target_tag`-Felder in die aktualisierte
Karte weiter. Die Logik ist mit Fakes geprüft, aber wegen deaktiviertem Publish
noch nicht gegen echte Schreibaktionen verifiziert.

**Rate-Limit-Behandlung:** HTTP 429 der öffentlichen Quelladapter wird als
`source_rate_limited` mit begrenzter Retry-Zeit ausgewiesen. Numerisches und
HTTP-Datum-`Retry-After` werden berücksichtigt; fehlende/ungültige Werte nutzen
einen begrenzten Fallback. Adapter starten keinen Inline-Retry, bewahren bei
paginierten Registries den Fortsetzungscursor und der Quellen-Cache unterdrückt
Abrufe bis zur Retry-Zeit. Das gilt auch für den OCI-Bearer-Token-Endpunkt und
GitHub-Advisories; nach einem Advisory-429 werden weitere Advisory-Requests
dieses Laufs ausgelassen.

**Abnahme:** genau ein aktiver Finder-Zeitplan; keine doppelten Karten bei Retry;
kein Deployment durch Scan. Hermes-Ausfall verliert keine Ergebnisse. Laufende
Legacy-Zielbodies bleiben unverändert; alle Reports sind tatsächlich abrufbar.

## Etappe 5 – Kontrollierte Ausführung und begrenzte Reparatur

**Zusätzlich umgesetzt:** SQLite-Schema v5 speichert aktive Ausführung pro Proposal,
Revision, Hash, Ressourcen, Remote-Basis, Commit, Phase und Ereignisse. Start läuft
durch das lokale Freigabegate. Der Ledger verweigert Phasenwechsel ohne vollständige
Preflight- und Validierungsbelege sowie Remote-Head-/Rolloutbestätigung.
Ein Execution-Start verlangt eine im Bridge-Inbox-Pfad persistierte Approval-Zeile;
`planned`/`validated`/`committed` gleichen sie erneut gegen Revision, Hash, Ticket,
Quellevent, Ressourcen und Widerruf ab.
Commit-/Push-Helfer schreiben Phasen vor/nach dem
Remote-Effekt; mehrdeutiges Push-Ergebnis wird `reconciliation_required`, und ein
Restart kann gegen den beobachteten Remote-Head abgeglichen werden. Status ist über
API und Hermes-Read-only-Tool abrufbar. Bestehende Datenbanken benötigen die
explizite Backup-Migration. Die lokale Vorbereitungs-API, Execution-Worker und
gesonderter Publish-/Reconciliation-Aufruf sind implementiert, bleiben aber per
Servicekonfiguration deaktiviert. Die read-only Kubernetes-/Flux-Abfrage und
persistent wiederaufnehmbare, modellfreie Rollout-Beobachtung sind jetzt integriert.
Der vorgelagerte Cluster-Preflight mit Cluster-/UID-Baseline, Plattform-/Placement-/PV-
Prüfung, effektivem Rendernachweis und Helm-Kompatibilität hat jetzt ein fail-closed
Evidenzschema. Kubernetes-UID/Generation, Cluster-UID, Nodes, Flux-Owner und reine
Placementlogik sind lesbar. Ein lokaler Vorbereitungsablauf führt Approval-Gate,
Cluster-Preflight, exakte YAML-Patchplanung, erneutes Kustomize-Rendering,
Quellstellenverifikation und scoped lokalen Commit zusammen. Exakte OCI-Tagplattformen
werden unter persistiertem HTTP-Budget abgefragt; gebundene PVC/PV-Identität und
Node-Affinity werden gezielt read-only geprüft. StatefulSet-`volumeClaimTemplates`
werden zu PVCs aktiver Ordinale aufgelöst; zurückbehaltene Ordinale bleiben im
Storage-Snapshot. PVC/PV-/CSI-Treiber-/StorageClass-Fakten werden beim Publish erneut
read-only verglichen. Fehlende/unsupported Plattform-, CSI-,
HostPath-, Storage- oder Helmbelege blockieren. Die durable API-Anforderung verlangt
Idempotency-Key und bleibt mit `CLUSTER_UPDATES_EXECUTION_ENABLED` standardmäßig aus.
Sie führt lokale Vorbereitung und Commit aus. Ein separater Publish-Aufruf nutzt
Fast-Forward-Push und Remote-Reconciliation. Vor mutierenden Patch-/Commit-/Push-
Schritten prüft der Dienst die aktuelle Hermes-Kanban-Task-/`task_runs`-
Lease über eine SQLite-Verbindung mit `mode=ro` und `query_only=ON`; Laufstatus,
  Profil, Lock und Ablaufzeit müssen zum genehmigten Ticket passen. Der Live-
  Kanban-DB-Pfad ist konfiguriert; Schema und drei unbeanspruchte blockierte Karten
  wurden read-only verifiziert. Gateway-Profil, Push und Pilot bleiben gesperrt.
Execution-Starts verlangen jetzt zusätzlich ein persistiertes Hermes-Bridge-Approval;
Ledger-Übergänge zu `planned`, `validated` und `committed` blockieren bei fehlender,
widerrufener oder abweichender gespeicherter Freigabe. Schema v6 speichert für
einmalige Qwen-Reparaturanalysen begrenzte Diagnosekontexte getrennt von den
öffentlich abrufbaren Job-Scope-Daten; Schema v7 reserviert den einmaligen
Qwen-Reparaturversuch und sein Tagesbudget atomar. Schema v8 ergänzt den
entsprechenden Einmalversuch für GPT-Eskalationen, sodass Lease-Recovery keinen
zweiten Providerrequest startet.

**Arbeit**

- Execution-Ports aus bestehender Pipeline extrahieren; dynamische Provenienz
  ersetzt Katalogpflicht. Approval, Revision, Zielhash, Scope und Claim technisch
  vor Mutationen prüfen. Pro Karte genau einen Executor zulassen.
- Verwalteten Git-Clone/Worktrees, eng begrenzte Patches, Commit-Trailer und
  Konkurrenzprüfung vor normalem Push umsetzen.
- Plattform-/Placement-/PV-Prüfungen, Rendering und Rollout-Watcher portieren.
  Remote-Commit, Flux-Revision und tatsächliche Ziel-Pods gemeinsam prüfen.
- Crash nach Commit/Push durch externen Zustandsabgleich behandeln; unklarer
  Effekt wird `reconciliation_required`. Cancel nach Push bedeutet kein Rollback.
- Begrenzten Qwen-Reparaturpfad mit dienstbezogenen Tools hinzufügen. GPT nur
  nach relevantem belegtem Scheitern über Hermes, mit überprüfter Route und Budget.
- Bestehende externe Inference-Sonderroute bis zum Nachweis gleichwertiger
  Absicherung erhalten. Watcher muss ohne Qwen/LiteLLM weiterlaufen.

**Abnahme:** lokale Git-Integrationstests und Fault Injection zeigen keine doppelte
Ausführung, keine Scope-Ausweitung und korrekte Recovery nach Push. Danach ein
konkret freigegebenes Pilotupdate. Keine pauschalen Daten-/Storage-Rollbacks.

## Zentrale Entwicklungsrisiken und frühe Nachweise

| Risiko | Früher Nachweis / Behandlung |
| --- | --- |
| Gerenderte Version hat keine eindeutige Editstelle | Parent-Patch-Fixture in 2a; unsupported sichtbar, Ausführung gesperrt |
| Hermes-Vertrag weicht vom Design ab | Runtime-Vertrag in 0 prüfen; atomare blocked-Erstellung als Publish-Voraussetzung |
| Crash zwischen externem Effekt und lokaler Bestätigung | Operations-IDs, Reconciliation und Fault Injection ab erster Integration |
| Quelle/Budget deckt Versionsspanne nicht ab | Coverage und Cursor im Datenmodell; partial statt falschem Vollständigkeitsstatus |
| Quote korrekt, Security-Schlussfolgerung falsch | Gold-Set mit Negation, falschem Produkt und nicht betroffenem Versionsbereich |
| Wiederholte Requests umgehen Modellbudgets | Persistente Verbrauchsgrenzen über einzelne Jobs hinaus und Cachebindung |
| Legacy und neuer Executor konkurrieren | Eindeutiger Besitzer und gemeinsamer verifizierter Claim-Vertrag vor Etappe 5 |

## Tatsächlicher Stand und offene Abnahme

- Etappe 0: Repo-Identität, Flux-Roots, bestehender Executor und dokumentierte
  Hermes-/Jev-Hinweise geprüft. Tatsächliche laufende Providerverträge und der
  Hermes-Produktivkanal bleiben offen.
- Etappe 1: Paket, versionierte streng geprüfte YAML-Konfiguration mit Environment-
  Overrides, SQLite, Jobs/Events/Idempotenz, API/UDS, CLI,
  Prozess-Lock, systemd-Vorlagen, versionierte Schema-Checksummen, Cache,
  persistente Tagesbudgets, validierter Restore in ein neues State-Verzeichnis
  und explizite Migration mit Vorab-Backup umgesetzt. Kein separater DB-Executor,
  oder Mehrprozess-Leaseprotokoll. Die lokale API unterscheidet Client-Token und
  Bridge-Token; der Userdienst erzwingt den privaten Client-Token. Ohne
  konfigurierten Client-Token bleibt die owner-only Socket-Kompatibilität. Der
  einzelne Service-Worker erneuert seine Lease per Heartbeat; abgelaufene Jobs
  werden beim nächsten Claim wieder aufgenommen.
- Etappe 2a: Commit-Snapshot, aktive Flux-Roots, Workloads, HelmReleases, optionale
  Livebeobachtung, Ingress-/Service-Zuordnung, Quellenpfadmapping und Lifecycle-
  Merge umgesetzt. Ein echter Quellbaum-Check ordnete 69/71 Pins eindeutig aktiven
  Dateien zu; zwei bleiben unsupported/ambiguous. Proposal-Scopes enthalten nun
  stabile Identitäten der gerenderten Kubernetes-Ressourcen (API-Version, Typ,
  Namespace, Name); Freigaben werden exakt dagegen geprüft. Retirement erfolgt nur nach
  vollständigem Repo-Render. Read-only Clusterabgleich erkennt nun auch
  HelmReleases und bindet markierte Helm-Children zu; nicht direkt zugeordnete
  Live-Workloads erscheinen mit Identität, Image und Replikazustand. Der Abgleich
  erfolgt bei komponentenbegrenzten Scans weiterhin gegen alle 64 Repo-Komponenten.
  Nicht gelabelte chart-/controllererzeugte Ressourcen bleiben sichtbar, aber ohne
  bestätigte Zuordnung. Helm-`valuesFrom` wird nur strukturell als ungelöste externe
  Konfiguration ausgewiesen; Chart-Expansion, Remote-Bases/Substitutionen und
  separate Snapshottabellen fehlen.
  Die beiden fehlenden lokalen Zuordnungen sind MetalLB `speaker`/`controller` aus
  `github.com/metallb/metallb/config/native?ref=v0.15.2`; diese Remote-Base-Herkunft
  wird nun explizit ausgegeben, bleibt aber wegen gemeinsamem Base-Pin ausführungs-gesperrt.
  Ein isolierter Probe-Scan am 2026-11-09 konnte den Root `infrastructure/controllers`
  wegen der nicht erreichbaren MetalLB-Remote-Base nicht rendern und meldete 54
  Komponenten plus den Coverage-Fehler; er ist kein vollständiger Inventarlauf.
  Im anschließenden Read-only-Lauf mit freigegebenem öffentlichem Netz wurden auf
  derselben `main`-Revision alle sechs Roots und 64 Komponenten ohne Renderfehler
  bestätigt. Gemeinsame aktive YAML-Pins listen jetzt alle betroffenen
  Komponenten/Ressourcen in Preview und Hermes-Ticket; ihre Einzel-Ausführung
  bleibt bis zur koordinierten Mehrressourcen-Freigabe gesperrt. Er ließ
  Qwen/Clusterzugriff aus und erhielt 52 fehlerhafte oder
  unvollständige Registry-Bindungen; 6 HelmReleases wurden erkannt, davon vier
  vollständige Indexantworten, ein HTTP-Fehler und ein nicht vergleichbarer `*`-Pin.
- Etappe 2b: Docker-Hub, begrenztes OCI, Helm-HTTP-Index, begrenzte Helm-OCI-
  Tagabfrage und GitHub-Releases sowie
  Cache/Host-Allowlist und harte Antwortgrößenlimits umgesetzt. Paginationscursor
  für GitHub-Releases sowie Docker-Hub-/OCI-Tags werden in SQLite dauerhaft
  gespeichert und nach
  vollständigem Abruf gelöscht; partielle Cursorantworten sind sofort erneut
  abrufbar. Taglisten holen maximal zwei Seiten pro Scan und setzen einen an
  Registry/Repository/Baseline gebundenen Cursor bis maximal 100 Seiten fort;
  Cursorgröße und Taglänge sind begrenzt. OCI-Helm-Tagabfragen unterstützen nun
  öffentliche allowlisted HelmRepository-OCI-Quellen, Inline-OCIRepository und
  `chartRef` mit exaktem numerischem Ref inklusive Versionspräfix/-suffix; private OCI-Credentials,
  SemVer-Ranges und Chart-Rendering
  bleiben offen. Der gebundene OCI-Hostsatz wird auch direkt vom OCI-Adapter
  erzwungen und enthält zusätzlich GitLabs
  `registry.gitlab.com` mit ausschließlich dafür erlaubtem JWT-Realm
  `gitlab.com/jwt/auth` und Stirling PDFs `docker.stirlingpdf.com`; Tag-,
  Manifest- und Plattformzugriffe sind durch Fake-Responses geprüft. Wegen des
  ausgeschöpften HTTP-Tagesbudgets ist der Live-Abruf noch nicht bestätigt.
  Vollständige Varianten- und Plattformprüfung,
  breite Advisory-Abdeckung und zuverlässige vollständige Release-Spanne fehlen.
  Ein bounded HTML-/RSS-/Atom-Adapter ist an eine explizit kuratierte curl-
  Changelogquelle angeschlossen. Er übernimmt nur Versionen, die zusätzlich im
  gebundenen GitHub-Tagbestand stehen, erhält URLs/Hashes und meldet unbekannte
  History-Coverage sowie Text-/Eintragslimits; ungebundene URLs werden nicht
  abgerufen. GitHub-Releases werden nun gegen die
  paginierten Versionstags des gebundenen Repos geprüft; fehlende Releaseeinträge,
  leere Notes, unbekannter Zieltag und nicht vollständige Pagination blockieren das
  Qwen-/Jev-Assessment. Jeder paginierte GitHub-Request verbraucht das persistente
  HTTP-Budget. Docker-Hub-Paginierung sowie OCI-Tag-, Token-, Manifest- und Blob-
  Requests reservieren ebenfalls je tatsächlichem HTTP-Aufruf ein persistentes
  Budget. Ein realer Resume-Test nach Service-Neustart lief denselben
  `paperless-broker`-Preview zweimal: Redis rückte von Seite 2 auf Seite 4 vor
  (Cursor zu Seite 5), BusyBox erreichte vollständige Abdeckung auf Seite 3 und
  lieferte Ziel `1.38.0` gegenüber `1.28`. Beide Läufe verbrauchten 12 weitere
  HTTP-Requests; Modellbudget, Board und Cluster blieben unverändert. Der aktuelle
  lesende Scan des Commits `e0bc3825aa2249e7e3986f0e86b92512c4d35856`
  fand sechs Flux-Roots, 64 Komponenten und sechs Imagevorschläge; alle sechs
  Assessments bleiben wegen fehlender oder partieller Release-Evidence pending.
  Die Coverage bleibt wegen 24 partiellen
  Taglisten, 24 unvergleichbaren Tags, zwei nicht erlaubten Registries sowie
  je einem HTTP- und Quellenfehler teilweise.
  Die inzwischen installierte User-Unit lief zusätzlich eine aktuelle volle Preview
  und drei komponentenbegrenzte Evidenceprüfungen. Exakt kuratierte Zuordnungen für
  Intel GPU Plugin, curlimages/curl und Prometheus Node Exporter lieferten verifizierte
  Upstreambindungen und vollständige Release-/Tagabdeckung; falsche oder fehlende
  OCI-Labels bleiben gesperrt. Die Service-Env verweist jetzt auf den dedizierten
  Cluster-Updater-Key und konfiguriert Qwen/Jev. Ein synthetischer Jev-Liveaufruf
  lieferte valide Kategorien; Qwen wurde mit 180 und 60 Sekunden Timeout ohne Antwort
  beendet. Der Qwen-Livevertrag und produktive Assessment-Läufe bleiben offen.
- Etappe 3: Qwen-/Jev-Adapter, Evidence-Quote-Checks, größenbegrenztes Chunking
  mit validierter Aggregation, eine budgetierte Schema-Korrektur je Chunk,
  Policy-Grenzen, persistente Aufrufbudgets und syntaktische Prüfung, dass Qwen
  nur advisory IDs aus den bereitgestellten Quellen referenziert, vorhanden.
  `no_indication` wird
  von fehlender Evidence getrennt; unvollständige Coverage bleibt fail-closed,
  bewahrt aber ein verifiziertes, anwendbares Security-Finding als `possible`
  bei gleichzeitig partieller Gesamtevidenz.
  Qwen- und Jev-Anfragen sind vor dem Versand zusätzlich auf 250 KB begrenzt.
  Eine dauerhafte Proposal-Neubewertung erzwingt Qwen/Jev erneut innerhalb des
  persistenten Tagesbudgets und speichert eine eigene Assessment-Revision. Das
  Ergebnis wird nur bei unverändertem Proposal-Zielhash und unverändertem
  `assessment_input_hash` als Overlay verwendet. Der Input-Fingerprint bindet
  Quelleninhalte, Version-/Release-/Advisory-Evidence sowie Prompt-, Schema-,
  Jev-Fragen- und Policyrevision; neue Evidence verwirft alte Assessments.
  Assessments persistieren nun in den Reports außerdem die gemessene Qwen-/Jev-
  Dauer sowie verfügbare Qwen-Tokenzahlen und Korrekturversuche; fehlgeschlagene
  Requests werden als tatsächliche Versuche gezählt. Qwen-Ausgaben sind nun auf
  1.800 Tokens begrenzt; Denkmodus ist für Qwen3 über den vLLM-Requestparameter
  deaktiviert, JSON-Modus ist aktiv und die erlaubten Kategorien explizit begrenzt.
  Unzitierte `affected_range_text`-Angaben werden abgewiesen; eine generische
  `[CHANGE]`-Zeile zählt nicht als Breaking Change. Der synthetische Gold-Fall
  besteht live in 11,8 Sekunden. Ein integrierter Node-Exporter-Langfall bestand
  mit sechs validierten Findings nach einer Korrektur in rund 100 Sekunden; Jev
  kategorisierte in rund 3 Sekunden. Ein früherer voller Preview bewertete 6 von 14
  Vorschlägen vollständig; nicht gebundene oder unvollständige Quellen bleiben
  sichtbar pending.
  Ein versioniertes synthetisches Gold-Set enthält jetzt sieben Fälle für
  Zwischenrelease-Sicherheitsfixes, unbekannte Betroffenheit, dokumentierte
  Migration, optionale Feature-Releases, unvollständige Release-Coverage, nicht
  anwendbare Security-Fixes, normale Bugfixes ohne Security-Evidenz sowie positive
  Security-Findings trotz `no_indication` und partieller Coverage. Es prüft Quote-/
  Source-Validierung und deterministische Policy-Grenzen. Der
  explizite `--live`-Vertragstest führt höchstens einen Qwen- und einen Jev-Call
  aus. Ein synthetischer Jev-Request mit dediziertem Key und `/v1/systemone` lieferte
  valide Wahrscheinlichkeiten und Kategorien. Der read-only Modellkatalog listet
  Qwen und Jev; Readiness ist erreichbar. Ein synthetischer Qwen-Request mit dem
  dedizierten Key lief dennoch nach 60 Sekunden in einen Timeout (ein vorheriger
  Versuch endete nach 180 Sekunden); keine Usage-Metrik wurde geliefert. HTTP-Status
  von Jev wird nun in Assessmentfehlern erhalten, und Qwen-Timeouts zählen im Report
  als tatsächlicher Requestversuch. Jev ist live verifiziert, Qwen-, Gold-Set-
  Fachvalidierung und vollständige Priorisierung bleiben offen.
- Etappe 4: Publish-Outbox-Producer, idempotenter Hermes-CLI-Consumer, Retry,
  Remote-Ticket-ID, Approval-Hash-/Ressourcenscope-Prüfung und persistierte
  Approval-Revocation sowie ein read-only Hermes-Tooladapter für Preview, Status
  und Reports vorhanden; Plugin und globales CLI-Toolset sind konfiguriert.
  Ein isolierter Hermes-Plugin-Validator bestätigt Manifest, Sicherheitsprüfung
  sowie die Registrierung von sieben Tools und des Dispatch-Hooks; der Validator
  läuft ohne Warnungen. Der Boardpfad nutzt Hermes' gemeinsame Default-Home-API,
  `HERMES_KANBAN_HOME`-/`HERMES_KANBAN_DB`-Overrides und das dokumentierte
  Boardverzeichnis statt `hermes_cli.kanban_db`. Der bestehende Haupt-Gateway
  hat den Plugin-Code per `reload-plugins`-Control-Socket geladen; read-only RPCs
  bestätigen sieben Service-Tools und den Dispatch-Hook im Toolset. Die Tools gelten
  für neue Sessions. Das separate Profil `cluster-updater` ist `standalone: true`
  und wird von diesem Gateway nicht bedient (Details in
  `docs/integration-contract.md`). Ticket- und Approval-Liveverträge bleiben offen.
  Eine
  abgeschlossene Neubewertung aktualisiert ein existierendes unfreigegebenes
  Blocked-Ticket per idempotenter Outbox und erhält Ticket-ID sowie Blockstatus.
  Ein vollständiger Publish-Scan markiert ein retired Proposal über eine separate
  idempotente Outbox-Aktion sichtbar als `OBSOLET`, wenn das zugehörige Ticket
  erfolgreich angelegt, weiterhin unfreigegeben und read-only als unbeansprucht
  blocked verifiziert wurde; Status und Priorität bleiben erhalten.
  Blocked-Tickets
  enthalten jetzt validierte Findings, Release-Abdeckung, konfigurierte Exposition,
  externe Erreichbarkeitsunsicherheit, technische Stateful-Hinweise und Assessment-
  Unsicherheiten zusammen mit Ziel, Hash, Priorität und Quellenlinks. Die Bedeutung
  wird außerhalb belegter Stateful-Eigenschaften ausdrücklich als nicht bewertet
  ausgewiesen. Der bestehende
  `cluster-updater`-Hook sperrt dort weiterhin alle Tools außer
  `cluster_update_execute({})`. Ein authentifizierter Hermes-Unblock-Endpunkt löst
  die Remote-Ticket-ID eindeutig auf das aktuelle Proposal auf und dedupliziert die
  Freigabe über stabile Hermes-Ereignis-ID/Zeit. Der Plugin-Forwarder ist vorbereitet
  und nutzt den vorhandenen `on_kanban_dispatch_tick`-Hook zum read-only Polling
  des persistierten Hermes-Ereignislogs. Der profilgebundene Cursor wird bei
  fehlgeschlagener Zustellung nicht vorgezogen; der Erststart ignoriert alte
  Unblocks. Ein zusätzlicher Hermes-Core-Hook wurde von der Sandbox-Prüfung
  abgelehnt und nicht angewendet; die vorhandene Observer-API ersetzt ihn ohne
  Hermes-Dateiänderung. Publish und Bridge sind aus. Ein read-only Hermes-CLI-
  Boardabruf lief live und las 36 Karten; der separate `cluster-updater`-Gateway-
  Resume scheiterte mit `ModuleNotFoundError: hermes_cli`. Ticket-Create/Edit,
  Priorität und Approval bleiben live unbestätigt. Jev `/v1/systemone` ist live
  bestätigt; Qwen-Gold-Fall und Node-Exporter-Langfall bestehen, spätere Trilium-
  und XPUM-Ausgaben blieben fail-closed pending. Der Userdienst lieferte jetzt eine aktuelle partielle
  Preview; der Inventarvergleich gegen den bestehenden Finder-Katalog ist
  inzwischen durchgeführt: alle 34 explizit benannten Runtime-Ressourcen sind
  abgedeckt (6 direkte Repo-Ressourcen, 11 gruppierte Helm-Children, 17
  Live-only/controllergenerierte Ressourcen, 0 fehlende Identitäten). Das belegt
  Identitätsabdeckung, aber keine vollständige semantische Gleichheit der Finder.
  Die geprüfte Service-Unit ist im User-systemd installiert, aktiv und enabled; der
  tägliche Timer blieb unberührt. Die echte Scan-ID
  `414426fb-6786-4cff-b5b6-af7bca4890f2` renderte alle sechs Roots und 64
  Komponenten, erzeugte sechs Vorschläge und meldete `partial`; fünf Vorschläge
  warten auf Source-Binding und einer auf Release-Evidence. Nach einem Unit-Restart
  blieb derselbe Report vollständig abrufbar. Das Modellbudget blieb unberührt;
  nur 118 HTTP-Quellenrequests wurden verbraucht.
- Etappe 5: Vollständige kontrollierte Ausführung und begrenzte Reparatur sind
  nicht abgenommen. Ein Teilpfad für lokale Vorbereitung, Commit und getrennten
  Publish ist implementiert; automatische Clusteränderungen und Patchanwendung
  bleiben deaktiviert. Eine durable read-only Qwen-Reparaturanalyse mit optionaler
  Quellvalidierung ist angebunden. Die optionale GPT-Eskalation ist ein eigener,
  authentifizierter Job nach `invalid_output`, mit erneutem Freigabe-/Hashabgleich
  und persistentem Tagesbudget. Der Hermes-Adapter setzt `--safe-mode`, eine
  explizit leere Toolset-Liste und einen einzelnen Codex-Turn; ein Prozess-Timeout,
  Stream, Toolverwendung und Evidenzreferenzen werden geprüft. Der frühere
  No-Tools-Sentinel war in Hermes ungültig und das Profil fehlte; die tatsächliche
  CLI-Prüfung deckte beide Lücken auf. Eine synthetische Live-Eskalation ist nun
  bestätigt, der Service-Eskalationsjob bleibt standardmäßig deaktiviert.
  `hermes --version` am 10:14 CET versuchte die Hermes-eigene
  Wiederaufnahme des pausierten `cluster-updater`-Gateways; der Start scheiterte
  weiterhin am fehlenden `hermes_cli`-Modul. Haupt-Gateway und Service blieben
  aktiv. Ein Liveaufruf über die CLI ist deshalb bis zur Runtime-Reparatur gesperrt.
  Vorhanden sind ein fail-closed Freigabegate, ein kommentarerhaltender
  YAML-Patchplaner, isolierte Worktrees, scoped lokale Commits und ein Fast-Forward-
  Pushadapter mit Remote-Baseline-, Live-Claim- und Post-Push-Prüfung. Lokale
  Vorbereitung und ein separater Publish-/Reconciliation-Aufruf sind an API/CLI
  angebunden; alle Execution-Aufrufe bleiben standardmäßig aus und der
  Produktivstatus unverändert. Die schreibenden Execution-API-Routen verlangen
  zusätzlich den Bridge-Token; der CLI-Client reicht ihn weiter.
  Der Finder markiert nur unterstützte Workloadarten mit eindeutiger aktiver
  Quellstelle als `execution_support=ready`; fehlende Provenienz/Strategie bleibt
  gesperrt. Der aktuelle Scan ist dennoch wegen partieller Release-Evidence nicht
  ausführbar. Legacy bleibt alleiniger produktiver Executor. Keine Ausführung wird
  ohne vollständige Quellprovenienz, verifizierte Hermes-Freigabe und expliziten
  Pilotauftrag aktiviert. Die durable API-Anforderung ist an einen eigenen Worker
  für Preflight, Patch, Zielrender und lokalen Commit angeschlossen. Sie verlangt
  zusätzlich Idempotency-Key, Bridge-Freigabe, Bridge-Authentifizierung,
  read-only Clusterkontext und erwartete Cluster-UID; sie bleibt standardmäßig
  deaktiviert. Der Worker pusht nicht; ein separater authentifizierter
  Publish-Aufruf verwendet Fast-Forward-Push plus Remote-Reconciliation.
  Der getrennte Publish-Aufruf gleicht vor dem Push nun Cluster-UID, Node-Fakten,
  Ressourcen-UID/Generation, Flux-Owner/Revision und gebundene PVC/PV-Identitäten
  gegen den gespeicherten Preflight-Snapshot ab; CSI-PVs binden zusätzlich den
  CSIDriver und StorageClass-Provisioner samt UID/ResourceVersion. Abweichungen
  gehen in `needs_input`, bevor ein Push versucht wird. Eine vollständige
  CSI-Kompatibilitätsbewertung für Updates am Storage-Controller und Helm-
  Kompatibilitätsevidenz fehlen; der Kanban-DB-Pfad ist read-only verifiziert,
  Gateway-Profil und Pilot fehlen.
  Bei bestätigtem Rollout-Problem stellt ein Bridge-authentifizierter, read-only
  Diagnose-Endpoint redigierte Events, begrenzte Logs und redigierte Dateien aus
  dem exakt genehmigten Execution-Worktree bereit; Cluster-UID und Approval werden
  vor/nach dem Zugriff geprüft. Traversal/Symlinks und zu große Quelldateien werden
  abgewiesen. Hermes kann eine einmalige Analyse als dauerhaften Job anfordern.
  Der Worker bindet den Diagnosekontext an Execution/Proposal-Hash, prüft die
  aktuelle Freigabe erneut, reserviert persistent ein Tagesbudget und validiert
  Evidenzreferenzen. Qwen kann optionale Versionsvorschläge nur für exakt
  freigegebene Quellpins und vollständige Registry-Kandidaten liefern. Die
  Quellvalidierung plant den Scalarwechsel im Arbeitsspeicher, schreibt und rendert
  aber nicht. Eine einmalige GPT-Eskalation nach ungültiger Qwen-Ausgabe ist als
  authentifizierter, budgetierter Job mit Hermes/Codex-Adapter implementiert und
  standardmäßig deaktiviert; Live-Runtime und Modellroute sind unbestätigt.

Die Offline-Suite bestand zuletzt mit 295 Tests. Ruff-Lint/-Format für `src`,
`tests` und `tools`, Mypy einschließlich untypisierter Funktionen, Compileall,
`uv lock --check --offline` und der Offline-sdist-/Wheel-Build waren erfolgreich.
Der synthetische Qwen-Gold-Fall und der integrierte Node-Exporter-Langfall bestehen live; spätere
Trilium- und XPUM-Komponentenläufe wurden wegen ungültiger Qwen-Ausgaben fail-closed
pending. Jev `/v1/systemone` ist synthetisch live bestätigt. Calibre-Web-Automated
und XPUM sind nun exakt an ihre offiziellen Upstreams gebunden; Trilium Release-
und Tag-Coverage ist vollständig. Calibre bleibt wegen fehlender Release-Evidence
für den BusyBox-Zieltag pending, Paperless wegen zweier GHSA-API-404-Antworten.
Die Policy protokolliert inzwischen deterministische Anpassungen samt Regel-ID und
Vorher-/Nachherwert, weist technische Kontextregeln als Entscheidungsstützen aus
und bindet `target_verified` an vollständige Release-Coverage plus exakten Zieltag.
Die Policy-Revision ist Teil des Assessment-Fingerprints; der Dienst wurde mit
dieser Änderung neu gestartet und meldet `database=ready`.
Live-Ticketanlage/-änderung, Approval-Bridge, produktive Execution und Cutover
wurden nicht ausgeführt.

Der aktuelle vollständige Flux-Preview umfasst sechs Roots und 64 Komponenten.
Seine 15 Proposal-Einträge bestehen aus 7 aktiven Vorschlägen (1 vollständig,
4 pending Release-Evidence, 2 pending Assessment), 7 `candidate_set_unconfirmed`
Vorschlägen und 1 `not_in_current_candidate_set`-Eintrag. Die sieben
unbestätigten Kandidatenmengen bleiben erhalten, weil die Tagesbudgets die
Versionsabdeckung nicht vollständig ermitteln konnten; sie werden nicht als
veraltet oder abgeschlossen ausgegeben. Der Live-Abgleich lieferte 266
Ressourcen, ordnete 64/64 Komponenten zu und listete 24 zusätzliche Workloads.
Die aktuelle kombinierte Calibre-Änderung wartet auf BusyBox-Release-Evidence
für `1.38.0`. Die Läufe bestätigten
Calibre-Web-Automated, XPUM und Docker Official BusyBox als exakt gebundene Quellen
sowie Triliums vollständige Release-Coverage. Offene Release-/Advisory-Lücken und
ungültige Qwen-Antworten bleiben fail-closed. Laufzeitbudgets und Detailstatus
stehen in `docs/operations.md`.

Um 10:47 CET wurde der Live-Status erneut read-only geprüft: Dienst und Datenbank
sind bereit, der letzte Scan `ec641386-3de6-417b-84be-4708ad4cd702` bleibt
`partial`; es gibt keine aktiven Jobs oder Ausführungen. HTTP-Quellenbudget
(500/500) und Qwen-Budget (24/24) sind ausgeschöpft. Der gespeicherte Report
enthält 15 Vorschläge: fünf vollständige Assessments, sieben mit ausstehender
Release-Evidence, zwei mit ausstehendem Assessment und eines mit ausstehender
Advisory-Evidence. Es wurde kein neuer Scan gestartet. Der Offline-sdist-/Wheel-
Build wurde erfolgreich abgeschlossen und seine Artefakte wurden entfernt.

Um 10:53 CET wurden Hermes-Profile read-only erneut geprüft: Hermes Agent 0.23.0
und das `default`-Gateway sind erreichbar; `cluster-updater` bleibt als
`standalone: true` inaktiv. Die Pluginliste bestätigt `cluster-update-service`
im aktiven `default`-Profil und nur `cluster-update-runner` im Executor-Profil.
Der frühere `hermes_cli`-Importfehler trat bei diesen Status-/Auflistungsbefehlen
nicht erneut auf. Der Executor wurde nicht gestartet; Ausführung und Approval-
Dispatch bleiben daher live unbestätigt.

Um 10:56 CET wurde die Kanban-Datenbank zusätzlich read-only abgefragt: 39
`cluster-updater`-Aufgaben sind `blocked`, eine `done` und eine `archived`; die
einzige Aufgabe im Board `cluster-updates` ist `blocked`. Aktive Task- und Run-
Claims gibt es nicht. Ein Gatewaystart wurde trotzdem nicht ausgelöst; der
profilgebundene Dispatcher und seine Freigabeaufnahme müssen live verifiziert
werden, bevor der Executor in Betrieb geht.

Um 11:03 CET wurde das Hermes-Report-Tool verbessert: Es kann Berichte bis 1 MiB
begrenzt abrufen, kompaktierte Werkzeugausgabe bleibt auf 64 KB begrenzt. Ein
Live-Aufruf des gespeicherten Reports liefert jetzt 64 Komponenten und 15
Vorschläge in 41.660 Bytes statt `response_too_large`; das Status-Tool bestätigt
weiter `database=ready` ohne aktive Jobs/Executions. Neu hinzugekommen ist ein
Test für das größere, weiterhin harte Antwortlimit. Die vollständige Suite besteht
mit 296 Tests; Ruff, Ruff-Format, Mypy (38 Module), Compileall,
`uv lock --check --offline` und der Offline-sdist-/Wheel-Build sind erfolgreich.
Die generierten Buildartefakte wurden entfernt. Um 11:05 CET meldete Hermes'
Control-Socket `reloaded=true`, `cluster-update-service` mit sieben Werkzeugen
und `on_kanban_dispatch_tick` sowie zwei neu verdrahtete Adapter. Die Tools gelten
für neue Sessions; es wurden keine Scans, Tickets oder Ausführungen gestartet.

Um 11:10 CET wurde Hermes' echter Kanban-CLI-Vertrag auf einem Wegwerf-Board in
`/tmp` geprüft: blockiertes Ticket mit Priorität/Idempotency-Key angelegt,
denselben Create-Aufruf wiederholt (gleiche Karten-ID), danach Titel/Body/Priorität
geändert und den Status `blocked` bestätigt. Das Board enthielt eine Karte und
keine Runs und wurde danach gelöscht. Produktives Publish und Freigabe-Event
bleiben davon unberührt und weiterhin offen.

Um 11:20 CET wurde zusätzlich der vollständige Service-Outbox-Consumer gegen
Hermes' echte CLI auf einem isolierten Wegwerf-Board geprüft. Ein synthetischer
Create-Eintrag wurde als `succeeded` quittiert; die gespeicherte Remote-ID zeigte
auf ein blockiertes Ticket mit Priorität 2, Report-ID im Body und null Runs. Der
erste Isolationsversuch hatte die temporären Variablen nicht an den Worker
vererbt und dadurch kurzzeitig ein Testticket im Produktivboard erstellt. Es
hatte weder Claim noch Run, wurde archiviert und dauerhaft gelöscht. Die
Nachprüfung bestätigte 42 Produktivaufgaben, keine Test-ID, `database=ready` und
eine leere Outbox. Das Contract-Skript pinnt jetzt die temporäre Hermes-Datenbank
auch für den Worker. Die 296 Tests sowie Ruff, Ruff-Format, Mypy, Compileall,
Offline-Lockprüfung und Offline-Paketbuild sind erfolgreich. Produktives Publish,
Approval-Event, Scheduler und Executor bleiben deaktiviert bzw. unbestätigt.

Um 11:30 CET wurden die lokalen Abnahmen erneut ausgeführt: 296 Tests bestanden,
Ruff, Format für Quellcode/Tests/Tools, Mypy (38 Module) und Compileall bestanden.
Auch `systemd-analyze verify` akzeptierte die drei User-Unit-Vorlagen; nur eine
systemweite Altoption aus `system-xfs_scrub.slice` wurde als ignoriert gemeldet.
Der projektweite Formatcheck hatte zuvor zusätzlich eine überflüssige Leerzeile
im Design-Dokument markiert; sie wurde entfernt. Offline-Lockprüfung sowie
sdist-/Wheel-Build waren erfolgreich; Buildartefakte wurden entfernt.

Um 11:35 CET kam ein Regressionstest für `/v1/bridge/hermes-unblocked` hinzu.
Er legt ein vollständiges Proposal und eine erfolgreich verknüpfte Outbox-Karte
im isolierten State an, sendet den synthetischen Dispatch-Verweis mit und ohne
Bridge-Token und bestätigt danach die persistierte Approval mit Ticket-ID,
Source-Event und unverändertem Ressourcen-Scope. Wiederholung desselben Events
ist idempotent. Der Test besteht; er deckt den Servicepfad ab, nicht den
Dispatch aus dem laufenden Hermes-Gateway.

Um 11:37 CET bestand die vollständige Suite mit nun 297 Tests. Ruff-Lint und
projektweiter Formatcheck, Mypy (38 Module), Compileall, Offline-Lockprüfung
sowie Offline-sdist-/Wheel-Build bestanden erneut; Buildartefakte sind entfernt.

Um 11:40 CET wurde der dispatchbezogene Integrationstest erweitert: Er legt einen
Hermes-Schema-kompatiblen `unblocked`-Event in einer temporären Eventdatenbank ab,
lässt den echten Plugin-Poller samt Forwarder den Service-Endpunkt aufrufen und
prüft Ticketbindung, persistierte Scope-Freigabe, Cursorfortschritt und Replay.
Der Test verändert weder das laufende Hermes-Board noch den Produktivdienst; der
Gateway-Live-Dispatch bleibt separat offen.

Um 11:41 CET bestand die Suite mit 298 Tests. Ruff-Lint/Format, Mypy (38 Module),
Compileall, Offline-Lockprüfung sowie Offline-sdist-/Wheel-Build bestanden; die
generierten Buildartefakte wurden entfernt.

Um 11:45 CET ergab eine read-only Prüfung der laufenden Unit-Umgebungen, dass
Hermes-Gateway und `service.env` keinen Bridge-Token bereitstellen. Damit war der
reale Approval-Forwarder trotz installiertem Hook nicht authentifizierungsfähig.
Service, Plugin und CLI lesen den Bridge-Token nun auch aus der gemeinsamen
owner-privaten Datei `~/.config/cluster-update-service/bridge.token` (oder einem
`CLUSTER_UPDATES_BRIDGE_TOKEN_FILE`-Override) und lehnen unsichere Dateimodi/
Symlinks ab. Die Datei wurde nicht angelegt und keine Live-Unit geändert.

Um 11:48 CET bestand die Suite mit 302 Tests. Neue Checks belegen Lesen und
Rechteprüfung der gemeinsamen Bridge-Datei im Service und Plugin; der vollständige
Eventpoller→Forwarder→Approval-API-Test läuft weiterhin ohne Live-Secrets. Ruff,
Format, Mypy (38 Module), Compileall, Offline-Lockprüfung und Offline-Paketbau
bestanden erneut. Buildartefakte wurden entfernt.

Um 11:50 CET wurde der Preview-Dienst nach Status-API-Änderung neu gestartet;
die Live-API meldet `database=ready`, leere Outbox, keine aktiven Jobs/Executions,
alle Schreib-Gates `false` und `bridge_token_configured=false`. Der aktive
Haupt-Gateway lud danach den aktuellen Plugin-Code per `reload-plugins` erfolgreich
und bestätigte `on_kanban_dispatch_tick` sowie zwei neu verdrahtete Adapter. Der
Bridge-Dateipfad fehlt weiterhin; ein produktives Approval ist daher nicht möglich.

Um 11:57 CET wurde der gemeinsame Bridge-Token als zufällige 256-Bit-Hexfolge mit
Modus `0600` am Standardpfad eingerichtet; der Tokenwert wurde nie ausgegeben.
Die Live-Status-API meldet `bridge_token_configured=true`, alle Schreib-Gates
bleiben `false`. Der Plugin-Adapter las die Bridge-Outbox authentifiziert (leer).
Ein echter Poller-/Forwarder-Aufruf mit zufälliger unbekannter Ticket-ID erreichte
den Live-Service und erhielt `api_404`; der Cursor wurde fortgeschrieben, ohne eine
Approval zu persistieren. Ein positives Approval für ein gültiges Ticket und ein
Dispatch aus einem echten Gateway-Event bleiben offen.

Die Suite wurde nach Provisionierung des Bridge-Tokens erneut gegen die echte
Userumgebung ausgeführt. Dabei zeigte ein Test, der noch von einem fehlenden
Bridge-Token ausging, eine Abhängigkeit vom neuen Defaultpfad; er setzt jetzt
explizit einen nicht existierenden Temp-Pfad. Damit bleiben die Offline-Tests
unabhängig von Runtime-Secrets. Erneut bestanden: 302 Tests, Ruff/Format, Mypy
(38 Module), Compileall, Offline-Lockprüfung und Offline-sdist-/Wheel-Build.
Buildartefakte wurden entfernt.

Um 12:08 CET bestätigte die erneute Abnahme: 302 Tests bestanden; Ruff-Lint,
Ruff-Format, Mypy (38 Service-Module plus Live-Contract-Tool), Compileall,
Offline-Lockprüfung und Offline-sdist-/Wheel-Build waren erfolgreich. Die
Buildartefakte wurden wieder entfernt. Der Userdienst ist aktiv, die Datenbank
bereit, Outbox sowie aktive Jobs/Executions sind leer; Publish, Hermes-Bridge-
Worker und Execution bleiben deaktiviert. Der Scan-Timer ist nicht installiert
(`is-active=inactive`, `is-enabled=not-found`). Scheduler-Cutover und Pilot bleiben
somit bewusst ausstehend; sie sind kein Ergebnis dieser Implementierung.

Um 12:03 CET bestand `tools/live_hermes_approval_contract.py --live`: Der
Plugin-Poller und Forwarder authentifizierten sich über UDS an einem isolierten
Service-State. Ein Hermes-Schema-Event für ein gültig gebundenes temporäres Ticket
persistierte eine Approval mit passendem Proposal-Hash und Ressourcen-Scope; der
Eventcursor rückte vor. Publish, Bridge-Worker und Execution waren deaktiviert,
Produktionsboard und Produktivdatenbank unberührt. Damit ist der positive
Poller-/Forwarder-/Servicevertrag live geprüft, nicht aber ein vom laufenden
Gateway erzeugtes Ereignis oder ein Approval für ein Produktivticket.

Nach Provisionierung des Bridge-Tokens bestanden erneut 302 Tests sowie
Ruff-Lint/Format, Mypy (38 Module), Compileall, Offline-Lockprüfung und
Offline-sdist-/Wheel-Build. Die Tests isolieren den Tokenpfad explizit; generierte
Buildartefakte wurden entfernt.

Fortschritt pro Etappe anhand ihrer Abnahme dokumentieren. `MIGRATION.md` führt
Scheduler, Finder, Tickets, Executor und Modellrouting getrennt. Laufzeit- und
Kostenbudgets erst anhand kalter und warmer Läufe kalibrieren; vor diesen Messungen
keine belastbaren Laufzeit- oder Eskalationsquoten versprechen.

Um 12:19 CET wurde die tatsächliche Hermes/Codex-Eskalationsroute geprüft. Das
fehlende Profil `cluster-updates-escalation` wurde mit `--no-skills` und ohne Alias eingerichtet;
die Hermes-CLI nahm es in die laufende Multiplexer-Umgebung auf, ohne einen
separaten Gatewaystart auszulösen. Live-Vertragsprüfungen deckten zuerst das
veraltete `--run-budget`-Flag und den ungültigen No-Tools-Sentinel auf. Der Adapter
verwendet jetzt ein subprocess-Timeout und `--toolsets ""`; drei fokussierte
Offline-Tests, Ruff und Mypy bestehen. Ein synthetischer Ein-Turn-Aufruf über die
echte Route `openai-codex`/`gpt-6.1-sol` lieferte nach 15 Sekunden eine validierte
Antwort, 847 Tokens und keine Toolaufrufe. Der Produktdienst ließ die Eskalation
deaktiviert. Der reproduzierbare opt-in Vertrag liegt in
`tools/live_hermes_codex_escalation_contract.py --live`.

Um 12:25 CET bestanden nach diesen Änderungen erneut alle 302 Tests, Ruff-Lint
und -Format, Mypy für 38 Service-Module und beide Live-Contract-Tools, Compileall,
Offline-Lockprüfung sowie Offline-sdist-/Wheel-Build. Das neue Live-Contract-Tool
wurde zusätzlich im Help-Modus geprüft; ohne `--live` ist kein Provideraufruf
möglich. Buildartefakte wurden entfernt. Der Live-Status bleibt unverändert:
Dienst aktiv, Datenbank bereit, keine aktiven Jobs/Executions, alle Produktiv-
Schreibgates aus; der Scan-Timer bleibt inaktiv.
