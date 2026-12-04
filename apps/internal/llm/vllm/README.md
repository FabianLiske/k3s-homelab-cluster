# vLLM

Ausführliche Doku (Architektur, Hintergrund): Trilium `Projects → Kubernetes Cluster → AI-Infrastruktur`.

The deployment serves the pre-quantized `Qwen/Qwen3.8-27B-FP8` checkpoint
(Hugging Face revision pinned in `deployment.yaml`) through the
OpenAI-compatible API. It runs only on `wk-5` and uses both Intel Arc Pro B60
GPUs as one tensor-parallel vLLM instance (`TP=2`).

> **Image upgrades:** the Triton/TorchInductor JIT caches under
> `/var/lib/llm/cache/` are persisted on the `llm-storage` PVC across image
> versions. A stale cache compiled against an older image can crash the
> container on startup. Clear the cache before/while rolling out a new
> `llm-scaler-vllm` image tag:
> ```bash
> kubectl exec -n svc-llm deployment/vllm -- rm -rf /var/lib/llm/cache/triton /var/lib/llm/cache/torchinductor
> ```

Test the internal API from a workstation:

```bash
kubectl port-forward -n svc-llm service/vllm 8000:8000
curl http://127.0.0.1:8000/v1/models
curl http://127.0.0.1:8000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "Qwen/Qwen3.8-27B-FP8",
    "messages": [{"role": "user", "content": "Antworte kurz: Läuft die lokale B60-Inferenz?"}],
    "max_tokens": 128
  }'
```

The in-cluster endpoint for LiteLLM is
`http://vllm.svc-llm.svc.cluster.local:8000/v1` (exposed by LiteLLM as
`local/qwen-3.8-27b`).
