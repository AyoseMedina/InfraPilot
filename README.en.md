# InfraPilot

> Open-source infrastructure monitoring and IT automation platform built with Python.

[🇪🇸 Español](README.md) · 🇬🇧 English

InfraPilot is a lightweight platform designed to monitor, inventory, and automate Windows and Linux infrastructure from a centralized dashboard.

The project was created to demonstrate how common IT operations tasks can be integrated into a single platform using **Python, FastAPI, Docker, SQL, system administration, automation, and infrastructure monitoring**.

---

## 🚀 Features

InfraPilot provides a centralized view of your infrastructure and allows administrators to monitor servers, services, resources, and automated tasks.

### Infrastructure Monitoring

- CPU usage
- Memory usage
- Disk usage
- System uptime
- Hostname and operating system
- Network information
- Server availability
- HTTP endpoint checks
- TCP port checks

### Windows & Linux Support

InfraPilot agents can run on:

- Windows Server
- Windows 10 / 11
- Debian
- Ubuntu
- Other Linux distributions

The platform normalizes system information regardless of the operating system: the same `SystemSnapshot` is produced on every platform, and service states are mapped to `running` / `stopped` / `unknown` whether they come from `systemctl` or the Windows SCM.

### Service Monitoring

Monitor important services such as Docker, Nginx, Apache, SSH, SQL Server, PostgreSQL, MySQL and Windows Services.

Example:

```text
SRV-SQL-01
├── OS: Windows Server 2022
├── CPU: 24%
├── RAM: 61%
├── Disk: 72%
├── SQL Server: Running
└── Last Check: 20 seconds ago
```

---

## ⚙️ Automation

InfraPilot can execute predefined administrative tasks on registered systems:

```text
restart_service              start_service               stop_service
service_status               restart_docker_container    docker_ps
database_backup              rotate_logs                 clear_temp_files
check_disk_space             test_database_connectivity  check_system_updates
```

For security reasons, InfraPilot does **not** expose unrestricted remote shell access. Only predefined and authorized automation tasks can be executed, and every parameter is validated against a pattern that rejects shell metacharacters. See [docs/en/AGENT.md](docs/en/AGENT.md).

---

## 🖥️ Dashboard

The dashboard at `http://localhost:8000/` provides a centralized overview of the infrastructure — counters, per-server cards with live CPU/RAM/disk bars, and the active alert table. It is plain HTML/CSS/JS served by FastAPI: no build step, no npm.

It ships in **Spanish by default**, with an **ES/EN** switcher in the top bar that remembers your choice.

```text
INFRASTRUCTURE STATUS

🟢 SRV-SQL-01              🟢 SRV-WEB-01
Windows Server 2022        Debian 13

CPU       28%              CPU       12%
RAM       61%              RAM       37%
Disk      68%              Disk      42%

SQL Server   Running       Nginx     Running
Backup       2 hours ago   Docker    Running


🟡 NAS-01                  🔴 SRV-APP-02

Disk         87%           app service   STOPPED
```

---

# 🏗️ Architecture

InfraPilot uses a central API with lightweight agents installed on monitored systems.

```text
                         ┌────────────────────┐
                         │     Web UI         │
                         │    Dashboard       │
                         └─────────┬──────────┘
                                   │ REST API
                         ┌─────────▼──────────┐
                         │      FastAPI       │
                         │     InfraPilot     │
                         └───────┬───┬────────┘
                                 │   │
                ┌────────────────┘   └────────────────┐
       ┌────────▼────────┐                   ┌────────▼────────┐
       │   PostgreSQL    │                   │      Redis      │
       │                 │                   │                 │
       │ Inventory       │                   │ Reserved for a  │
       │ Metrics         │                   │ future job queue│
       │ Users           │                   └─────────────────┘
       │ Automation      │
       └─────────────────┘

                         Secure API communication
                                  │
               ┌──────────────────┼──────────────────┐
               ▼                  ▼                  ▼
        ┌────────────┐     ┌────────────┐     ┌────────────┐
        │   Linux    │     │  Windows   │     │ SQL Server │
        │   Agent    │     │   Agent    │     │            │
        └────────────┘     └────────────┘     └────────────┘
```

