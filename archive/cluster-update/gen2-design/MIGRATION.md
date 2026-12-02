# Migrationsstatus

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

Stand: lauffähiger Preview-Dienst; kein produktiver Cutover.

Das SQLite-Schema enthält ab Version 5 persistente Execution-Phasen und
Auditereignisse. Version 6 ergänzt einen getrennten Speicher für redigierte
Reparaturkontexte; Version 7 reserviert den einmaligen Qwen-Reparaturversuch pro
Job atomar gegen Wiederholung nach Neustarts. Version 8 ergänzt getrennte
persistente GPT-Eskalationskontexte und reserviert auch deren Modellversuch
atomar. Vor dem Start mit einer bestehenden Datenbank ist die explizite Migration
`cluster-updates migrate --apply --backup <neuer-backup-pfad>` nötig;
der Dienst migriert nicht automatisch beim Start. Die Phasenablage ist an einen
read-only Rollout-Watcher angeschlossen. Ein lokaler Vorbereitungsablauf kann nach
persistierter Hermes-Freigabe und expliziter Servicekonfiguration als durable
Execution angefordert werden. Ein eigener Worker führt Preflight, Patch, Zielrender
und lokalen Commit aus. Ein separater API-/CLI-Aufruf kann den Fast-Forward-Push
mit aktuellem Hermes-Claim und Remote-Head-Reconciliation auslösen. Alle
Execution-Aufrufe sind standardmäßig deaktiviert. Der Kanban-DB-Pfad ist nun
konfiguriert, sein Schema und drei unbeanspruchte blockierte Legacy-Karten wurden
read-only verifiziert; Dispatcher-Profil und Pilot sind nicht live verifiziert.

| Bereich | Status |
| --- | --- |
| Konfiguration | Versioniertes YAML-Schema 1 mit strikter Validierung, Duplikaterkennung, Pfadvariablen-Allowlist, HTTPS-Provider-Routen, Qwen-/Jev-/Codex-Modellaliases und Environment-Overrides implementiert; der aktuelle Host nutzt weiterhin seine geschützte Environment-Datei ohne YAML-Override |
| Scheduler | Bestehender Hermes-Cronjob unverändert; systemd-User-Timer nur Vorlage, nicht installiert |
| Finder | Preview-Worker, Git-Snapshot, Kustomize-Rendering, Workload-/Chart-Erkennung, Registry- und begrenzte Release-Adapter; sechs Roots und 64 Komponenten. Aktueller Vollscan: 15 Vorschläge, davon 7 aktiv (1 vollständig, 4 pending Release-Evidence, 2 pending Assessment), 7 `candidate_set_unconfirmed` wegen partieller Quellenabdeckung und 1 `not_in_current_candidate_set`; unbestätigte Ziele bleiben erhalten. Read-only Live-Abgleich: 266 Ressourcen, 64/64 Repo-Komponenten zugeordnet und 24 zusätzliche Workloads ausgewiesen; Flux-HelmRelease-Children gruppiert. Von 34 im Legacy-Katalog explizit benannten Runtime-Ressourcen fehlen keine; 6 sind direkt im Repo, 11 Chart-Children, 17 Live-only/controllergeneriert. Kein neuer Executor |
| Bewertung | Qwen-/Jev-Adapter, lokale Schema-/Quote-/Advisory-ID-Prüfung, eine budgetierte Qwen-Korrektur und deterministische Grenzen implementiert; Qwen3-Denkmodus deaktiviert, JSON-/Kategorie-/Quote-Validierung verschärft; synthetischer Gold-Fall und integrierter Node-Exporter-Langfall live erfolgreich; spätere Trilium-/XPUM-Läufe blieben wegen ungültiger Qwen-Antwort pending; Jev `/v1/systemone` live bestätigt; breite Security-Quellenabdeckung nicht bestätigt |
| Tickets | Publish-Outbox-Producer, Hermes-CLI-Consumer, Retries/Idempotenz und hash-/ressourcengebundene Approval-Inbox mit Revocation implementiert; Unblocks werden über den vorhandenen Dispatch-Tick-Hook und den read-only Kanban-Eventlog-Cursor an die Inbox übergeben; gemeinsamer owner-privater Bridge-Token liegt mit Modus `0600` bereit und wurde live gegen den Bridge-Endpunkt authentifiziert; `tools/live_hermes_approval_contract.py --live` persistiert eine positive, scopegebundene Approval über den echten UDS-Forwarder in temporärem State; unbekannte Ticket-ID wird fail-closed mit 404 abgewiesen; Publish-/Bridge-Worker bleiben aus, kein neues Live-Ticket angelegt; positiver Event aus dem echten Gateway noch nicht verifiziert |
| Hermes-Tools | Pluginadapter für Preview, Status, Reports, Diagnosen und einmalige Reparaturanalysen implementiert; im laufenden Haupt-Gateway per `reload-plugins`-Control-Socket geladen und via read-only RPC bestätigt: sieben Tools plus Dispatch-Hook, Tools gelten ab der nächsten Session; das separate Profil `cluster-updater` bleibt `standalone: true` und wird nicht von diesem Gateway bedient; keine Tickets/Scans ausgelöst |
| Executor | Bestehender Hermes-Updater bleibt alleiniger produktiver Executor. Lokales Freigabegate verlangt persistiertes Bridge-Approval plus aktuellen Task-/`task_runs`-Claim aus einer rein lesend geöffneten Hermes-Kanban-DB; API, CLI, Idempotency-Key und durable Worker sind für Preflight→Patch→Render→Commit angebunden. Ein gesonderter Publish-Aufruf verwendet Fast-Forward-Push und Remote-Reconciliation. Alle Execution-Aufrufe bleiben standardmäßig deaktiviert; Kanban-DB-Pfad/Schema sind read-only verifiziert, Dispatcher-Profil, CSI-Controller-/Helm-Kompatibilitätsbelege und Pilot fehlen |
| Qwen / Jev / GPT | Geschützte Provider-Env im Userdienst; Jev synthetisch und Qwen in einem integrierten Release-Assessment live bestätigt. Langsame Qwen-Ausgaben werden mit deaktiviertem Denkmodus, 1.800-Token-Grenze, striktem JSON-Schema und genau einer budgetierten Korrektur behandelt. Qwen-Reparaturanalyse mit optionalem quellengebundenem Versionsvorschlag und rein speicherinterner Quellvalidierung ist durable/read-only; GPT-Eskalation nach ungültiger Qwen-Ausgabe ist authentifiziert, budgetiert und standardmäßig aus; ein synthetischer Hermes/Codex-Ein-Turn-Vertrag mit 847 Tokens ist live bestätigt |

