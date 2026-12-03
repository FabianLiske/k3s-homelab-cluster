#!/bin/sh
set -eu

probe_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
image=ghcr.io/berriai/litellm@sha256:ce00096d012719d58c52cecfa373f7c6256dd1b0ff08f6fa607e10e9628f1f46

exec docker run --rm --pull never --network none \
    --env "LITELLM_RUST=${LITELLM_RUST-}" \
    --env "LITELLM_RUST_FIRST=${LITELLM_RUST_FIRST-}" \
    --mount "type=bind,src=$probe_dir,dst=/probe,readonly" \
    --entrypoint python "$image" /probe/probe.py "$@"
