#!/bin/sh
set -eu
root=$(CDPATH='' cd -- "$(dirname -- "$0")/../.." && pwd)
image=${ROUTING_TEST_IMAGE:-llm-routing-gateway:test}
postgres=docker.io/library/postgres@sha256:97fb53376be3e4fb1a8a61421daa69dcc3bf2fa39bda3259f5245f9a455af1a9
db=$(docker run --detach --rm --pull never --network none \
    --env POSTGRES_DB=probe --env POSTGRES_USER=probe --env POSTGRES_PASSWORD=fixture-only \
    --mount "type=bind,src=$root/apps/internal/llm/litellm/routing,dst=/schema,readonly" "$postgres")
trap 'docker stop "$db" >/dev/null' EXIT
for attempt in $(seq 1 60); do
    if docker exec "$db" pg_isready -h 127.0.0.1 -U probe -d probe >/dev/null 2>&1; then
        break
    fi
    sleep 1
done
docker exec -e ROUTING_GATEWAY_PASSWORD=fixture-gateway -e ROUTING_COLLECTOR_PASSWORD=fixture-collector "$db" \
    psql -v ON_ERROR_STOP=1 -U probe -d probe -f /schema/bootstrap.sql >/dev/null
docker run --rm --pull never --network "container:$db" \
    --env DATABASE_URL=postgresql://probe:fixture-only@127.0.0.1:5432/probe \
    --env LITELLM_LOCAL_MODEL_COST_MAP=True \
    --env ROUTING_DB_HOST=127.0.0.1 --env ROUTING_DB_PASSWORD=fixture-gateway \
    --mount "type=bind,src=$root/containers/litellm-routing/native_test.py,dst=/test/native_test.py,readonly" \
    --mount "type=bind,src=$root/experiments/llm-routing/probe.py,dst=/test/probe.py,readonly" \
    --mount "type=bind,src=$root/apps/internal/llm/litellm,dst=/manifests,readonly" \
    --entrypoint python "$image" /test/native_test.py