Periodic work (offline detection, HTTP/TCP checks, stale-job expiry, metric retention) runs on an in-process asyncio scheduler, so a single container is enough to get started. Redis is provisioned by `docker-compose.yml` and reserved for a distributed queue in a later version — the current release does not depend on it.

Details: [docs/en/ARCHITECTURE.md](docs/en/ARCHITECTURE.md).

---

# 🧰 Tech Stack

**Backend** — Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0
**Database** — PostgreSQL (SQLite out of the box; MySQL / SQL Server reachable as automation targets)
**Infrastructure** — Docker, Docker Compose, Redis
**Monitoring** — psutil, HTTP health checks, TCP socket checks, native Windows/Linux service monitoring
**Authentication** — JWT (PyJWT), bcrypt, role-based access control
**Testing** — Pytest (337 tests, 95% coverage)
**CI/CD** — GitHub Actions (Linux + Windows, Python 3.11–3.13, PostgreSQL, Docker build)

---

# 📁 Project Structure

```text
infrapilot/
│
├── api/
│   ├── routes/        auth, users, servers, checks, alerts, automation, agent, audit, dashboard
│   ├── models/        SQLAlchemy ORM + enums
│   ├── schemas/       Pydantic request/response models
│   ├── services/      alert engine, metrics, automation, task catalog, scheduler
│   ├── config.py      environment-driven settings
│   ├── database.py    engine and session management
│   ├── security.py    hashing, JWT, agent tokens
│   ├── deps.py        auth + RBAC dependencies
│   ├── middleware.py  rate limiting, request logging
│   └── main.py        application factory
│
├── agent/
│   ├── collectors/    system metrics, service states, endpoint probes
│   ├── automation/    whitelisted task executors + registry
│   ├── services/      API client
│   ├── runner.py      safe subprocess execution (argv, shell=False)
│   └── agent.py       CLI and main loop
│
├── frontend/          dashboard (index.html, app.js, i18n.js, styles.css)
├── database/          PostgreSQL bootstrap
├── tests/             pytest suite
├── scripts/           manage.py, seed_demo.py
├── docs/              Spanish docs (English set under docs/en/)
├── .github/workflows/ ci.yml
│
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
├── LICENSE
├── README.md          (Spanish)
└── README.en.md       (English)
```

---

# 🔌 Agent

Each monitored server runs a lightweight Python agent whose only third-party dependency is `psutil`. It collects system information, periodically sends metrics to the InfraPilot API, and executes the automation jobs the API hands it.

Example payload:

```json
{
  "hostname": "srv-web-01",
  "os": "Debian 13",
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

Quick check on any machine:

```bash
python -m agent.agent selftest    # verify collectors and executors
python -m agent.agent collect     # print a report without sending it
python -m agent.agent run         # report on an interval
```

Full guide: [docs/en/AGENT.md](docs/en/AGENT.md).

---

# 🔐 Security

- No unrestricted remote shell — automation is a server-side whitelist
- API authentication with JWT access + refresh tokens
- Role-based permissions, re-checked from the database on every request
- Agent authentication with tokens stored as SHA-256 digests
- Secrets from environment variables only
- Input validation on every endpoint (Pydantic) and every task parameter (catalog patterns)
- Audit logging of administrative actions
- In-process API rate limiting

Roles:

```text
Administrator
Operator
Viewer
```

Permissions:

| Action | Admin | Operator | Viewer |
|---|---:|---:|---:|
| View servers | ✅ | ✅ | ✅ |
| View metrics | ✅ | ✅ | ✅ |
| Run automation | ✅ | ✅ | ❌ |
| Resolve alerts | ✅ | ✅ | ❌ |
| Add servers | ✅ | ❌ | ❌ |
| Manage users | ✅ | ❌ | ❌ |
| Delete servers | ✅ | ❌ | ❌ |
| Read audit log | ✅ | ❌ | ❌ |

---

# 🗄️ Database

InfraPilot stores infrastructure information in PostgreSQL (or SQLite for development).

Main entities:

```text
Users            Servers          AgentTokens      Metrics
ServiceStatuses  EndpointChecks   Alerts           AuditLogs
AutomationTasks  AutomationExecutions
```

Relationships:

```text
Server
  ├── Metrics                (time series, retention configurable)
  ├── ServiceStatuses        (current state, one row per service)
  ├── EndpointChecks         (HTTP / TCP)
  ├── Alerts
  ├── AgentTokens
  └── AutomationExecutions ── AutomationTask