## Verifizierter Projektzustand

Am 2026-11-09 bestätigte eine read-only Abfrage, dass die persistente
Dienststatusdatenbank die Migrationen 1 bis 8 enthält und
`cluster-update-service.service` aktiv ist. Der aktuelle Offline-Lauf bestand mit
302 Tests; Ruff-Lint, projektweiter Ruff-Formatcheck, Mypy (38 Module),
Compileall, `uv lock --check --offline`, sdist-/Wheel-Build und
`systemd-analyze verify` der drei Unit-Vorlagen waren erfolgreich. Nach der
StatefulSet-Preflight-Änderung
wurde der Userdienst neu gestartet; der importierte Modulpfad zeigt in dieses
Projekt, `systemctl --user is-active` meldet `active`, und der lokale Status-API-
Aufruf bestätigt eine bereite Datenbank sowie den unveränderten letzten Preview.
Eine erneute read-only Statusabfrage um 11:30 CET meldete `database=ready`, 27
gespeicherte Teil-Scans, keine aktiven Jobs oder Executions, leere Outbox sowie
`publish_enabled=false`, `hermes_bridge_enabled=false` und
`execution_enabled=false`. Das Quell-HTTP- und Qwen-Tagesbudget war ausgeschöpft;
es wurde kein weiterer Scan angefordert.
Um 11:50 CET wurde der Preview-Dienst mit den neuen Token-Datei- und
Statusdiagnosepfaden neu gestartet; `systemctl --user is-active` meldete `active`,
die Status-API weiterhin `database=ready`, keine aktiven Jobs/Executions und
`bridge_token_configured=false`. Hermes' aktiver Haupt-Gateway bestätigte danach
`reload-plugins` mit `reloaded=true` und erneut registriertem
`on_kanban_dispatch_tick`. Um 11:57 CET wurde der zufällige Bridge-Token mit
Modus `0600` an den Standardpfad gelegt; Plugin-Adapter und Service authentifizierten
danach live gegen eine leere Outbox. Ein temporärer Unblock für eine nicht
existierende Ticket-ID erhielt `api_404`, ohne Approval-Persistenz. Die Gates
`publish_enabled`, `hermes_bridge_enabled` und `execution_enabled` blieben aus.
Um 12:03 CET bestand `tools/live_hermes_approval_contract.py --live`: Der echte
Plugin-Poller und Forwarder authentifizierten sich über einen Unix-Socket an einem
temporären Service, lösten das Hermes-Schema-Event gegen eine erfolgreiche
temporäre Ticketbindung auf und persistierten die Approval mit exaktem Hash und
Ressourcenumfang. Alle drei Mutationsgates waren aus; weder Produktionsboard noch
Produktivdatenbank wurden verwendet. Der Dispatch eines realen Gateway-Events
bleibt noch offen.
Die neue read-only StatefulSet-
`volumeClaimTemplates`-Prüfung deckt PVCs aktiver Ordinale und zurückbehaltene
Ordinale samt PV/CSI-/StorageClass-Identität ab. Jev erhält jetzt Exposure-,
Erreichbarkeits-, Stateful- und Versions-Coverage-Fakten mit versioniertem Cachekey.
Der Publish-Recheck erfasst dieselben Storage-Fakten erneut einschließlich PV-
Node-Affinity; fehlende aktive Claims blockieren
den Preflight. Das User-systemd-Bootverhalten wurde bei einem Hostneustart nicht
beobachtet.

