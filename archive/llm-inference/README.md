# Archiv: lokale LLM-Inference

Stillgelegt am 2026-12-22 nach dem Umstieg auf OpenRouter-Embeddings via LiteLLM.

- `vllm/`, `embeddings/`, `storage/`: lokale Inference und Modell-Storage.
- `tests/`, `tools/`: GPU-Smoke-Test und Benchmark samt Test.
- `intel-gpu/`, `xpu-smi-exporter/`: GPU-Plugin und Monitoring-Exporter.

Rollback: Ressourcen nach `apps/internal/llm/`, `infrastructure/controllers/`
bzw. `monitoring/controllers/` zurueckverschieben und die entsprechenden
Kustomization-Eintraege wiederherstellen. PV und PVC bleiben durch
`prune: disabled` erhalten. Scrape-Jobs und Dashboard bei Bedarf ebenfalls
wiederherstellen; archivierte Konfiguration vor Einsatz auf Aktualitaet pruefen.
