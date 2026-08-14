# InfraPilot

> Open-source infrastructure monitoring and IT automation platform built with Python.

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

The platform is designed to normalize system information regardless of the operating system.

### Service Monitoring

Monitor important services such as:

- Docker
- Nginx
- Apache
- SSH
- SQL Server
- PostgreSQL
- MySQL
- Windows Services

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

InfraPilot can execute predefined administrative tasks on registered systems.

Examples:

```text
Restart service
Restart Docker container
Run database backup
Rotate logs
Clear temporary files
Check disk space
Test database connectivity
Check system updates
```

For security reasons, InfraPilot does **not** expose unrestricted remote shell access.

Only predefined and authorized automation tasks can be executed.

---

## 🖥️ Dashboard

The dashboard provides a centralized overview of the infrastructure.

Example:

```text
INFRASTRUCTURE STATUS

🟢 SRV-SQL-01
Windows Server 2022

CPU       28%
RAM       61%
Disk      68%

SQL Server        Running
Backup            2 hours ago


🟢 SRV-WEB-01
Debian

CPU       12%
RAM       37%
Disk      42%

Nginx             Running
Docker            6 containers


🟡 NAS-01

Disk              87%
Backup            OK


🔴 SRV-APP-02

HTTP Service      DOWN
```

---

# 🏗️ Architecture

InfraPilot uses a central API with lightweight agents installed on monitored systems.

```text
                         ┌────────────────────┐
                         │                    │
                         │     Web UI         │
                         │    Dashboard       │
                         │                    │
                         └─────────┬──────────┘
                                   │
                                   │ REST API
                                   │
                         ┌─────────▼──────────┐
                         │                    │
                         │      FastAPI       │
                         │     InfraPilot     │
                         │                    │
                         └───────┬───┬────────┘
                                 │   │
                ┌────────────────┘   └────────────────┐
                │                                     │
       ┌────────▼────────┐                   ┌────────▼────────┐
       │                 │                   │                 │
       │   PostgreSQL    │                   │      Redis      │
       │                 │                   │                 │
       │ Inventory       │                   │ Background Jobs │
       │ Metrics         │                   │ Task Queue      │
       │ Users           │                   │                 │
       │ Automation      │                   └─────────────────┘
       │                 │
       └─────────────────┘

                         Secure API communication

                                  │

               ┌──────────────────┼──────────────────┐
               │                  │                  │
               ▼                  ▼                  ▼

        ┌────────────┐     ┌────────────┐     ┌────────────┐
        │            │     │            │     │            │
        │   Linux    │     │  Windows   │     │ SQL Server │
        │   Agent    │     │   Agent    │     │            │
        │            │     │            │     │            │
        └────────────┘     └────────────┘     └────────────┘
```

---

# 🧰 Tech Stack

## Backend

- Python
- FastAPI
- Pydantic
- SQLAlchemy

## Database

- PostgreSQL

Optional integrations:

- Microsoft SQL Server
- MySQL
- SQLite

## Infrastructure

- Docker
- Docker Compose
- Redis

## Monitoring

- psutil
- HTTP health checks
- TCP socket checks
- Native Windows/Linux service monitoring

## Authentication

- JWT authentication
- Role-based access control

## Testing

- Pytest

## CI/CD

- GitHub Actions

---

# 📁 Project Structure

```text
infrapilot/
│
├── api/
│   ├── routes/
│   ├── models/
│   ├── schemas/
│   ├── services/
│   └── main.py
│
├── agent/
│   ├── collectors/
│   ├── automation/
│   ├── services/
│   └── agent.py
│
├── frontend/
│
├── database/
│
├── tests/
│
├── scripts/
│
├── docs/
│
├── docker/
│
├── .github/
│   └── workflows/
│
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
├── LICENSE
└── README.md
```

---

# 🔌 Agent

Each monitored server runs a lightweight Python agent.

The agent collects system information and periodically sends metrics to the InfraPilot API.

Example payload:

```json
{
  "hostname": "srv-web-01",
  "os": "Debian 13",
  "cpu": 12.4,
  "memory": 37.2,
  "disk": 42.8,
  "uptime": 843920,
  "services": {
    "nginx": "running",
    "docker": "running"
  }
}
```

The agent can also receive authorized automation jobs.

---

# 🔐 Security

Security is an important part of InfraPilot's architecture.

The project is designed around several principles:

- No unrestricted remote shell
- API authentication
- JWT access tokens
- Role-based permissions
- Agent authentication
- Secure secrets using environment variables
- Input validation
- Audit logging
- Restricted automation commands

Possible roles:

```text
Administrator
Operator
Viewer
```

Example permissions:

| Action | Admin | Operator | Viewer |
|---|---:|---:|---:|
| View servers | ✅ | ✅ | ✅ |
| View metrics | ✅ | ✅ | ✅ |
| Run automation | ✅ | ✅ | ❌ |
| Add servers | ✅ | ❌ | ❌ |
| Manage users | ✅ | ❌ | ❌ |
| Delete servers | ✅ | ❌ | ❌ |

---

# 🗄️ Database

InfraPilot stores infrastructure information inside PostgreSQL.

Main entities:

```text
Users
Servers
Agents
Metrics
Services
AutomationTasks
AutomationExecutions
Alerts
AuditLogs
```

Simplified relationships:

