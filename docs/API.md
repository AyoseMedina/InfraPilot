# Referencia de la API

🇪🇸 Español · [🇬🇧 English](en/API.md)

Ruta base: `/api/v1`. Documentación interactiva: `/docs`.

La autenticación es un token JWT de tipo bearer para las personas y una cabecera `X-Agent-Token` para los agentes. Roles: `viewer` < `operator` < `admin`.

> Las rutas, los campos JSON y los mensajes de error están en inglés: forman parte del contrato de la API. El panel los traduce al mostrarlos.

## Autenticación

| Método | Ruta | Rol | Descripción |
|---|---|---|---|
| POST | `/auth/login` | — | Intercambia usuario/contraseña por un par de tokens |
| POST | `/auth/refresh` | — | Intercambia un token de refresco por un par nuevo |
| GET | `/auth/me` | viewer | Perfil actual |
| POST | `/auth/change-password` | viewer | Cambia tu propia contraseña |

```bash
curl -X POST localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"..."}'
```

## Usuarios

| Método | Ruta | Rol |
|---|---|---|
| GET | `/users` | admin |
| POST | `/users` | admin |
| GET | `/users/{id}` | admin |
| PATCH | `/users/{id}` | admin |
| DELETE | `/users/{id}` | admin |

El último administrador activo no puede ser degradado, desactivado ni eliminado.

## Servidores

| Método | Ruta | Rol |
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

`GET /servers` devuelve cada servidor con su `status` derivado (`online` / `warning` / `critical` / `offline` / `unknown`), su última muestra y varios contadores. Parámetros de consulta: `environment`, `active_only`, `limit`, `offset`.

## Comprobaciones

| Método | Ruta | Rol |
|---|---|---|
| GET | `/checks` | viewer |
| POST | `/servers/{id}/checks` | admin |
| PATCH | `/checks/{id}` | admin |
| DELETE | `/checks/{id}` | admin |
| POST | `/checks/{id}/run` | operator |

`check_type` puede ser `http` (compara el código de estado con `expected_status`) o `tcp` (requiere `port`).

## Alertas

| Método | Ruta | Rol |
|---|---|---|
| GET | `/alerts` | viewer |
| GET | `/alerts/thresholds` | viewer |
| GET | `/alerts/{id}` | viewer |
| POST | `/alerts/{id}/resolve` | operator |

Filtros: `server_id`, `alert_status`, `alert_type`.

## Automatización

| Método | Ruta | Rol |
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

`execute` devuelve `202` con una ejecución en estado `pending`; el agente la recoge en su siguiente sondeo. Los parámetros se validan contra el catálogo a la entrada y, de nuevo, en el agente antes de ejecutar nada.

## Agente

Autenticado con `X-Agent-Token`.

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/agent/report` | Envía métricas y estados de servicios |
| GET | `/agent/jobs` | Reclama hasta `limit` trabajos pendientes (los marca `running`) |
| POST | `/agent/jobs/{id}/result` | Informa del resultado de un trabajo |

Payload del informe:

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

El nombre de host debe coincidir con el servidor al que pertenece el token; en caso contrario, el informe se rechaza con `403`.

## Panel, auditoría y salud

| Método | Ruta | Rol |
|---|---|---|
| GET | `/dashboard/overview` | viewer |
| POST | `/dashboard/maintenance` | admin |
| GET | `/audit` | admin |
| GET | `/health` | — (sin prefijo: `/health`) |

## Códigos de estado

| Código | Significado |
|---|---|
| 401 | Credenciales ausentes, caducadas o inválidas |
| 403 | Autenticado pero con rol insuficiente (o nombre de host que no coincide) |
| 404 | Recurso desconocido |
| 409 | Conflicto (hostname o usuario duplicado, alerta ya resuelta, resultado de trabajo repetido) |
| 422 | Fallo de validación, incluido un parámetro de automatización rechazado |
| 429 | Límite de peticiones superado |
