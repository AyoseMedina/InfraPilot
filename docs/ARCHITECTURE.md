# Arquitectura

🇪🇸 Español · [🇬🇧 English](en/ARCHITECTURE.md)

## Capas

```text
frontend/            panel estático (JS sin dependencias), servido por FastAPI en /
        │  REST + JWT
api/routes/          superficie HTTP, validación, RBAC, llamadas a auditoría
api/services/        lógica de negocio (no importa FastAPI)
api/models/          ORM de SQLAlchemy 2.0
        │
PostgreSQL / SQLite
        ▲
        │  REST + X-Agent-Token
agent/               colectores, ejecutores de tareas de la lista blanca, cliente de la API
```

La regla que mantiene el código comprobable: **los routers nunca contienen lógica** y **los servicios nunca importan FastAPI**. Cada función de servicio recibe una `Session` y devuelve objetos planos; por eso la mayor parte de la suite los ejercita directamente sin pasar por HTTP.

## Flujos de petición

### Informe del agente

```text
agente         POST /api/v1/agent/report  (X-Agent-Token)
  └─ deps.get_current_agent_server        resuelve token → servidor, marca last_used_at
     └─ metric_service.ingest_report
        ├─ record_metric                  inserta una muestra, refresca last_seen_at
        ├─ upsert_services                una fila por (servidor, servicio)
        └─ alert_engine
           ├─ evaluate_metric             CPU (sostenida) / RAM / disco / vuelta a estar en línea
           └─ evaluate_services           servicios críticos que se han parado
  └─ automation_service.count_pending     indica al agente si debe pedir trabajos
```

### Automatización

```text
operador       POST /api/v1/automation/tasks/{id}/execute
  └─ task_catalog.validate_task           lista blanca + patrones de parámetros
  └─ AutomationExecution(status=pending)
  └─ audit_service.record

agente         GET  /api/v1/agent/jobs    → claim_jobs() los marca como running
  └─ registry.execute                     vuelve a validar contra el mismo catálogo
     └─ runner.run_command                lista de argumentos, shell=False, siempre
agente         POST /api/v1/agent/jobs/{id}/result
  └─ complete_execution + entrada de auditoría
```

El catálogo de `api/services/task_catalog.py` es la única fuente de verdad, importada por ambos lados. Una tarea que no esté declarada allí no se puede guardar, ni encolar, ni ejecutar — y el agente valida por segunda vez, de modo que una API comprometida seguiría sin poder hacerle ejecutar otra cosa.

## Motor de alertas

`api/services/alert_engine.py` es idempotente por construcción: para cada `(servidor, tipo_de_alerta, sujeto)` hay como máximo una alerta `active`. Reevaluar una condición refresca la alerta existente en lugar de crear otra; cuando la condición desaparece, la alerta se resuelve.

| Regla | Condición | Gravedad |
|---|---|---|
| `cpu_high` | por encima del umbral en ≥2 muestras que cubren ≥80% de la ventana | crítica |
| `memory_high` | última muestra por encima del umbral | crítica |
| `disk_high` | última muestra por encima del umbral | aviso |
| `server_offline` | sin informes dentro de `OFFLINE_AFTER_SECONDS` | crítica |
| `service_down` | un servicio marcado como crítico informa `stopped` | crítica |
| `http_down` / `tcp_down` | la comprobación del endpoint ha fallado | crítica |

El requisito de cobertura de `cpu_high` es lo que evita que un pico aislado — o una ráfaga de muestras de un agente recién arrancado — se confunda con cinco minutos de carga sostenida.

## Trabajo en segundo plano

`api/services/scheduler.py` ejecuta `run_maintenance_cycle` en una tarea asyncio dentro del proceso de la API: detección de servidores caídos, comprobaciones de endpoints, caducidad de trabajos huérfanos y retención de métricas. Es una función pura de una `Session`, así que también se expone como `POST /api/v1/dashboard/maintenance` y los tests la usan directamente.

Redis viene en `docker-compose.yml` y queda reservado para una cola distribuida futura; la versión actual no depende de él. Hoy, ejecutar varias réplicas de la API significa desactivar el planificador en todas menos una (`INFRAPILOT_SCHEDULER_ENABLED=false`) o aceptar ciclos duplicados — son idempotentes, solo suponen trabajo de más.

## Tratamiento del tiempo

Todas las marcas de tiempo se almacenan como **UTC sin zona horaria** (`api/utils.utcnow`). La serialización añade la `Z` mediante la anotación `UTCDateTime`. Así las comparaciones se comportan igual en SQLite y en PostgreSQL, donde las columnas con zona horaria funcionan de forma distinta.

## Modelo de seguridad

* Contraseñas: prehash SHA-256 y después bcrypt (`bcrypt_sha256`), para que las entradas de más de 72 bytes (el límite de bcrypt) no se trunquen en silencio.
* JWT: HS256, tokens tipados (`access` / `refresh`); un token de refresco se rechaza donde se exige uno de acceso.
* Los roles se releen de la base de datos en cada petición, de modo que desactivar o degradar a un usuario surte efecto de inmediato, sin esperar a que caduque su token.
* Tokens de agente: 32 bytes aleatorios, almacenados como resumen SHA-256; el valor en claro se muestra exactamente una vez, al crearlo.
* Sin shell remoto sin restricciones: véase el flujo de automatización más arriba.
* La limitación de peticiones es una ventana fija por identidad de cliente, dentro del proceso. Detrás de un balanceador, aplícala en el ingress.

## Idiomas

El **panel** está en español por defecto y ofrece inglés mediante el selector: los textos viven en `frontend/i18n.js` y `tests/test_frontend.py` comprueba que ambos catálogos declaren las mismas claves.

La **API** (rutas, campos JSON, mensajes de error) permanece en inglés porque forma parte del contrato, no de la interfaz. El panel reconstruye en el idioma activo los textos que la API devuelve ya formateados —los mensajes de alerta, `last_seen_human` y `uptime_human`— a partir de los campos estructurados de la respuesta (`alert_type`, `value`, `threshold`, `subject`, `last_seen_at`, `uptime_seconds`). Así se traduce toda la interfaz sin que la API tenga que conocer el idioma del usuario.

El **código** (identificadores, docstrings y comentarios) también sigue en inglés, la convención habitual del ecosistema Python.
