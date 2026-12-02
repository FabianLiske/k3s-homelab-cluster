# Lessons Learned: Hermes Cluster Update

Stand: 2026-12-02. Dieses Dokument fasst die Erfahrungen aus zwei gescheiterten
Generationen des Cluster-Update-Mechanismus zusammen. Es ist der Startpunkt für
den Neubau, nicht dessen Spezifikation.

## Kontext

- **Gen 1 – kataloggetriebene Hermes-Pipeline im Cluster-Repo.** Ein täglicher
  Hermes-Cronjob (08:00, Bericht nach WhatsApp) prüfte Dienste anhand eines
  festen Katalogs, erzeugte gesperrte Kanban-Karten und überließ die Ausführung
  einem separaten Updater-Profil. Zwei Testläufe am 2026-11-04 wurden vom
  Betreiber abgebrochen; der Mechanismus wurde am 2026-11-04 gestoppt und nicht
  neu gestartet. Die acht im zweiten Lauf erzeugten Karten blieben erhalten.
- **Gen 2 – lokaler Preview-Dienst `cluster-update-service` auf der Dev-VM.**
  Eigenständiger Python-Dienst mit SQLite-State, Preview-Scans, Hermes-Bridge,
  Publish-Outbox und vorbereiteter Execution. Es gab keinen produktiven
  Cutover; der letzte Scan lief am 2026-11-09. Publish, Bridge, Execution und
  GPT-Eskalation blieben deaktiviert.
- **Danach manuelle Updates.** Der Betreiber aktualisierte Dienste direkt über
  die Repo-Manifeste und dokumentierte sie in `temp.md` (Stand 2026-11-27).
- **Ausmusterung am 2026-12-02.** Beide Generationen wurden aus dem Repo
  entfernt, um mit einem neuen Konzept neu zu bauen. Dieses Dokument und die
  Design-Dokumente unter `gen2-design/` bleiben als Wissenssicherung.

## Lessons Gen 1

### Ablauf und Katalog

- Der erste Testlauf entwickelte und reparierte einen eigenen Registry-Scanner,
  wiederholte vollständige Prüfungen und erzeugte keine Tickets. Ein fester
  Katalog mit `check_order`, geprüften Quellen und fertigen Lese-Rezepten
  (curl/jq/sed/awk) verhindert Scanner-Entwicklung während des Laufs.
- Strikt sequenziell arbeiten: eine Komponente und ein Image nach dem anderen,
  höchstens ein Tool-Aufruf pro Antwort, keine Subagenten, parallelen Aufrufe
  oder Hintergrundprozesse.
- Ein belegtes Update sofort als gesperrte Karte anlegen und danach zum nächsten
  Dienst wechseln. Weitere Images desselben Dienstes warten, bis die Karte
  erledigt ist; der Dienst gilt bis dahin nicht als vollständig geprüft.
- Fortschritt als inkrementelles Append-Only-JSONL-Journal (eine kurze Zeile pro
  Komponente, maximal 400 Zeichen) statt vollständiger Checkpoint-Rewrites.
  Karten bleiben kurz (Titel 110, Body 1200 Zeichen); Details gehören in die
  Karte, nicht in den Modellkontext.
- Dienste mit irgendeiner offenen Karte (`blocked`, `ready`, `running`,
  `review`, `scheduled`) vollständig überspringen, inklusive aller Images und
  Abhängigkeiten. Der Board-Zustand ist maßgeblich, nicht Journal oder Datum.
- Eigene Build-Images sind ausgeschlossen (`custom_image`/`external`).
  Gebündelte Images werden nur über ihre übergeordnete Einheit geprüft;
  unbekannte Komponenten werden als Kataloglücke gemeldet und übersprungen.
- Quellenfehler beenden nur die betroffene Prüfung. Bei 401/403/429 keine
  Wiederholung, bei Timeout/5xx höchstens ein Retry. Kein Gesamtscan als
  Reaktion auf einen Einzelfehler.
- Seit 2026-11-07 nur konkrete veröffentlichte Versions-Tags ohne Digest-Pins.
  `latest`, ungetaggte Images und Kanal-Tags wie `17` oder `alpine` erzeugen
  auch ohne Versionssprung ein Pinning-Ticket. Eine auf den Nodes nutzbare
  Architektur genügt; bei Singlearch-Tags wird die nötige Architekturbindung
  im Ticket vermerkt.
- Das Freigabe-Gate hat sich bewährt: Karten bleiben bis zum ausdrücklichen
  Betreiber-Go gesperrt. Recherchefehler oder ein nicht erreichbares Board
  dürfen niemals Updates auslösen.

### Qwen-Repetition-Incident (2026-11-08)

- Qwen erzeugte repetitive Tool-Argumente: ein Aufruf lief 2.667 Sekunden,
  erzeugte 38.504 Output-Tokens und einen Shell-Befehl mit 100.571 Zeichen und
  1.897 Vorkommen von `cd`. Ein begrenztes Replay direkt an vLLM reproduzierte
  die Schleife ohne Hermes oder LiteLLM; der Defekt entstand bei der
  Generierung.
- Zusätzlich wurde `reasoning_effort: low` wegen eines Mappings zwischen
  Anzeigename und Provider-Key nicht an Qwen übergeben. Der Fehler lag in der
  Parameterzuordnung, nicht im Modellserver.