Um 12:19 CET wurde das fehlende Profil `cluster-updates-escalation` mit `--no-skills`
und ohne Alias angelegt; es kopiert keine API-Schlüssel und startet keinen
separaten Gateway. Der erste CLI-Vertrag zeigte zwei Hermes-Änderungen gegenüber
dem Adapter: `--run-budget` wird nicht mehr unterstützt und leere Toolsets müssen
als leere Liste statt als unbekannter Sentinel übergeben werden. Der Adapter nutzt
nun das harte Prozess-Timeout und `--toolsets ""`. Drei gezielte Offline-Tests
bestätigten den Vertrag. Ein synthetischer Live-Aufruf über das echte Hermes-CLI
lieferte nach 15 Sekunden eine schema-valide Antwort, nur mit der erlaubten
Evidence-Referenz, ohne Toolaufruf; Hermes meldete 847 Tokens. Die Eskalationsroute
bleibt im Produktdienst standardmäßig ausgeschaltet; es gab keine Ticket-, Repo-
oder Clusteraktion.

Der Webevidence-Adapter ist für die exakt kuratierte curl-Quellbindung in die
Bewertungsinputs integriert. Die offizielle curl-Changelogseite ergänzt
Releasebelege nur für Versionen, die zusätzlich im gebundenen GitHub-Tagbestand
auftauchen. HTTP-/Dokument-/Textlimits, Source-Hashes, Tagscope, unbekannte
History-Coverage und Assessment-Fingerprint sind offline getestet. Die
automatische Freigabe beliebiger HTML-/Feed-URLs bleibt deaktiviert.

