\set ON_ERROR_STOP on
\getenv gateway_password ROUTING_GATEWAY_PASSWORD
\getenv collector_password ROUTING_COLLECTOR_PASSWORD
SET log_statement = 'none';
SET log_min_error_statement = 'panic';
SELECT format('CREATE ROLE %I NOLOGIN', name)
FROM (VALUES ('llm_routing_gateway'), ('llm_routing_collector')) AS names(name)
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = name) \gexec
ALTER ROLE llm_routing_gateway LOGIN PASSWORD :'gateway_password';
ALTER ROLE llm_routing_collector LOGIN PASSWORD :'collector_password';
SELECT 'CREATE DATABASE litellm_routing'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'litellm_routing') \gexec
REVOKE ALL ON DATABASE litellm_routing FROM PUBLIC;
GRANT CONNECT ON DATABASE litellm_routing TO llm_routing_gateway, llm_routing_collector;
\connect litellm_routing
\ir schema.sql
