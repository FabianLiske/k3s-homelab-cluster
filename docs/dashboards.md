# Dashboards

Die Grafana-Dashboards liegen als JSON unter `monitoring/controllers/grafana/dashboards/` und werden per Sidecar/Provider automatisch provisioniert (Provider-Definition in `monitoring/controllers/grafana/dashboardproviders.yaml`).

## Eigene Dashboards (Ordner `cluster/` und `llm/`)

| Dashboard | UID | Inhalt |
|---|---|---|
| **Kubernetes** | `cluster-kubernetes` | Node-Status & Conditions, Workload-Health (Pods, Deployments, DaemonSets), Longhorn (Volumes, Backups, PVCs), Control Plane (API Server, etcd) |
| **Hardware** | `cluster-hardware` | CPU/Load, RAM, Disks (Throughput/IOPS/Busy), Netzwerk (Traffic, Fehler), Temperaturen & Lüfter (hwmon), TrueNAS-Host via IPMI/InfluxDB, PSI & OOM-Kills |
| **LLM** | `llm-homelab` | vLLM (TTFT, Tokens/s, Latenzen, Queue, KV-/Prefix-Cache, Preemptions), LiteLLM (Tokens, Requests, Spend, Nutzer, Gateway-Overhead), GPU via xpu-smi |

## UniFi-Dashboards (Ordner `unpoller/`, Community-Imports)

| UID | Inhalt |
|---|---|
| `jMfvAjxWz` | Client Insights |
| `w3usaHLZk` | Client DPI |
| `9WaGWZaZk` | Network Sites |
| `FsfxpWaZz` | Switches (USW) |
| `4Yo8IZ-Wk` | Security Gateway (USG) |
| `g5wFWqxZk` | Access Points (UAP) |
