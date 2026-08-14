# Agent guide

[🇪🇸 Español](../AGENT.md) · 🇬🇧 English

The agent is a single Python process that collects metrics, reports them to the
API and executes the automation jobs the API hands it. Its only third-party
dependency is `psutil`.

## Install

```bash
# On the monitored machine
git clone https://github.com/AyoseMedina/InfraPilot.git
cd InfraPilot
pip install -r requirements-agent.txt
```

## Register the server and get a token

On the API host:

```bash
python scripts/manage.py add-server srv-web-01 --os "Debian 13" --ip 10.0.0.10
python scripts/manage.py issue-token srv-web-01
```

Or through the API (admin role required):

```bash
curl -X POST localhost:8000/api/v1/servers/1/tokens \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"name":"prod"}'
```

The plaintext token is shown **once**. Only its SHA-256 digest is stored.

## Run

```bash
export INFRAPILOT_API_URL=http://infrapilot.example.com:8000
export INFRAPILOT_AGENT_TOKEN=...        # from the step above
export INFRAPILOT_AGENT_SERVICES=nginx,docker,ssh

python -m agent.agent run
```

Commands:

| Command | Description |
|---|---|
| `run` | Collect and report on an interval until stopped (default) |
| `once` | Run a single cycle and exit — useful from cron or a scheduled task |
| `collect` | Print the report as JSON without contacting the API |
| `selftest` | Verify collectors work and every catalog task has an executor |

Flags: `--config agent.json`, `--api-url`, `--token`, `--interval`, `-v`.

## Configuration

Environment variables win over the JSON file.

| Variable | Default | Description |
|---|---|---|
| `INFRAPILOT_API_URL` | `http://localhost:8000` | API base URL |
| `INFRAPILOT_AGENT_TOKEN` | — | Agent token (required to report) |
| `INFRAPILOT_HOSTNAME` | system hostname | Must match the registered server |
| `INFRAPILOT_AGENT_INTERVAL` | `30` | Seconds between cycles |
| `INFRAPILOT_AGENT_SERVICES` | per-platform defaults | Comma-separated services to watch |
| `INFRAPILOT_AGENT_CRITICAL_SERVICES` | all watched | Services that raise an alert when stopped |
| `INFRAPILOT_AGENT_DISK_PATH` | `/` or `C:\` | Mount point reported as `disk_percent` |
| `INFRAPILOT_AGENT_BACKUP_DIR` | `backups` | Where `database_backup` writes |
| `INFRAPILOT_AGENT_VERIFY_TLS` | `true` | Set to `false` only for self-signed labs |

`agent.json` additionally declares the resources tasks are allowed to touch:

```json
{
  "api_url": "http://infrapilot.example.com:8000",
  "services": ["nginx", "docker", "postgresql"],
  "critical_services": ["nginx", "postgresql"],
  "log_directories": {
    "app": "/var/log/myapp",
    "nginx": "/var/log/nginx"
  },
  "database_endpoints": {
    "primary": "10.0.0.20:5432"
  },
  "databases": {
    "postgresql": {
      "host": "10.0.0.20",
      "port": 5432,
      "user": "backup",
      "password_env": "PGPASSWORD_BACKUP"
    }
  },
  "backup_directory": "/var/backups/infrapilot"
}
```

`rotate_logs` and `test_database_connectivity` only accept the **keys** declared
here — never a path or a host supplied by the API. Database passwords are read
from the environment variable named by `password_env`, so they never appear in
an argument list or in the audit log.

## Available tasks

| Key | Parameters | Notes |
|---|---|---|
| `restart_service` / `start_service` / `stop_service` | `service` | `systemctl` on Linux, `sc.exe` on Windows |
| `service_status` | `service` | Reports running/stopped |
| `restart_docker_container` | `container` | `docker restart` |
| `docker_ps` | — | Running containers |
| `check_disk_space` | — | Every mounted volume, via psutil |
| `clear_temp_files` | `older_than_days` (7) | Files only, inside the system temp dir |
| `rotate_logs` | `target`, `keep_days` (14) | gzip `*.log`, prune old archives |
| `database_backup` | `engine`, `database` | pg_dump / mysqldump / sqlcmd / file copy |
| `test_database_connectivity` | `target` | TCP probe of a declared endpoint |
| `check_system_updates` | — | apt-get → dnf → Windows Update |

Parameter values are matched against `^[A-Za-z0-9][A-Za-z0-9._@$-]{0,63}$`, so
`;`, `|`, `&`, backticks, `$(...)`, spaces and path separators are rejected.
Commands are executed as argument vectors with `shell=False`.

## Running as a service

### systemd (Linux)

```ini
# /etc/systemd/system/infrapilot-agent.service
[Unit]
Description=InfraPilot agent
After=network-online.target

[Service]
Type=simple
WorkingDirectory=/opt/infrapilot
Environment=INFRAPILOT_API_URL=http://infrapilot.example.com:8000
EnvironmentFile=/etc/infrapilot/agent.env     # holds INFRAPILOT_AGENT_TOKEN
ExecStart=/usr/bin/python3 -m agent.agent run
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now infrapilot-agent
```

The agent needs privileges only for the tasks you intend to run; collecting
metrics and reading service states does not require root.

### Scheduled task (Windows)

```powershell
$action  = New-ScheduledTaskAction -Execute "python.exe" `
             -Argument "-m agent.agent run" -WorkingDirectory "C:\infrapilot"
$trigger = New-ScheduledTaskTrigger -AtStartup
Register-ScheduledTask -TaskName "InfraPilot Agent" -Action $action `
  -Trigger $trigger -User "SYSTEM" -RunLevel Highest
```

## Troubleshooting

| Symptom | Cause |
|---|---|
| `401 Invalid agent token` | Token revoked or mistyped — issue a new one |
| `403 Reported hostname does not match` | Set `INFRAPILOT_HOSTNAME` to the registered hostname |
| Services show `unknown` | `systemctl` / `sc.exe` unavailable, or the service is not installed |
| Jobs stay `pending` | The agent is not running, or its token belongs to another server |
| Jobs end as `cancelled` | No result arrived within 15 minutes |

> On Windows, `sc.exe` translates its field labels (`ESTADO` in Spanish, `ÉTAT` in French) but not the state name. The agent looks for the `code NAME` pair whose name is a known state, so it works under any system language.
