-- Dedicated Airflow metadata database for the optional "pipeline" Compose profile.
-- Runs once, on a fresh Postgres volume, alongside 01_roles.sql.
SELECT 'CREATE DATABASE airflow OWNER finpath'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'airflow')
\gexec
