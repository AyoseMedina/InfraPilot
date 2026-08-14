# InfraPilot

> Plataforma de código abierto para monitorización de infraestructura y automatización IT, construida con Python.

🇪🇸 Español · [🇬🇧 English](README.en.md)

InfraPilot es una plataforma ligera diseñada para monitorizar, inventariar y automatizar infraestructura Windows y Linux desde un panel centralizado.

El proyecto nace para demostrar cómo las tareas habituales de operaciones IT pueden integrarse en una única plataforma usando **Python, FastAPI, Docker, SQL, administración de sistemas, automatización y monitorización de infraestructura**.

---

## 🚀 Funcionalidades

InfraPilot ofrece una vista centralizada de tu infraestructura y permite a los administradores supervisar servidores, servicios, recursos y tareas automatizadas.

### Monitorización de infraestructura

- Uso de CPU
- Uso de memoria
- Uso de disco
- Tiempo de actividad (uptime)
- Nombre de host y sistema operativo
- Información de red
- Disponibilidad del servidor
- Comprobaciones de endpoints HTTP
- Comprobaciones de puertos TCP

### Soporte para Windows y Linux

Los agentes de InfraPilot pueden ejecutarse en:

- Windows Server
- Windows 10 / 11
- Debian
- Ubuntu
- Otras distribuciones Linux

La plataforma normaliza la información del sistema independientemente del sistema operativo: se genera el mismo `SystemSnapshot` en todas las plataformas, y los estados de los servicios se traducen a `running` / `stopped` / `unknown` tanto si vienen de `systemctl` como del SCM de Windows.

### Monitorización de servicios

Supervisa servicios importantes como Docker, Nginx, Apache, SSH, SQL Server, PostgreSQL, MySQL y servicios de Windows.

Ejemplo:

```text
SRV-SQL-01
├── SO: Windows Server 2022
├── CPU: 24%
├── RAM: 61%
├── Disco: 72%
├── SQL Server: En ejecución
└── Última comprobación: hace 20 segundos
```

---

## ⚙️ Automatización

InfraPilot puede ejecutar tareas administrativas predefinidas en los sistemas registrados:

```text
restart_service              start_service               stop_service
service_status               restart_docker_container    docker_ps
database_backup              rotate_logs                 clear_temp_files
check_disk_space             test_database_connectivity  check_system_updates
```

Por motivos de seguridad, InfraPilot **no** expone acceso a un shell remoto sin restricciones. Solo pueden ejecutarse tareas predefinidas y autorizadas, y cada parámetro se valida contra un patrón que rechaza los metacaracteres de shell. Consulta [docs/AGENT.md](docs/AGENT.md).

---

## 🖥️ Panel

El panel en `http://localhost:8000/` ofrece una vista centralizada de la infraestructura: contadores, tarjetas por servidor con barras de CPU/RAM/disco en vivo y la tabla de alertas activas. Es HTML/CSS/JS plano servido por FastAPI: sin paso de compilación y sin npm.

Está en **español por defecto**, con un selector **ES/EN** en la barra superior que recuerda tu preferencia.

```text
ESTADO DE LA INFRAESTRUCTURA

🟢 SRV-SQL-01              🟢 SRV-WEB-01
Windows Server 2022        Debian 13

CPU       28%              CPU       12%
RAM       61%              RAM       37%
Disco     68%              Disco     42%

SQL Server   activo        Nginx     activo
Backup       hace 2 horas  Docker    activo


🟡 NAS-01                  🔴 SRV-APP-02

Disco        87%           servicio app   PARADO
```

---

# 🏗️ Arquitectura

InfraPilot usa una API central con agentes ligeros instalados en los sistemas monitorizados.

```text
                         ┌────────────────────┐
                         │    Interfaz web    │
                         │       Panel        │
                         └─────────┬──────────┘
                                   │ API REST
                         ┌─────────▼──────────┐
                         │      FastAPI       │
                         │     InfraPilot     │
                         └───────┬───┬────────┘
                                 │   │
                ┌────────────────┘   └────────────────┐
       ┌────────▼────────┐                   ┌────────▼────────┐
       │   PostgreSQL    │                   │      Redis      │
       │                 │                   │                 │
       │ Inventario      │                   │ Reservado para  │
       │ Métricas        │                   │ una cola futura │
       │ Usuarios        │                   └─────────────────┘
       │ Automatización  │
       └─────────────────┘

                    Comunicación segura con la API
                                  │
               ┌──────────────────┼──────────────────┐
               ▼                  ▼                  ▼
        ┌────────────┐     ┌────────────┐     ┌────────────┐
        │  Agente    │     │  Agente    │     │ SQL Server │
        │  Linux     │     │  Windows   │     │            │
        └────────────┘     └────────────┘     └────────────┘
```

