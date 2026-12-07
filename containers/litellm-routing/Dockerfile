# syntax=docker/dockerfile:1
ARG LITELLM_IMAGE=ghcr.io/berriai/litellm@sha256:ce00096d012719d58c52cecfa373f7c6256dd1b0ff08f6fa607e10e9628f1f46
FROM ${LITELLM_IMAGE} AS routing
ENV PYTHONPATH=/opt/llm-routing PYTHONDONTWRITEBYTECODE=1
COPY --chmod=0555 routing_config.py routing_hook.py routing_store.py routing_policy.py /opt/llm-routing/

FROM ${LITELLM_IMAGE} AS chatgpt-auth-patch
USER 0:0
COPY --chmod=0444 chatgpt-auth-refresh.patch /tmp/chatgpt-auth-refresh.patch
RUN apk add --no-cache patch \
    && cp /app/.venv/lib/python3.13/site-packages/litellm/llms/chatgpt/authenticator.py /tmp/authenticator.py \
    && patch --batch --forward --fuzz=0 /tmp/authenticator.py /tmp/chatgpt-auth-refresh.patch

FROM routing AS gateway
COPY --from=chatgpt-auth-patch --chmod=0644 /tmp/authenticator.py /app/.venv/lib/python3.13/site-packages/litellm/llms/chatgpt/authenticator.py

FROM --platform=$BUILDPLATFORM ${LITELLM_IMAGE} AS codex-download
ARG TARGETARCH
COPY --chmod=0444 fetch_codex.py /tmp/fetch_codex.py
RUN python /tmp/fetch_codex.py "$TARGETARCH" /tmp/codex

FROM routing AS collector
COPY --from=codex-download --chmod=0555 /tmp/codex /usr/local/bin/codex
COPY --chmod=0555 collector.py codex_rpc.py /opt/llm-routing/
ENTRYPOINT ["python", "/opt/llm-routing/collector.py"]
CMD ["watch"]