```text
Server
  │
  ├── Metrics
  │
  ├── Services
  │
  ├── Alerts
  │
  └── AutomationExecutions
```

---

# 🐳 Running with Docker

Clone the repository:

```bash
git clone https://github.com/YOUR_USERNAME/InfraPilot.git
cd InfraPilot
```

Create the environment file:

```bash
cp .env.example .env
```

Start the infrastructure:

```bash
docker compose up -d
```

The API will be available at:

```text
http://localhost:8000
```

FastAPI documentation:

```text
http://localhost:8000/docs
```

---

# 💻 Development

Create a virtual environment:

```bash
python -m venv .venv
```

Linux:

```bash
source .venv/bin/activate
```

Windows:

```powershell
.venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the API:

```bash
uvicorn api.main:app --reload
```

---

# 🧪 Testing

Run the test suite with:

```bash
pytest
```

With coverage:

```bash
pytest --cov=infrapilot
```

---

# 📡 API

InfraPilot exposes a REST API.

Example endpoints:

```text
GET    /api/v1/servers
POST   /api/v1/servers

GET    /api/v1/servers/{id}
DELETE /api/v1/servers/{id}

GET    /api/v1/servers/{id}/metrics
GET    /api/v1/servers/{id}/services

GET    /api/v1/alerts

POST   /api/v1/automation/tasks
POST   /api/v1/automation/tasks/{id}/execute

POST   /api/v1/auth/login
POST   /api/v1/auth/refresh
```

Interactive API documentation is automatically provided by FastAPI through Swagger UI.

---

# 🤖 Example Automation

Automation tasks are predefined by the platform.

Example:

```python
class RestartServiceTask:
    name = "restart_service"

    def execute(self, service_name: str):
        ...
```

An administrator could execute:

```text
Restart nginx
```

but would not be able to remotely execute arbitrary commands such as:

```bash
rm -rf /
```

This approach keeps remote automation controlled and auditable.

---

# 📊 Alerts

InfraPilot can generate alerts based on configurable thresholds.

Examples:

```text
CPU > 90% for 5 minutes

RAM > 90%

Disk > 85%

Server offline

HTTP endpoint unavailable

Critical service stopped

Database connection unavailable
```

Future versions may support notification integrations such as:

- Email
- Microsoft Teams
- Telegram
- Slack
- Webhooks

---

# 📝 Audit Log

Administrative actions are recorded.

Example:

```text
2026-08-14 10:21:32

User:
admin

Action:
restart_service

Target:
srv-web-01

Service:
nginx

Result:
SUCCESS
```

This makes infrastructure changes traceable and improves security.

---

# 🗺️ Roadmap

## v0.1 — Core

- [ ] FastAPI backend
- [ ] PostgreSQL database
- [ ] Server inventory
- [ ] Linux agent
- [ ] Windows agent
- [ ] CPU monitoring
- [ ] RAM monitoring
- [ ] Disk monitoring
- [ ] Uptime monitoring
- [ ] Basic dashboard

## v0.2 — Monitoring

- [ ] Service monitoring
- [ ] HTTP monitoring
- [ ] TCP port monitoring
- [ ] Alert engine
- [ ] Metric history
- [ ] Server status history

## v0.3 — Automation

- [ ] Automation engine
- [ ] Linux service management
- [ ] Windows service management
- [ ] Docker container management
- [ ] Database backup tasks
- [ ] Automation execution history

## v0.4 — Security

- [ ] User authentication
- [ ] JWT
- [ ] Role-based access control
- [ ] Agent authentication
- [ ] Audit logs
- [ ] API rate limiting

## v0.5 — DevOps

- [ ] Docker image
- [ ] Docker Compose stack
- [ ] GitHub Actions
- [ ] Automated testing
- [ ] Code coverage
- [ ] Automated releases

## v1.0

- [ ] Production-ready deployment
- [ ] Full documentation
- [ ] Agent auto-registration
- [ ] Alert notifications
- [ ] Infrastructure overview
- [ ] Historical metrics
- [ ] Automation dashboard

---

# 🎯 Project Goals

InfraPilot is primarily an engineering project focused on demonstrating the integration of different areas of IT:

```text
Python Development
        +
Linux Administration
        +
Windows Administration
        +
Networking
        +
Databases
        +
Automation
        +
DevOps
        +
Infrastructure Monitoring
        +
Security
```

The objective is not to replace enterprise monitoring solutions such as Zabbix, PRTG or Nagios.

Instead, InfraPilot explores how infrastructure management tools can be designed and implemented from the ground up using modern Python technologies.

---

# 💡 Why InfraPilot?

IT professionals frequently work across multiple platforms and tools.

Monitoring may live in one application, automation scripts in another location, server inventory in spreadsheets, and alerts in different services.

InfraPilot explores a different approach:

> **Monitor, understand and automate infrastructure from one place.**

---

# 👨‍💻 Author

**Ayose Medina**

IT Manager · Python Developer · Systems Administrator

Areas of interest:

- Python
- Linux
- Windows
- SQL
- IT Automation
- Infrastructure
- Networking
- DevOps
- Artificial Intelligence
- Cybersecurity

GitHub:

```text
https://github.com/AyoseMedina
```

---

# 📄 License

This project is released under the MIT License.

See:

```text
LICENSE
```

for more information.

---

⭐ If you find InfraPilot interesting, consider giving the project a star.