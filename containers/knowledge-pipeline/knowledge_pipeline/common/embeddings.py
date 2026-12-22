"""OpenAI-kompatibler Embedding-Client."""

from __future__ import annotations

import logging
import time

import requests

log = logging.getLogger(__name__)

class EmbedError(RuntimeError):
    pass


class Embedder:
    def __init__(self, url: str, model: str, api_key: str = "", batch_size: int = 8,
                 timeout: float = 120.0, max_attempts: int = 4):
        self.url = url.rstrip("/")
        if batch_size <= 0:
            raise ValueError("Embedding-Batch-Groesse muss positiv sein")
        self.model = model
        self.batch_size = batch_size
        self.timeout = timeout
        self.max_attempts = max_attempts
        self.session = requests.Session()
        if api_key:
            self.session.headers["Authorization"] = f"Bearer {api_key}"
        self.calls = 0

    def _post(self, payload: list[str]) -> list[list[float]]:
        last_err: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                r = self.session.post(
                    f"{self.url}/v1/embeddings",
                    json={"model": self.model, "input": payload},
                    timeout=self.timeout,
                )
                if r.status_code == 200:
                    self.calls += 1
                    body = r.json()
                    data = body.get("data")
                    if not isinstance(data, list):
                        raise EmbedError(f"Unerwartetes Embedding-Format: {str(body)[:200]}")
                    if len(data) != len(payload):
                        raise EmbedError(
                            f"Embedding-Anzahl passt nicht: {len(data)} fuer {len(payload)} Inputs"
                        )
                    return [[float(x) for x in item.get("embedding", [])] for item in data]
                log.warning(
                    "Embedding %d: HTTP %s (%s)",
                    attempt,
                    r.status_code,
                    r.text[:200],
                )
                last_err = EmbedError(f"HTTP {r.status_code}: {r.text[:200]}")
            except requests.RequestException as exc:
                last_err = exc
                log.warning("Embedding %d: %s", attempt, exc)
            if attempt < self.max_attempts:
                time.sleep(2 * attempt)
        raise EmbedError(f"Embedding fehlgeschlagen nach {self.max_attempts} Versuchen: {last_err}")

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        out: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            out.extend(self._post(texts[i : i + self.batch_size]))
        return out

    def embed_query(self, text: str) -> list[float]:
        return self._post([text])[0]
