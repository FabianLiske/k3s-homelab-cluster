# syntax=docker/dockerfile:1
ARG LITELLM_IMAGE=ghcr.io/berriai/litellm@sha256:ce00096d012719d58c52cecfa373f7c6256dd1b0ff08f6fa607e10e9628f1f46
FROM ${LITELLM_IMAGE} AS gateway
ENV PYTHONPATH=/opt/llm-routing PYTHONDONTWRITEBYTECODE=1
COPY --chmod=0555 routing_config.py routing_hook.py routing_store.py /opt/llm-routing/

FROM --platform=$BUILDPLATFORM ${LITELLM_IMAGE} AS codex-download
ARG TARGETARCH
COPY --chmod=0444 fetch_codex.py /tmp/fetch_codex.py
RUN python /tmp/fetch_codex.py "$TARGETARCH" /tmp/codex

FROM gateway AS collector
COPY --from=codex-download --chmod=0555 /tmp/codex /usr/local/bin/codex
COPY --chmod=0555 collector.py codex_rpc.py /opt/llm-routing/
ENTRYPOINT ["python", "/opt/llm-routing/collector.py"]
CMD ["watch"]
