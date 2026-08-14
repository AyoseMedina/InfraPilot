# API reference

[🇪🇸 Español](../API.md) · 🇬🇧 English

Base path: `/api/v1`. Interactive documentation: `/docs`.

Authentication is a JWT bearer token for humans and an `X-Agent-Token` header
for agents. Roles: `viewer` < `operator` < `admin`.

## Auth

| Method | Path | Role | Description |
|---|---|---|---|
| POST | `/auth/login` | — | Exchange username/password for a token pair |
| POST | `/auth/refresh` | — | Exchange a refresh token for a new pair |
| GET | `/auth/me` | viewer | Current profile |
| POST | `/auth/change-password` | viewer | Change your own password |

```bash
curl -X POST localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"..."}'
```

## Users

| Method | Path | Role |
|---|---|---|
| GET | `/users` | admin |
| POST | `/users` | admin |
| GET | `/users/{id}` | admin |
| PATCH | `/users/{id}` | admin |
| DELETE | `/users/{id}` | admin |

The last active administrator cannot be demoted, deactivated or deleted.

## Servers

| Method | Path | Role |
|---|---|---|
| GET | `/servers` | viewer |
| POST | `/servers` | admin |
| GET | `/servers/{id}` | viewer |
| PATCH | `/servers/{id}` | admin |
| DELETE | `/servers/{id}` | admin |
| GET | `/servers/{id}/metrics` | viewer |
| GET | `/servers/{id}/metrics/stats` | viewer |
| GET | `/servers/{id}/services` | viewer |
| GET | `/servers/{id}/tokens` | admin |
| POST | `/servers/{id}/tokens` | admin |
| DELETE | `/servers/{id}/tokens/{token_id}` | admin |

`GET /servers` returns each server with its derived `status`
(`online` / `warning` / `critical` / `offline` / `unknown`), its latest sample
and counters. Query parameters: `environment`, `active_only`, `limit`, `offset`.

## Checks

| Method | Path | Role |
|---|---|---|
| GET | `/checks` | viewer |
| POST | `/servers/{id}/checks` | admin |
| PATCH | `/checks/{id}` | admin |
| DELETE | `/checks/{id}` | admin |
| POST | `/checks/{id}/run` | operator |

`check_type` is `http` (compares the status code with `expected_status`) or
`tcp` (requires `port`).

## Alerts

| Method | Path | Role |
|---|---|---|
| GET | `/alerts` | viewer |
| GET | `/alerts/thresholds` | viewer |
| GET | `/alerts/{id}` | viewer |
| POST | `/alerts/{id}/resolve` | operator |

Filters: `server_id`, `alert_status`, `alert_type`.

## Automation

| Method | Path | Role |
|---|---|---|
| GET | `/automation/catalog` | viewer |
| GET | `/automation/tasks` | viewer |
| POST | `/automation/tasks` | admin |
| GET | `/automation/tasks/{id}` | viewer |
| PATCH | `/automation/tasks/{id}` | admin |
| DELETE | `/automation/tasks/{id}` | admin |
| POST | `/automation/tasks/{id}/execute` | operator |
| GET | `/automation/executions` | viewer |
| GET | `/automation/executions/{id}` | viewer |

`execute` returns `202` with a `pending` execution; the agent picks it up on its
next poll. Parameters are validated against the catalog on the way in, and
again by the agent before anything runs.

## Agent

Authenticated with `X-Agent-Token`.

| Method | Path | Description |
|---|---|---|
| POST | `/agent/report` | Submit metrics and service states |
| GET | `/agent/jobs` | Claim up to `limit` pending jobs (marks them `running`) |
| POST | `/agent/jobs/{id}/result` | Report the outcome of a job |

Report payload:

```json
{
  "hostname": "srv-web-01",
  "os": "Debian 13",
  "ip_address": "10.0.0.10",
  "agent_version": "0.5.0",
  "cpu_percent": 12.4,
  "memory_percent": 37.2,
  "disk_percent": 42.8,
  "uptime_seconds": 843920,
  "services": [
    {"name": "nginx", "state": "running", "is_critical": true},
    {"name": "docker", "state": "running", "is_critical": true}
  ]
}
```

The hostname must match the server the token belongs to, otherwise the report is
rejected with `403`.

## Dashboard, audit and health

| Method | Path | Role |
|---|---|---|
| GET | `/dashboard/overview` | viewer |
| POST | `/dashboard/maintenance` | admin |
| GET | `/audit` | admin |
| GET | `/health` | — (no prefix: `/health`) |

## Status codes

| Code | Meaning |
|---|---|
| 401 | Missing, expired or invalid credentials |
| 403 | Authenticated but the role is insufficient (or a hostname mismatch) |
| 404 | Unknown resource |
| 409 | Conflict (duplicate hostname/username, already-resolved alert, replayed job result) |
| 422 | Validation failure, including a rejected automation parameter |
| 429 | Rate limit exceeded |
