# Guía del agente

🇪🇸 Español · [🇬🇧 English](en/AGENT.md)

El agente es un único proceso Python que recoge métricas, las envía a la API y ejecuta los trabajos de automatización que esta le entrega. Su única dependencia externa es `psutil`.

## Instalación

```bash
# En la máquina monitorizada
git clone https://github.com/AyoseMedina/InfraPilot.git
cd InfraPilot
pip install -r requirements-agent.txt
```

## Registrar el servidor y obtener un token

En el host de la API:

```bash
python scripts/manage.py add-server srv-web-01 --os "Debian 13" --ip 10.0.0.10
python scripts/manage.py issue-token srv-web-01
```

O a través de la API (requiere rol de administrador):

```bash
curl -X POST localhost:8000/api/v1/servers/1/tokens \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"name":"prod"}'
```

El token en claro se muestra **una sola vez**. Solo se almacena su resumen SHA-256.

## Ejecución

```bash
export INFRAPILOT_API_URL=http://infrapilot.example.com:8000
export INFRAPILOT_AGENT_TOKEN=...        # del paso anterior
export INFRAPILOT_AGENT_SERVICES=nginx,docker,ssh

python -m agent.agent run
```

Comandos:

| Comando | Descripción |
|---|---|
| `run` | Recoge e informa periódicamente hasta que se detenga (por defecto) |
| `once` | Ejecuta un único ciclo y termina — útil desde cron o el Programador de tareas |
| `collect` | Imprime el informe en JSON sin contactar con la API |
| `selftest` | Verifica que los colectores funcionan y que cada tarea del catálogo tiene ejecutor |

Opciones: `--config agent.json`, `--api-url`, `--token`, `--interval`, `-v`.

> La salida del agente y sus mensajes de registro están en inglés, igual que el resto del código.

## Configuración

Las variables de entorno tienen prioridad sobre el fichero JSON.

| Variable | Por defecto | Descripción |
|---|---|---|
| `INFRAPILOT_API_URL` | `http://localhost:8000` | URL base de la API |
| `INFRAPILOT_AGENT_TOKEN` | — | Token del agente (obligatorio para informar) |
| `INFRAPILOT_HOSTNAME` | nombre del sistema | Debe coincidir con el servidor registrado |
| `INFRAPILOT_AGENT_INTERVAL` | `30` | Segundos entre ciclos |
| `INFRAPILOT_AGENT_SERVICES` | según plataforma | Servicios a vigilar, separados por comas |
| `INFRAPILOT_AGENT_CRITICAL_SERVICES` | todos los vigilados | Servicios que generan alerta al pararse |
| `INFRAPILOT_AGENT_DISK_PATH` | `/` o `C:\` | Punto de montaje que se informa como `disk_percent` |
| `INFRAPILOT_AGENT_BACKUP_DIR` | `backups` | Destino de `database_backup` |
| `INFRAPILOT_AGENT_VERIFY_TLS` | `true` | Ponlo a `false` solo en laboratorios con certificados autofirmados |

`agent.json` declara además los recursos que las tareas pueden tocar:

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

`rotate_logs` y `test_database_connectivity` solo aceptan las **claves** declaradas aquí, nunca una ruta o un host enviados por la API. Las contraseñas de base de datos se leen de la variable de entorno indicada en `password_env`, de modo que nunca aparecen en una lista de argumentos ni en el registro de auditoría.

## Tareas disponibles

| Clave | Parámetros | Notas |
|---|---|---|
| `restart_service` / `start_service` / `stop_service` | `service` | `systemctl` en Linux, `sc.exe` en Windows |
| `service_status` | `service` | Informa si está en ejecución o parado |
| `restart_docker_container` | `container` | `docker restart` |
| `docker_ps` | — | Contenedores en ejecución |
| `check_disk_space` | — | Todos los volúmenes montados, vía psutil |
| `clear_temp_files` | `older_than_days` (7) | Solo ficheros, dentro del directorio temporal del sistema |
| `rotate_logs` | `target`, `keep_days` (14) | Comprime `*.log` con gzip y purga archivos antiguos |
| `database_backup` | `engine`, `database` | pg_dump / mysqldump / sqlcmd / copia de fichero |
| `test_database_connectivity` | `target` | Sonda TCP de un endpoint declarado |
| `check_system_updates` | — | apt-get → dnf → Windows Update |

Los valores de los parámetros se comprueban contra `^[A-Za-z0-9][A-Za-z0-9._@$-]{0,63}$`, así que `;`, `|`, `&`, comillas invertidas, `$(...)`, espacios y separadores de ruta se rechazan. Los comandos se ejecutan como vectores de argumentos con `shell=False`.

## Ejecución como servicio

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
EnvironmentFile=/etc/infrapilot/agent.env     # contiene INFRAPILOT_AGENT_TOKEN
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

El agente solo necesita privilegios para las tareas que pretendas ejecutar; recoger métricas y leer estados de servicios no requiere root.

### Tarea programada (Windows)

```powershell
$action  = New-ScheduledTaskAction -Execute "python.exe" `
             -Argument "-m agent.agent run" -WorkingDirectory "C:\infrapilot"
$trigger = New-ScheduledTaskTrigger -AtStartup
Register-ScheduledTask -TaskName "InfraPilot Agent" -Action $action `
  -Trigger $trigger -User "SYSTEM" -RunLevel Highest
```

## Resolución de problemas

| Síntoma | Causa |
|---|---|
| `401 Invalid agent token` | Token revocado o mal escrito — emite uno nuevo |
| `403 Reported hostname does not match` | Ajusta `INFRAPILOT_HOSTNAME` al hostname registrado |
| Los servicios aparecen como `unknown` | `systemctl` / `sc.exe` no disponible, o el servicio no está instalado |
| Los trabajos se quedan en `pending` | El agente no está en ejecución, o su token pertenece a otro servidor |
| Los trabajos acaban como `cancelled` | No llegó ningún resultado en 15 minutos |

> En Windows, `sc.exe` traduce las etiquetas de sus campos (`ESTADO` en español, `ÉTAT` en francés) pero no el nombre del estado. El agente localiza el par `código NOMBRE` cuyo nombre es un estado conocido, así que funciona en cualquier idioma del sistema.