El trabajo periódico (detección de servidores caídos, comprobaciones HTTP/TCP, caducidad de trabajos huérfanos y retención de métricas) se ejecuta en un planificador asyncio dentro del propio proceso, así que un solo contenedor basta para empezar. Redis se aprovisiona en `docker-compose.yml` y queda reservado para una cola distribuida en una versión posterior — **la versión actual no depende de él**.

Detalles: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

# 🧰 Tecnologías

**Backend** — Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0
**Base de datos** — PostgreSQL (SQLite sin configuración; MySQL / SQL Server accesibles como destinos de automatización)
**Infraestructura** — Docker, Docker Compose, Redis
**Monitorización** — psutil, comprobaciones HTTP, sockets TCP, servicios nativos de Windows/Linux
**Autenticación** — JWT (PyJWT), bcrypt, control de acceso basado en roles
**Pruebas** — Pytest (337 tests, 95% de cobertura)
**CI/CD** — GitHub Actions (Linux + Windows, Python 3.11–3.13, PostgreSQL, build de Docker)

---

# 📁 Estructura del proyecto

```text
infrapilot/
│
├── api/
│   ├── routes/        auth, users, servers, checks, alerts, automation, agent, audit, dashboard
│   ├── models/        ORM de SQLAlchemy + enumeraciones
│   ├── schemas/       modelos Pydantic de petición/respuesta
│   ├── services/      motor de alertas, métricas, automatización, catálogo de tareas, planificador
│   ├── config.py      configuración por variables de entorno
│   ├── database.py    motor y gestión de sesiones
│   ├── security.py    hashing, JWT, tokens de agente
│   ├── deps.py        dependencias de autenticación y RBAC
│   ├── middleware.py  limitación de peticiones, registro de accesos
│   └── main.py        factoría de la aplicación
│
├── agent/
│   ├── collectors/    métricas del sistema, estado de servicios, sondas de endpoints
│   ├── automation/    ejecutores de las tareas de la lista blanca + registro
│   ├── services/      cliente de la API
│   ├── runner.py      ejecución segura de subprocesos (argv, shell=False)
│   └── agent.py       CLI y bucle principal
│
├── frontend/          panel (index.html, app.js, i18n.js, styles.css)
├── database/          arranque de PostgreSQL
├── tests/             suite de pytest
├── scripts/           manage.py, seed_demo.py
├── docs/              ARCHITECTURE.md, API.md, AGENT.md (y docs/en/ en inglés)
├── .github/workflows/ ci.yml
│
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
├── LICENSE
├── README.md          (español)
└── README.en.md       (inglés)
```

---

# 🔌 Agente

Cada servidor monitorizado ejecuta un agente Python ligero cuya única dependencia externa es `psutil`. Recoge información del sistema, envía métricas periódicamente a la API de InfraPilot y ejecuta los trabajos de automatización que la API le entrega.

Ejemplo de payload:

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

Comprobación rápida en cualquier máquina:

```bash
python -m agent.agent selftest    # verifica colectores y ejecutores
python -m agent.agent collect     # imprime un informe sin enviarlo
python -m agent.agent run         # reporta de forma periódica
```

Guía completa: [docs/AGENT.md](docs/AGENT.md).

---

# 🔐 Seguridad

- Sin shell remoto sin restricciones — la automatización es una lista blanca en el servidor
- Autenticación de la API con tokens JWT de acceso y de refresco
- Permisos por rol, releídos de la base de datos en cada petición
- Autenticación de agentes con tokens almacenados como resúmenes SHA-256
- Los secretos solo se leen de variables de entorno
- Validación de entrada en cada endpoint (Pydantic) y en cada parámetro de tarea (patrones del catálogo)
- Registro de auditoría de las acciones administrativas
- Limitación de peticiones en la propia API

Roles:

```text
Administrador
Operador
Visualizador
```

Permisos:

| Acción | Admin | Operador | Visualizador |
|---|---:|---:|---:|
| Ver servidores | ✅ | ✅ | ✅ |
| Ver métricas | ✅ | ✅ | ✅ |
| Ejecutar automatización | ✅ | ✅ | ❌ |
| Resolver alertas | ✅ | ✅ | ❌ |
| Añadir servidores | ✅ | ❌ | ❌ |
| Gestionar usuarios | ✅ | ❌ | ❌ |
| Eliminar servidores | ✅ | ❌ | ❌ |
| Leer el registro de auditoría | ✅ | ❌ | ❌ |