Im jüngsten Offline-Lauf wurden zusätzlich deterministische Policy-Anpassungen mit
Regel-ID und Vorher-/Nachherwert verifiziert. Eine ausführbare Assessment-Bewertung
verlangt vollständige Release-Coverage samt exakt belegtem Ziel-Tag; unverifizierte
Ziele bleiben sichtbar unsicher und blockiert. Die Policy-Revision ist Teil des
Assessment-Fingerprints. Flux-HelmRelease-`valuesFrom` erscheint strukturell als
ungelöste externe Konfiguration; Werte und Secret-Inhalte werden nicht eingelesen.
Die Status-API weist nun für `qwen`, `jev`, `qwen_repair`, `gpt_escalation` und
`source_http` jeweils `used`, `limit` und `remaining` aus; die alte
`daily_model_budgets`-Map bleibt kompatibel. Sie zeigt außerdem aktive Jobs mit
Scope, letzter Aktivität und letztem Ereignis sowie den letzten erfolgreichen
Scan getrennt vom jüngsten Lauf. API- und Storage-Tests prüfen diese Angaben und
konfigurierbare Limits anhand des persistenten Verbrauchs.
Der Hermes-Manifesttest vergleicht deklarierte Tools mit den tatsächlich
registrierten Namen und Toolsets. Nach diesen Änderungen wurde der Preview-Dienst
neu gestartet; `/v1/status` meldet `database=ready`, der letzte Preview blieb
unverändert. Ein neuer Live-Scan wurde bei ausgeschöpftem Tagesbudget nicht
angestoßen. Die Offline-Suite bestand zuletzt mit 294 Tests. Die Status-API weist jetzt
für jedes Tagesbudget Verbrauch, Limit und Restkapazität aus sowie aktive Jobs
mit letztem Ereignis und den letzten erfolgreichen Scan. Live gelesen: keine
aktiven Jobs, kein erfolgreicher Scan im gespeicherten Verlauf, Qwen und
HTTP-Quellenbudget ausgeschöpft, Datenbank bereit.
Die separate Client-API-Rolle ist mit privater Token-Datei (0600) aktiviert: CLI
und Hermes-Adapter lesen Status; anonyme Requests erhalten HTTP 403.
Am 2026-11-09 um 08:23 CET wurde der Userdienst nach der Prozessgruppen-Beendigung
neu gestartet. `/health/ready` meldet Datenbank, Migration und Worker als bereit;
die Queue blieb leer und der vorherige Scan unverändert.
Am 2026-11-09 um 10:15 CET folgte ein weiterer Neustart nach Typ- und
Watcher-Korrekturen.
Mypy, Ruff, Compileall, Lockfile-Prüfung und Paketbau sind erfolgreich. Nach der
Korrektur der Rollout-Replikazählung bestehen die vollständigen 294 Tests erneut.
Der Status meldet Datenbank `ready`, keine aktiven Jobs/Ausführungen und weiterhin
den partiellen Scan bei ausgeschöpftem Qwen- und HTTP-Quellenbudget.
Um 10:34 CET wurde die CLI-Markdownansicht für priorisierte Vorschläge, genaue
Editstellen, Evidenz, validierte Findings, Breaking Changes, Migrationen,
Unsicherheiten und den expliziten Freigabestatus ergänzt und mit einem zusätzlichen
Test abgedeckt. Die vollständige
Suite besteht mit 295 Tests; Mypy, Ruff, Compileall
und Lockfile-Prüfung bleiben sauber. Der installierte Markdown-CLI-Befehl wurde
gegen den gespeicherten partiellen Preview ausgeführt und zeigte 15 Vorschläge
sowie drei validierte Findings; der Status blieb unverändert bei Datenbank
`ready`, ohne aktive Jobs/Executions und mit ausgeschöpftem Qwen-/HTTP-Budget.
Um 08:34 CET wurde der Service-Plugin über den laufenden Hermes-Control-Socket
geladen. Read-only RPCs bestätigen sieben registrierte Tools und den Hook ohne
Pluginfehler; diese gelten ab einer neuen Session. Das separate Profil
`cluster-updater` bleibt standalone.
Der Dispatch-Hook löst den Kanban-Pfad ohne interne Hermes-CLI-API auf; der
Plugin-Validator läuft ohne Warnungen, und der aktualisierte Hook wurde im
laufenden Haupt-Gateway neu geladen. Der Resolverstand für die gemeinsame
Default-Home-API wurde am 2026-11-09 um 07:50 UTC per Control-Socket erfolgreich
geladen (`reloaded=true`, Dispatch-Hook aktiv, sieben Tools ab nächster Session).
Eine weitere Dienständerung ergänzt Cache-Treffer/Misses und angenommene
Budgetreservierungen je Discovery-Report. Nach dem Userdienst-Neustart meldete die
Status-API `database=ready`, keine aktiven Jobs/Executions und unveränderte
ausgeschöpfte HTTP-/Qwen-Tagesbudgets; ein neuer Scan wurde nicht angestoßen.
`doctor` zeigt lokale CLI-Konfiguration jetzt getrennt von der Laufzeitkonfiguration
des systemd-Dienstes. Die effektive Servicekonfiguration bestätigt den vorhandenen
read-only Kanban-DB-Pfad. Die `kube-system`-Namespace-UID des Kontextes `default`
wurde read-only erneut geprüft und als Preflight-Identitätsguard hinterlegt;
Publish, Bridge und Execution bleiben aus.
Bridge-Endpunkte und Execution-Schreib-/Diagnoserouten verlangen unverändert
Bridge-Authentifizierung.

