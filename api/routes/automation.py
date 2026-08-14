"""Automation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from api.deps import (
    DbSession,
    PageParams,
    RequireAdmin,
    RequireOperator,
    RequireViewer,
    client_ip,
    get_server_or_404,
)
from api.models import AuditResult, AutomationExecution, AutomationTask, ExecutionStatus
from api.schemas.automation import (
    AutomationExecutionRead,
    AutomationTaskCreate,
    AutomationTaskRead,
    AutomationTaskUpdate,
    ExecutionRequest,
    TaskDefinitionRead,
    TaskParameterSpec,
)
from api.schemas.common import Page
from api.services import audit_service, automation_service
from api.services.task_catalog import TaskValidationError, list_task_definitions

router = APIRouter(prefix="/automation", tags=["automation"])


@router.get(
    "/catalog",
    response_model=list[TaskDefinitionRead],
    summary="List the tasks InfraPilot is allowed to run",
)
def catalog(viewer: RequireViewer) -> list[TaskDefinitionRead]:
    return [
        TaskDefinitionRead(
            key=task.key,
            display_name=task.display_name,
            description=task.description,
            platforms=list(task.platforms),
            dangerous=task.dangerous,
            parameters=[
                TaskParameterSpec(
                    name=spec.name,
                    required=spec.required,
                    description=spec.description,
                    pattern=spec.pattern,
                    default=spec.default,
                )
                for spec in task.parameters
            ],
        )
        for task in list_task_definitions()
    ]


@router.get("/tasks", response_model=Page[AutomationTaskRead], summary="List saved tasks")
def list_tasks(
    viewer: RequireViewer, db: DbSession, page: PageParams, server_id: int | None = None
) -> Page[AutomationTaskRead]:
    tasks, total = automation_service.list_tasks(
        db, server_id=server_id, limit=page.limit, offset=page.offset
    )
    return Page[AutomationTaskRead](
        items=[AutomationTaskRead.model_validate(task) for task in tasks],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.post(
    "/tasks",
    response_model=AutomationTaskRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a task (admin only)",
)
def create_task(
    payload: AutomationTaskCreate, request: Request, admin: RequireAdmin, db: DbSession
) -> AutomationTaskRead:
    server = get_server_or_404(db, payload.server_id)
    try:
        task = automation_service.create_task(
            db,
            name=payload.name,
            task_key=payload.task_key,
            server=server,
            parameters=payload.parameters,
            description=payload.description,
            created_by=admin.username,
        )
    except TaskValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    audit_service.record(
        db,
        username=admin.username,
        action="create_automation_task",
        target=server.hostname,
        details={"task_key": task.task_key, "parameters": task.parameters},
        ip_address=client_ip(request),
    )
    return AutomationTaskRead.model_validate(task)


@router.get("/tasks/{task_id}", response_model=AutomationTaskRead, summary="Get a task")
def get_task(task_id: int, viewer: RequireViewer, db: DbSession) -> AutomationTaskRead:
    task = db.get(AutomationTask, task_id)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return AutomationTaskRead.model_validate(task)


@router.patch(
    "/tasks/{task_id}", response_model=AutomationTaskRead, summary="Update a task (admin only)"
)
def update_task(
    task_id: int, payload: AutomationTaskUpdate, admin: RequireAdmin, db: DbSession
) -> AutomationTaskRead:
    task = db.get(AutomationTask, task_id)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    data = payload.model_dump(exclude_unset=True)
    if "parameters" in data and data["parameters"] is not None:
        try:
            data["parameters"] = automation_service.validate_task(
                task.task_key, data["parameters"]
            )
        except TaskValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc

    for field, value in data.items():
        setattr(task, field, value)
    db.commit()
    db.refresh(task)
    return AutomationTaskRead.model_validate(task)


@router.delete(
    "/tasks/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Delete a task (admin only)",
)
def delete_task(task_id: int, admin: RequireAdmin, db: DbSession) -> None:
    task = db.get(AutomationTask, task_id)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    db.delete(task)
    db.commit()


@router.post(
    "/tasks/{task_id}/execute",
    response_model=AutomationExecutionRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Queue an execution (operator or admin)",
)
def execute_task(
    task_id: int,
    request: Request,
    operator: RequireOperator,
    db: DbSession,
    payload: ExecutionRequest | None = None,
) -> AutomationExecutionRead:
    task = db.get(AutomationTask, task_id)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    overrides = payload.parameters if payload else {}
    try:
        execution = automation_service.enqueue_execution(
            db, task, requested_by=operator.username, overrides=overrides
        )
    except TaskValidationError as exc:
        audit_service.record(
            db,
            username=operator.username,
            action="execute_automation_task",
            target=task.name,
            result=AuditResult.FAILURE,
            details={"error": str(exc)},
            ip_address=client_ip(request),
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    audit_service.record(
        db,
        username=operator.username,
        action="execute_automation_task",
        target=task.server.hostname,
        details={
            "task": task.name,
            "task_key": task.task_key,
            "parameters": execution.parameters,
            "execution_id": execution.id,
        },
        ip_address=client_ip(request),
    )
    return AutomationExecutionRead.model_validate(execution)


@router.get(
    "/executions",
    response_model=Page[AutomationExecutionRead],
    summary="Execution history",
)
def list_executions(
    viewer: RequireViewer,
    db: DbSession,
    page: PageParams,
    server_id: int | None = None,
    task_id: int | None = None,
    execution_status: ExecutionStatus | None = None,
) -> Page[AutomationExecutionRead]:
    executions, total = automation_service.list_executions(
        db,
        server_id=server_id,
        task_id=task_id,
        status=execution_status,
        limit=page.limit,
        offset=page.offset,
    )
    return Page[AutomationExecutionRead](
        items=[AutomationExecutionRead.model_validate(item) for item in executions],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get(
    "/executions/{execution_id}",
    response_model=AutomationExecutionRead,
    summary="Get one execution",
)
def get_execution(
    execution_id: int, viewer: RequireViewer, db: DbSession
) -> AutomationExecutionRead:
    execution = db.get(AutomationExecution, execution_id)
    if execution is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Execution not found"
        )
    return AutomationExecutionRead.model_validate(execution)
