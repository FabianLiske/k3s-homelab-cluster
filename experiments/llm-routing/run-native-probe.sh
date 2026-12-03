#!/bin/sh
set -eu

probe_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
image=ghcr.io/berriai/litellm@sha256:ce00096d012719d58c52cecfa373f7c6256dd1b0ff08f6fa607e10e9628f1f46
postgres_image=docker.io/library/postgres@sha256:97fb53376be3e4fb1a8a61421daa69dcc3bf2fa39bda3259f5245f9a455af1a9
db=$(docker run --detach --rm --pull never --network none \
    --env POSTGRES_DB=probe --env POSTGRES_USER=probe --env POSTGRES_PASSWORD=fixture-only \
    "$postgres_image")
trap 'docker stop "$db" >/dev/null' EXIT
for attempt in $(seq 1 60); do
    if docker exec "$db" pg_isready -h 127.0.0.1 -U probe -d probe >/dev/null 2>&1; then
        docker run --rm --pull never --network "container:$db" \
            --env DATABASE_URL=postgresql://probe:fixture-only@127.0.0.1:5432/probe \
            --mount "type=bind,src=$probe_dir,dst=/probe,readonly" \
            --entrypoint python "$image" /probe/probe.py --native
        exit
    fi
    sleep 1
done
echo "Disposable database did not become ready" >&2
exit 1
