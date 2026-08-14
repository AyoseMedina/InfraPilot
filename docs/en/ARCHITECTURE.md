# Architecture

[🇪🇸 Español](../ARCHITECTURE.md) · 🇬🇧 English

## Layers

```text
frontend/            static dashboard (vanilla JS, served by FastAPI at /)
        │  REST + JWT
api/routes/          HTTP surface, validation, RBAC, audit calls
api/services/        business logic (no FastAPI imports)
api/models/          SQLAlchemy 2.0 ORM
        │
PostgreSQL / SQLite
        ▲
        │  REST + X-Agent-Token
agent/               collectors, whitelisted task executors, API client
```

The rule that keeps the codebase testable: **routers never contain logic**, and
**services never import FastAPI**. Every service function takes a `Session` and
returns plain objects, which is why most of the suite can exercise them
directly without going through HTTP.

## Request flows

### Agent report

```text
agent          POST /api/v1/agent/report  (X-Agent-Token)
  └─ deps.get_current_agent_server        resolve token → server, stamp last_used_at
     └─ metric_service.ingest_report
        ├─ record_metric                  insert a sample, refresh last_seen_at
        ├─ upsert_services                one row per (server, service)
        └─ alert_engine
           ├─ evaluate_metric             CPU (sustained) / RAM / disk / back-online
           └─ evaluate_services           critical services that stopped
  └─ automation_service.count_pending     tells the agent whether to poll for jobs
```

### Automation

```text
operator       POST /api/v1/automation/tasks/{id}/execute
  └─ task_catalog.validate_task           whitelist + parameter patterns
  └─ AutomationExecution(status=pending)
  └─ audit_service.record

agent          GET  /api/v1/agent/jobs    → claim_jobs() marks them running
  └─ registry.execute                     re-validates against the same catalog
     └─ runner.run_command                argv list, shell=False, always
agent          POST /api/v1/agent/jobs/{id}/result
  └─ complete_execution + audit entry
```

The catalog in `api/services/task_catalog.py` is the single source of truth,
imported by both sides. A task that is not declared there cannot be stored,
queued or executed — and the agent validates a second time so a compromised API
still cannot make it run something else.

## Alert engine

`api/services/alert_engine.py` is idempotent by construction: for each
`(server, alert_type, subject)` at most one alert is `active`. Re-evaluating a
condition refreshes the existing alert instead of creating a new one; when the
condition clears, the alert is resolved.

| Rule | Condition | Severity |
|---|---|---|
| `cpu_high` | above the threshold across ≥2 samples spanning ≥80% of the window | critical |
| `memory_high` | latest sample above the threshold | critical |
| `disk_high` | latest sample above the threshold | warning |
| `server_offline` | no report within `OFFLINE_AFTER_SECONDS` | critical |
| `service_down` | a service flagged critical reports `stopped` | critical |
| `http_down` / `tcp_down` | endpoint check failed | critical |

The coverage requirement on `cpu_high` is what prevents a single spike — or a
burst of samples from a freshly started agent — from being mistaken for five
minutes of sustained load.

## Background work

`api/services/scheduler.py` runs `run_maintenance_cycle` on an asyncio task
inside the API process: offline detection, endpoint checks, stale-job expiry and
metric retention. It is a pure function of a `Session`, so it is also exposed as
`POST /api/v1/dashboard/maintenance` and used directly by the tests.

Redis is shipped in `docker-compose.yml` and reserved for a future distributed
queue; the current version does not depend on it. Running several API replicas
today means either disabling the scheduler on all but one
(`INFRAPILOT_SCHEDULER_ENABLED=false`) or accepting duplicated cycles — they are
idempotent, only wasteful.

## Time handling

Every timestamp is stored as **naive UTC** (`api/utils.utcnow`). Serialisation
appends `Z` through the `UTCDateTime` annotation. This keeps comparisons
identical on SQLite and PostgreSQL, where timezone-aware columns behave
differently.

## Security model

* Passwords: SHA-256 pre-hash then bcrypt (`bcrypt_sha256`), so inputs longer
  than bcrypt's 72-byte limit are not silently truncated.
* JWT: HS256, typed tokens (`access` / `refresh`); a refresh token is rejected
  where an access token is required.
* Roles are re-read from the database on every request, so deactivating or
  demoting a user takes effect immediately without waiting for token expiry.
* Agent tokens: 32 random bytes, stored as a SHA-256 digest; the plaintext is
  shown exactly once, at creation.
* No unrestricted remote shell: see the automation flow above.
* Rate limiting is a fixed window per client identity, in-process. Behind a load
  balancer, enforce it at the ingress instead.

## Languages

The **dashboard** ships in Spanish by default and offers English through the switcher: the strings live in `frontend/i18n.js`, and `tests/test_frontend.py` asserts both catalogues declare the same keys.

The **API** (routes, JSON fields, error messages) stays in English because it is part of the contract, not the interface. The dashboard rebuilds the values the API pre-formats — alert messages, `last_seen_human`, `uptime_human` — from the structured fields of the response (`alert_type`, `value`, `threshold`, `subject`, `last_seen_at`, `uptime_seconds`), so the whole UI is localised without the API having to know the user's language.

The **code** (identifiers, docstrings, comments) is also English, the usual convention in the Python ecosystem.
