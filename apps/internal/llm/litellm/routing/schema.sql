BEGIN;
CREATE SCHEMA IF NOT EXISTS llm_routing;
REVOKE ALL ON SCHEMA llm_routing FROM PUBLIC;
GRANT USAGE ON SCHEMA llm_routing TO llm_routing_gateway, llm_routing_collector;

CREATE TABLE IF NOT EXISTS llm_routing.quota (
    name text PRIMARY KEY CHECK (name = 'subscription'),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    observation jsonb NOT NULL
);

CREATE TABLE IF NOT EXISTS llm_routing.attempt (
    id uuid PRIMARY KEY,
    admitted_at timestamptz NOT NULL,
    lease_until timestamptz NOT NULL,
    consumer text NOT NULL,
    session text,
    role text NOT NULL,
    deployment text NOT NULL,
    provider text NOT NULL CHECK (provider IN ('codex', 'openrouter')),
    token_units bigint NOT NULL CHECK (token_units >= 0),
    reserved_microusd bigint NOT NULL CHECK (reserved_microusd >= 0),
    outcome text CHECK (outcome IN ('completed', 'failed')),
    settled_at timestamptz,
    actual_tokens bigint CHECK (actual_tokens >= 0),
    actual_microusd bigint CHECK (actual_microusd >= 0)
);
CREATE INDEX IF NOT EXISTS routing_attempt_time ON llm_routing.attempt (admitted_at);
CREATE INDEX IF NOT EXISTS routing_attempt_consumer ON llm_routing.attempt (consumer, admitted_at);
CREATE INDEX IF NOT EXISTS routing_attempt_session ON llm_routing.attempt (consumer, session, role, admitted_at DESC)
    WHERE session IS NOT NULL;
CREATE INDEX IF NOT EXISTS routing_attempt_provider ON llm_routing.attempt (provider, admitted_at DESC);

GRANT SELECT ON llm_routing.quota TO llm_routing_gateway;
GRANT SELECT, INSERT, UPDATE ON llm_routing.quota TO llm_routing_collector;
GRANT SELECT, INSERT, UPDATE ON llm_routing.attempt TO llm_routing_gateway;
GRANT DELETE ON llm_routing.attempt TO llm_routing_collector;
GRANT SELECT (admitted_at) ON llm_routing.attempt TO llm_routing_collector;
COMMIT;