> Los identificadores de rol en la API siguen siendo `admin`, `operator` y `viewer`: son valores del esquema, no texto visible.

---

# 🗄️ Base de datos

InfraPilot almacena la información de la infraestructura en PostgreSQL (o SQLite para desarrollo).

Entidades principales:

```text
Users            Servers          AgentTokens      Metrics
ServiceStatuses  EndpointChecks   Alerts           AuditLogs
AutomationTasks  AutomationExecutions
```

Relaciones:

```text
Server
  ├── Metrics                (serie temporal, retención configurable)
  ├── ServiceStatuses        (estado actual, una fila por servicio)
  ├── EndpointChecks         (HTTP / TCP)
  ├── Alerts
  ├── AgentTokens
  └── AutomationExecutions ── AutomationTask
```

Al eliminar un servidor se elimina en cascada todo lo asociado a él. Todas las marcas de tiempo se guardan como UTC sin zona horaria y se serializan con el sufijo `Z`.

---

# 🐳 Ejecución con Docker

```bash
git clone https://github.com/AyoseMedina/InfraPilot.git
cd InfraPilot
cp .env.example .env
```

Edita `.env` y define al menos `INFRAPILOT_JWT_SECRET` e `INFRAPILOT_ADMIN_PASSWORD` — `docker compose` se niega a arrancar sin ellos:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Después:

```bash
docker compose up -d
```

| URL | Contenido |
|---|---|
| `http://localhost:8000` | Panel |
| `http://localhost:8000/docs` | Swagger UI |
| `http://localhost:8000/health` | Sonda de salud |

El stack levanta PostgreSQL, Redis y la API. La API crea su esquema y el primer administrador en el primer arranque.

---

# 💻 Desarrollo

```bash
python -m venv .venv
source .venv/bin/activate          # Linux
.venv\Scripts\activate             # Windows

pip install -r requirements-dev.txt
```

Carga infraestructura de demostración y arranca la API:

```bash
python scripts/seed_demo.py
uvicorn api.main:app --reload
```

Entra con `admin` / `InfraPilot123!` (solo datos de demostración).

CLI de administración:

```bash
python scripts/manage.py create-user alice --role operator
python scripts/manage.py add-server srv-web-01 --os "Debian 13"
python scripts/manage.py issue-token srv-web-01
python scripts/manage.py maintenance
```

---

# 🧪 Pruebas

```bash
pytest
```

Con cobertura:

```bash
pytest --cov=api --cov=agent --cov-report=term-missing
```

337 tests y 95% de cobertura. La suite se ejecuta sobre SQLite en memoria con el planificador y el limitador de peticiones desactivados; CI la ejecuta además contra PostgreSQL. Los tests del agente hacen funcionar el código real del agente contra la API real, de modo que ambas mitades se comprueban juntas.

Análisis estático:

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

FastAPI genera la documentación interactiva mediante Swagger UI. Referencia completa: [docs/API.md](docs/API.md).

> Los nombres de rutas, campos JSON y mensajes de la API están en inglés: forman parte del contrato de la API, no de la interfaz. El panel los traduce al mostrarlos.

---

# 🤖 Ejemplo de automatización

Las tareas de automatización están predefinidas por la plataforma en `api/services/task_catalog.py`:

```python
TaskDefinition(
    key="restart_service",
    display_name="Restart service",
    description="Restart a system service (systemd on Linux, SCM on Windows).",
    dangerous=True,
    parameters=(ParameterSpec("service", "Name of the service to restart."),),
)
```

Un administrador puede ejecutar:

```text
Reiniciar nginx
```

pero no puede ejecutar un comando arbitrario:

```bash
rm -rf /                       # no es una tarea del catálogo → 422 unknown automation task
nginx; rm -rf /                # valor de parámetro inválido → 422
```

El agente vuelve a validar contra el mismo catálogo antes de ejecutar nada, y lanza los comandos como vectores de argumentos con `shell=False`. Así la automatización remota queda controlada y auditable.

---

# 📊 Alertas

InfraPilot genera alertas a partir de umbrales configurables:

| Regla | Valor por defecto | Gravedad |
|---|---|---|
| CPU sostenida | > 90% durante 5 minutos | crítica |
| RAM | > 90% | crítica |
| Disco | > 85% | aviso |
| Servidor sin conexión | sin reportar durante 120 s | crítica |
| Servicio crítico parado | estado = `stopped` | crítica |
| Endpoint HTTP no disponible | código ≠ esperado | crítica |
| Puerto TCP inalcanzable | conexión rechazada | crítica |