```

Deleting a server cascades to everything attached to it. Every timestamp is stored as naive UTC and serialized with a `Z` suffix.

---

# 🐳 Running with Docker

```bash
git clone https://github.com/AyoseMedina/InfraPilot.git
cd InfraPilot
cp .env.example .env
```

Edit `.env` and set at least `INFRAPILOT_JWT_SECRET` and `INFRAPILOT_ADMIN_PASSWORD` — `docker compose` refuses to start without them:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Then:

```bash
docker compose up -d
```

| URL | Content |
|---|---|
| `http://localhost:8000` | Dashboard |
| `http://localhost:8000/docs` | Swagger UI |
| `http://localhost:8000/health` | Health probe |

The stack starts PostgreSQL, Redis and the API. The API creates its schema and the first administrator on the first start.

---

# 💻 Development

```bash
python -m venv .venv
source .venv/bin/activate          # Linux
.venv\Scripts\activate             # Windows

pip install -r requirements-dev.txt
```

Load some demo infrastructure and start the API:

```bash
python scripts/seed_demo.py
uvicorn api.main:app --reload
```

Sign in with `admin` / `InfraPilot123!` (demo data only).

Administrative CLI:

```bash
python scripts/manage.py create-user alice --role operator
python scripts/manage.py add-server srv-web-01 --os "Debian 13"
python scripts/manage.py issue-token srv-web-01
python scripts/manage.py maintenance
```

---

# 🧪 Testing

```bash
pytest
```

With coverage:

```bash
pytest --cov=api --cov=agent --cov-report=term-missing
```

337 tests, 95% coverage. The suite runs on in-memory SQLite with the scheduler and rate limiter disabled; CI additionally runs it against PostgreSQL. The agent tests drive the real agent code against the real API, so both halves are exercised together.

Linting:

```bash
ruff check api agent tests
```

---

# 📡 API

```text
POST   /api/v1/auth/login
POST   /api/v1/auth/refresh
GET    /api/v1/auth/me

GET    /api/v1/servers
POST   /api/v1/servers
GET    /api/v1/servers/{id}
PATCH  /api/v1/servers/{id}
DELETE /api/v1/servers/{id}

GET    /api/v1/servers/{id}/metrics
GET    /api/v1/servers/{id}/metrics/stats
GET    /api/v1/servers/{id}/services
POST   /api/v1/servers/{id}/tokens

GET    /api/v1/alerts
POST   /api/v1/alerts/{id}/resolve

GET    /api/v1/automation/catalog
POST   /api/v1/automation/tasks
POST   /api/v1/automation/tasks/{id}/execute
GET    /api/v1/automation/executions

POST   /api/v1/agent/report
GET    /api/v1/agent/jobs
POST   /api/v1/agent/jobs/{id}/result

GET    /api/v1/dashboard/overview
GET    /api/v1/audit
GET    /health
```

Interactive documentation is provided by FastAPI through Swagger UI. Full reference: [docs/en/API.md](docs/en/API.md).

---

# 🤖 Example Automation

Automation tasks are predefined by the platform in `api/services/task_catalog.py`:

```python
TaskDefinition(
    key="restart_service",
    display_name="Restart service",
    description="Restart a system service (systemd on Linux, SCM on Windows).",
    dangerous=True,
    parameters=(ParameterSpec("service", "Name of the service to restart."),),
)
```

An administrator can execute:

```text
Restart nginx
```

but cannot execute an arbitrary command:

```bash
rm -rf /                       # not a catalog task → 422 unknown automation task
nginx; rm -rf /                # invalid parameter value → 422
```