Qwen- und Jev-Payloads enthalten keine lokalen Komponenten-IDs oder -Namen mehr;
die Qwen-Prompt- und Jev-Fragenrevisionen wurden für die Änderung angehoben. Ein
Offline-Tests mit dem fiktiven Hostnamen `cluster-db-eu1.internal` bestätigen,
dass dieser Name weder in Jevs Requestzustand noch im Qwen-Eingabepaket auftaucht.
Bekannte SemVer-Prerelease-Marker werden in Docker-Hub-/OCI-Tags geordnet; stabile
Baselines erhalten keine Prerelease-Ziele, während eine Prerelease-Baseline auf
den finalen stabilen Tag wechseln kann. GitHub-Coverage berücksichtigt
Zwischen-Prereleases und gleicht ein optionales `v` zwischen Release- und Git-Tag
ab; dies ist offline getestet, im erschöpften Live-Budget noch nicht neu gescannt.
Das versionierte Assessment-Gold-Set deckt zusätzlich einen ausdrücklich nicht
anwendbaren Security-Fix, einen normalen Bugfix sowie ein positives Security-Finding
bei Jevs `no_indication` und partieller Coverage ab. Ein belegter Fix bleibt
`possible` und kann nicht als `optional` priorisiert werden; die deterministische
Policy-Revision wurde angehoben.
Advisory-IDs sind nun an die konkrete Quelle des zitierten Findings gebunden;
die Validator-Revision entwertet entsprechende alte Qwen-Cacheeinträge.

Der Dienstkern ist als lokaler Userdienst installiert, aktiv und für den User-Login
aktiviert; ein echter Preview-Scan lief erfolgreich über die Unix-Socket-API. Der
Scan renderte alle sechs Roots und 64 Komponenten, erzeugte 15 Vorschläge und
meldete wegen Registry-, Release-, Advisory- und Source-Binding-Lücken `partial`.
Calibre-Web-Automated, XPUM und Docker Official BusyBox sind inzwischen exakt an
offizielle Upstream-Repositories gebunden; Trilium hat vollständige Tag- und
Release-Coverage. Der neue
Zeitgeber ist nicht installiert oder aktiviert; der bestehende Hermes-Cronjob und
sein Zeitplan blieben unverändert. Ein Cutover benötigt zusätzlich einen fachlichen
Preview-Vergleich, verifizierte Runtime-Verträge, Ticketzuordnung, Rollbackablauf und
genau einen aktiven Zeitplan. Der bestehende Updater und sein Inference-Sonderrouting
bleiben bis dahin unberührt.

Um 11:03 CET wurde ein Fehler im Hermes-Report-Adapter behoben: Große Reports
werden jetzt bis 1 MiB begrenzt geladen und anschließend auf höchstens 64 KB
kompaktiert. Der aktuelle Report lieferte live 64 Komponenten und 15 Vorschläge
in 41.660 Bytes. Um 11:05 CET wurde die Änderung im laufenden `default`-Gateway
per Control-Socket neu geladen (`reloaded=true`, sieben Tools, Dispatch-Hook,
zwei Adapter neu verdrahtet). Die Suite besteht mit 296 Tests; Ruff, Mypy,
Compileall, Offline-Lockprüfung und Paketbau sind erfolgreich. Keine Scan-,
Ticket-, Approval- oder Execution-Aktion wurde ausgelöst. Das separate
`cluster-updater`-Profil bleibt inaktiv; Schedulerwechsel und Live-Executor sind
weiterhin nicht abgenommen.

Um 11:10 CET wurde Hermes' echte Kanban-CLI gegen ein temporäres Board geprüft:
blockiertes Create mit Priorität und Idempotency-Key, idempotente Wiederholung
mit derselben Karten-ID sowie Edit von Titel/Body/Priorität bei erhaltenem
Blockstatus. Die Wegwerf-Datenbank enthielt eine Karte ohne Runs und wurde
entfernt. Damit sind native Create-/Edit-Grundverträge und Idempotenz geprüft;
produktives Publish, Obsolete- und Approval-Event bleiben unbestätigt und
deaktiviert. Report-ID im Kartenbody und der Hermes-Reportabruf sind isoliert
geprüft.

Um 11:20 CET bestand außerdem der echte Outbox-Consumer-Vertrag über
`tools/live_hermes_outbox_contract.py --live`: ein temporärer Service-State
erzeugte eine Outbox-Aktion, Hermes CLI legte die blockierte Karte auf dem
Wegwerf-Board an, und die Outbox speicherte die Remote-ID. Der gelesene Datensatz
hatte Priorität 2, Report-ID im Body und null Runs. Der erste Lauf hatte einen
Fehler in der Testumgebungs-Vererbung und erzeugte eine synthetische Produktions-
Karte; nach Claim-/Run-Prüfung wurde sie archiviert und entfernt. Eine erneute
read-only Prüfung bestätigte wieder 42 Produktionstasks, leere Service-Outbox und
keine aktiven Jobs/Ausführungen. Das Vertragswerkzeug pinnt Hermes' DB-Pfad nun
explizit auf seine temporäre `/tmp`-Datenbank. Produktiver Publish/Approval bleibt
deaktiviert und unbestätigt.