- Die eigentliche Antwort war die feste Pipeline mit exakt einem parameterlosen
  Tool-Aufruf: Der Agent ist reiner Trigger, das Modell wählt keine Befehle,
  Pfade, Versionen oder Schritte. Sampling-Anpassungen
  (`repetition_penalty: 1.1`) und ein Guard für gestreamte Tool-Argumente sind
  Absicherung, nicht die Lösung.
- Ein `pre_tool_call`-Hook mit `fail_closed: true` sperrte alle Werkzeuge außer
  dem einen erlaubten Aufruf; die Pipeline prüfte Profil, Board, Assignee,
  Workspace, Run-ID und Claim-Lock. Diese Grenzen sind Protokoll-, keine
  OS-Sandbox-Grenzen.

## Lessons Gen 2

### Stark

- Wiederaufnahmefähige Scans: Quellantworten und Bewertungen liegen mit
  Ablaufzeit in SQLite; unterbrochene Läufe setzen ohne Vollscan fort.
- Preview-Only als Default: Ein Preview kann weder Repo noch Cluster ändern,
  keine Karten anlegen und keine Benachrichtigungen senden. Schreibende Pfade
  sind hinter expliziten Gates gesperrt.
- Publish mit atomar gesperrter Ticketanlage, Idempotenz über stabile
  Probe-/Proposal-Schlüssel und Outbox; wiederholte Scans und Neustarts
  erzeugen keine doppelten Karten.
- Persistente Executor-Phasen (Preflight, Patch, Render, Commit, Publish) mit
  Claim-Prüfung und Crash-Recovery; mehrdeutige Ergebnisse bleiben sichtbar
  und werden nicht automatisch wiederholt.
- Schema-validierte Modell-Bewertung mit Token-Budget und genau einer
  budgetierten Korrektur; ungültige Ausgaben werden deterministisch abgewiesen.
- Breite Testbasis: zuletzt 302 Tests, dazu Ruff, Mypy, Compileall,
  Lockfile-Prüfung, Paketbau und `systemd-analyze verify`.

### Schwach

- Kein produktiver Cutover: Publish, Bridge, Execution und GPT-Eskalation
  blieben deaktiviert. Der Dienst war ein gut getesteter Preview-Prototyp.
- Qwen-Bewertungen blieben häufig `pending`, weil Modellausgaben das enge
  JSON-Schema nicht erfüllten. Die Bewertung war damit kein verlässlicher
  Filter für den manuellen Betrieb.
- Hoher Komplexitäts-Overhead: eigener Dienst, SQLite-Schema mit acht
  Migrationen, mehrere Gates, Token-Dateien, Hermes-Profile und
  Bridge-Verträge standen dem Nutzen eines überschaubaren Homelabs gegenüber.
- Betrieb und Abnahme hingen an vielen Live-Verträgen (systemd, Gateway,
  Kanban-DB, Provider-Budgets). Diese waren einzeln belegt, aber nie als
  Ganzes produktiv erprobt.

## Praxis aus `temp.md` (manuelle Updates)

- Manuelle Updates liefen diszipliniert und schnell: Ziel-Version aus dem
  Upstream bestimmen, Manifest ändern, Rollout beobachten, Logs und WebUI
  prüfen.
- Rollout-Verifikation war konkret: Logs sauber, 0 Restarts, erwartete Version
  im Log, WebUI/API antwortet. Das ist mehr als ein `rollout status`.
- Gekoppelte Dienste wurden als Paar in einem Commit aktualisiert
  (Radarr + Prowlarr), inklusive gemeinsamer DB-Migration.
- Bei langsamen DB-Migrationen wurden Probes angepasst (startupProbe 90x10s),
  damit die livenessProbe den ersten Start nicht abbricht.
- Digests wurden zugunsten von Tag-Pinning entfernt; `latest` wurde auf die
  laufende Version gepinnt, wenn kein echtes Update belegt war. Majors wurden
  bewusst einzeln geplant (Stirling PDF, Homepage, Radarr/Prowlarr).

## Offene Designfragen für den Neubau

- **Bewertung:** LLM-Bewertung oder deterministische Auswertung aus
  Release-Feeds, Changelogs und SemVer? Wenn LLM: Wie werden ungültige
  Ausgaben, Budgets und Reproduzierbarkeit beherrscht?
- **Freigabe-UX:** Chat, Dashboard oder CLI? Wie wird ein Go eindeutig an
  Ticket, Ziel und Ressourcenumfang gebunden und gegen Verwechslung gesichert?
- **Benachrichtigung:** Wohin gehen Bericht und Freigabeanfrage (WhatsApp,
  Matrix, E-Mail, Web-UI)? Was ist der Eskalationsweg bei Quellenfehlern?
- **Autonomie:** Darf der Executor nach Freigabe selbst committen, pushen und
  Rollouts beobachten, oder bleibt der letzte Schritt manuell? Welche
  Fehlerzustände blockieren zwingend?
- **Datenhaltung:** Wo leben Katalog, Quellenbindungen, Cache und Journal?
  Repo, lokaler Dienst oder Beides? Wie bleibt die Bindung an den Git-Stand
  nachvollziehbar, ohne eine zweite veraltende Versionsliste zu pflegen?