Las alertas son idempotentes: como máximo una alerta activa por condición y servidor, resuelta automáticamente cuando la condición desaparece. Los umbrales se ajustan con `INFRAPILOT_CPU_THRESHOLD`, `INFRAPILOT_MEMORY_THRESHOLD`, `INFRAPILOT_DISK_THRESHOLD` e `INFRAPILOT_OFFLINE_AFTER_SECONDS`.

Versiones futuras podrían añadir integraciones de notificación como correo electrónico, Microsoft Teams, Telegram, Slack y webhooks.

---

# 📝 Registro de auditoría

Las acciones administrativas quedan registradas y se consultan en `GET /api/v1/audit`:

```text
2026-08-14 10:21:32

Usuario:   operator
Acción:    execute_automation_task
Objetivo:  srv-web-01
Detalles:  {"task_key": "restart_service", "parameters": {"service": "nginx"}}
Resultado: SUCCESS
```

Se registran los inicios de sesión (incluidos los fallidos), los cambios de usuarios y servidores, la emisión y revocación de tokens, la resolución de alertas y cada ejecución de automatización. Ningún secreto en claro llega al registro: solo los prefijos de los tokens.

---

# 🗺️ Hoja de ruta

## v0.1 — Núcleo

- [x] Backend FastAPI
- [x] Base de datos PostgreSQL
- [x] Inventario de servidores
- [x] Agente Linux
- [x] Agente Windows
- [x] Monitorización de CPU
- [x] Monitorización de RAM
- [x] Monitorización de disco
- [x] Monitorización de uptime
- [x] Panel básico

## v0.2 — Monitorización

- [x] Monitorización de servicios
- [x] Monitorización HTTP
- [x] Monitorización de puertos TCP
- [x] Motor de alertas
- [x] Histórico de métricas
- [x] Histórico de estado de servidores

## v0.3 — Automatización

- [x] Motor de automatización
- [x] Gestión de servicios Linux
- [x] Gestión de servicios Windows
- [x] Gestión de contenedores Docker
- [x] Tareas de copia de seguridad de bases de datos
- [x] Histórico de ejecuciones

## v0.4 — Seguridad

- [x] Autenticación de usuarios
- [x] JWT
- [x] Control de acceso basado en roles
- [x] Autenticación de agentes
- [x] Registros de auditoría
- [x] Limitación de peticiones de la API

## v0.5 — DevOps

- [x] Imagen Docker
- [x] Stack de Docker Compose
- [x] GitHub Actions
- [x] Pruebas automatizadas
- [x] Cobertura de código
- [ ] Publicación automatizada de versiones

## v1.0

- [ ] Despliegue listo para producción (planificador multirréplica, migraciones)
- [ ] Documentación completa
- [ ] Autorregistro de agentes
- [ ] Notificaciones de alertas
- [x] Vista general de la infraestructura
- [x] Métricas históricas
- [x] Panel bilingüe (ES/EN)
- [ ] Panel de automatización

---

# 🎯 Objetivos del proyecto

InfraPilot es sobre todo un proyecto de ingeniería centrado en demostrar la integración de distintas áreas de IT:

```text
Desarrollo en Python + Administración Linux + Administración Windows
+ Redes + Bases de datos + Automatización + DevOps
+ Monitorización de infraestructura + Seguridad
```

El objetivo no es sustituir a soluciones de monitorización empresariales como Zabbix, PRTG o Nagios. InfraPilot explora cómo se pueden diseñar e implementar herramientas de gestión de infraestructura desde cero con tecnologías Python modernas.

---

# 💡 ¿Por qué InfraPilot?

Los profesionales de IT trabajan a menudo con múltiples plataformas y herramientas. La monitorización vive en una aplicación, los scripts de automatización en otro sitio, el inventario de servidores en hojas de cálculo y las alertas en servicios distintos.

InfraPilot propone otro enfoque:

> **Monitoriza, entiende y automatiza tu infraestructura desde un solo sitio.**

---

# 👨‍💻 Autor

**Ayose Medina** — IT Manager · Desarrollador Python · Administrador de sistemas

GitHub: https://github.com/AyoseMedina

---

# 📄 Licencia

MIT — consulta [LICENSE](LICENSE).

---

⭐ Si InfraPilot te parece interesante, considera darle una estrella al proyecto.