The agent re-validates against the same catalog before running anything, and executes commands as argument vectors with `shell=False`. This keeps remote automation controlled and auditable.

---

# 📊 Alerts

InfraPilot generates alerts from configurable thresholds:

| Rule | Default | Severity |
|---|---|---|
| CPU sustained | > 90% for 5 minutes | critical |
| RAM | > 90% | critical |
| Disk | > 85% | warning |
| Server offline | no report for 120 s | critical |
| Critical service stopped | state = `stopped` | critical |
| HTTP endpoint unavailable | status ≠ expected | critical |
| TCP port unreachable | connection refused | critical |

Alerts are idempotent: at most one active alert per condition per server, resolved automatically when the condition clears. Thresholds are set through `INFRAPILOT_CPU_THRESHOLD`, `INFRAPILOT_MEMORY_THRESHOLD`, `INFRAPILOT_DISK_THRESHOLD`, `INFRAPILOT_OFFLINE_AFTER_SECONDS`.

Future versions may support notification integrations such as Email, Microsoft Teams, Telegram, Slack and Webhooks.

---

# 📝 Audit Log

Administrative actions are recorded and exposed at `GET /api/v1/audit`:

```text
2026-08-14 10:21:32

User:      operator
Action:    execute_automation_task
Target:    srv-web-01
Details:   {"task_key": "restart_service", "parameters": {"service": "nginx"}}
Result:    SUCCESS
```

Logins (including failures), user and server changes, token issue/revocation, alert resolutions and every automation execution are traced. Plaintext secrets never reach the log — only token prefixes.

---

# 🗺️ Roadmap

## v0.1 — Core

- [x] FastAPI backend
- [x] PostgreSQL database
- [x] Server inventory
- [x] Linux agent
- [x] Windows agent
- [x] CPU monitoring
- [x] RAM monitoring
- [x] Disk monitoring
- [x] Uptime monitoring
- [x] Basic dashboard

## v0.2 — Monitoring

- [x] Service monitoring
- [x] HTTP monitoring
- [x] TCP port monitoring
- [x] Alert engine
- [x] Metric history
- [x] Server status history

## v0.3 — Automation

- [x] Automation engine
- [x] Linux service management
- [x] Windows service management
- [x] Docker container management
- [x] Database backup tasks
- [x] Automation execution history

## v0.4 — Security

- [x] User authentication
- [x] JWT
- [x] Role-based access control
- [x] Agent authentication
- [x] Audit logs
- [x] API rate limiting

## v0.5 — DevOps

- [x] Docker image
- [x] Docker Compose stack
- [x] GitHub Actions
- [x] Automated testing
- [x] Code coverage
- [ ] Automated releases

## v1.0

- [ ] Production-ready deployment (multi-replica scheduler, migrations)
- [ ] Full documentation
- [ ] Agent auto-registration
- [ ] Alert notifications
- [x] Infrastructure overview
- [x] Historical metrics
- [x] Bilingual dashboard (ES/EN)
- [ ] Automation dashboard

---

# 🎯 Project Goals

InfraPilot is primarily an engineering project focused on demonstrating the integration of different areas of IT:

```text
Python Development + Linux Administration + Windows Administration
+ Networking + Databases + Automation + DevOps
+ Infrastructure Monitoring + Security
```

The objective is not to replace enterprise monitoring solutions such as Zabbix, PRTG or Nagios. Instead, InfraPilot explores how infrastructure management tools can be designed and implemented from the ground up using modern Python technologies.

---

# 💡 Why InfraPilot?

IT professionals frequently work across multiple platforms and tools. Monitoring may live in one application, automation scripts in another location, server inventory in spreadsheets, and alerts in different services.

InfraPilot explores a different approach:

> **Monitor, understand and automate infrastructure from one place.**

---

# 👨‍💻 Author

**Ayose Medina** — IT Manager · Python Developer · Systems Administrator

GitHub: https://github.com/AyoseMedina

---

# 📄 License

MIT — see [LICENSE](LICENSE).

---

⭐ If you find InfraPilot interesting, consider giving the project a star.
