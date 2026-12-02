# Archiv: Hermes Cluster Update

Wissenssicherung zum ausgemusterten Cluster-Update-Mechanismus, Stand
2026-12-02. Der Ordner ist kein Betriebsartefakt und wird von Flux nicht
verarbeitet.

## Was hier liegt

- `LESSONS.md` — Destillat aus zwei Generationen: Was funktioniert hat, was
  gescheitert ist und welche Fragen der Neubau beantworten muss. **Startpunkt
  für den Neubau.**
- `gen2-design/` — die vier verbatim kopierten Design-Dokumente des lokalen
  Dienstes `cluster-update-service`: `CLUSTER-UPDATE-SERVICE-DESIGN.md`,
  `IMPLEMENTATION-PLAN.md`, `MIGRATION.md` und `README.md`.

## Die zwei Generationen

- **Gen 1** war eine kataloggetriebene Hermes-Pipeline direkt im Cluster-Repo:
  täglicher Cronjob, `update-catalog.yaml`, gesperrte Kanban-Tickets und ein
  separater Updater mit fester Ausführungspipeline. Sie wurde nach zwei
  abgebrochenen Testläufen am 2026-11-04 gestoppt.
- **Gen 2** war ein eigenständiger Preview-Dienst auf der Dev-VM mit
  SQLite-State, wiederaufnahmefähigen Scans, Publish-Outbox und vorbereiteter
  Execution. Es gab nie einen produktiven Cutover; der letzte Scan lief am
  2026-11-09. Danach wurden Updates manuell über die Repo-Manifeste erledigt.

## Git-History

Die alten Commits der Gen 1 bleiben in der Git-History erhalten, unter anderem
`2d143f6` (kataloggetriebene sequenzielle Hermes-Checks) und `a357b03`
(Reasoning-Reduktion und Überspringen offener Dienste). Der komplette alte
Katalog, die Cron-Prompts, die Updater-Dokumentation und die zugehörige
Automation wurden am 2026-12-02 aus dem Working Tree entfernt.

Gen 2 (`cluster-update-service`) war nie im Cluster-Repo versioniert; hier
liegen nur die Design-Dokumente und die daraus abgeleiteten Lessons. Der
Quellcode und die Laufzeitdaten des Dienstes auf der Dev-VM sind nicht Teil
dieses Repos.