## Cutover- und Rückfallcheckliste

Der folgende Ablauf ist vorbereitet, aber nicht ausgeführt. Er setzt einen
gesonderten Betreiberauftrag für den Schedulerwechsel voraus. Bis zur Freigabe
bleiben Hermes-Cronjob, neuer Timer, Ticket-Publish, Approval-Bridge und Execution
im oben dokumentierten Zustand.

### Vor dem Wechsel

1. Aktuelle Hermes-Runtime lädt das Plugin; CLI- und Hermes-Aufruf eines einzelnen
   Komponenten-Previews funktionieren nachweislich.
2. Legacy-Tickets und stabile Proposal-IDs sind read-only abgeglichen. Für jeden
   offenen Treffer sind Ticket-ID, Ziel, Baseline und Status dokumentiert; unklare
   Legacy-Karten bleiben manuelle Klärfälle.
3. Mehrere vollständige Preview-Läufe zeigen Inventarparität, keine Fehl-Retirements
   und dieselben Ticket-Deduplizierungsschlüssel. `partial`/Coverage-Lücken bleiben
   sichtbar und lösen keine falsche Vollständigkeitsbehauptung aus.
4. Preview- und Publish-Modi sind getrennt verifiziert. Ein Preview kann technisch
   weder Hermes-Tickets noch Flux-Repo oder Cluster ändern.
5. SQLite-Backup und Restore wurden demonstriert. Backup, Datenbankrevision,
   Serviceversion, Timerzustand und Legacy-Zeitplan sind vor dem Wechsel notiert.
6. Es laufen keine alten oder neuen Scan-, Publish- oder Execution-Aufträge. Für
   den ersten Publish-Lauf sind Outbox, erwartete Tickets und Rückfallverantwortung
   konkret geprüft.

### Wechsel

Den bisherigen Hermes-Zeitplan deaktivieren und den neuen systemd-User-Timer in
einem Wartungsfenster als zusammengehörigen Schritt aktivieren. Unmittelbar danach
prüfen, dass genau ein täglicher Scan-Auslöser aktiv ist und zunächst nur Preview
läuft. Hermes-Ticket-Publish bleibt separat aus, bis ein Betreiber den ersten
Publish-Lauf ausdrücklich freigibt und dessen Outbox-/Ticketabgleich überwacht.
Bestehende Hermes-Ticket-IDs und deren Status werden übernommen; es werden keine
Tickets pauschal neu angelegt.

### Rückfall

1. Neuen Timer und Ticket-Publish deaktivieren; laufende Jobs zuerst feststellen
   und sicher beenden oder bis zu einem sicheren Zustandsübergang beobachten.
2. Vor Wiederaktivierung des Legacy-Zeitplans sicherstellen, dass keine Legacy- oder
   neue Ausführung denselben Auftrag beansprucht. Danach genau einen Scheduler
   aktiv lassen.
3. Bereits veröffentlichte Tickets nicht löschen. Outbox und Remote-Ticket-IDs
   read-only abgleichen; offene Karten anhand der Proposal-ID weiterführen oder
   manuell als veraltet markieren.
4. Nach einem Push oder gestarteten Rollout nicht durch Datenbank-Restore den
   Ausführungsledger zurücksetzen. Zuerst Remote-Head, Flux-Revision und Live-Rollout
   reconciliieren; die Beobachtung darf für bereits gestartete Änderungen weiterlaufen.
5. Einen nötigen State-Restore nur in ein neues Verzeichnis durchführen, dort
   Schema und Backup prüfen und zunächst Preview ausführen. Bridge, Publish und
   Execution bleiben im wiederhergestellten State deaktiviert, bis Outbox,
   Freigaben und externe Effekte abgeglichen sind.

Ein Rollback bedeutet Scheduler-Rückkehr zum Legacy-Prozess. Es ist keine
automatische Rücknahme eines bereits gepushten GitOps-Commits oder eines laufenden
Cluster-Rollouts.
