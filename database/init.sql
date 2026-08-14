-- InfraPilot PostgreSQL bootstrap.
--
-- The application creates its own tables from the SQLAlchemy models on
-- startup, so this file only prepares the database itself.

-- Case-insensitive comparisons and text search helpers.
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Keep timestamps unambiguous: InfraPilot stores every value as naive UTC.
SET TIME ZONE 'UTC';
