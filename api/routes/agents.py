"""Endpoints used by the agents themselves (authenticated with X-Agent-Token)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from api.deps import AgentServer, DbSession
from api.models import AutomationExecution, ExecutionStatus
from api.schemas.automation import AgentJob, AgentJobResult, AutomationExecutionRead
from api.schemas.metric import AgentReport, AgentReportResponse
from api.services import audit_service, automation_service, metric_service

router = APIRouter(prefix="/agent", tags=["agent"])


@router.post(
    "/report",
    response_model=AgentReportResponse,
    summary="Submit a metrics + services report",
)
def submit_report(
    payload: AgentReport, server: AgentServer, db: DbSession
) -> AgentReportResponse:
    if payload.hostname.lower() != server.hostname.lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Reported hostname does not match the token's server",
        )

    metric, services_count, evaluation = metric_service.ingest_report(db, server, payload)
    pending = automation_service.count_pending(db, server.id)
    db.commit()

    opened, resolved = evaluation.summary
    return AgentReportResponse(
        server_id=server.id,
        metric_id=metric.id,
        accepted_services=services_count,
        alerts_opened=opened,
        alerts_resolved=resolved,
        pending_jobs=pending,
    )


@router.get("/jobs", response_model=list[AgentJob], summary="Claim pending automation jobs")
def claim_jobs(
    server: AgentServer,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> list[AgentJob]:
    jobs = automation_service.claim_jobs(db, server.id, limit=limit)
    db.commit()
    return [
        AgentJob(
            execution_id=job.id, task_key=job.task_key, parameters=job.parameters or {}
        )
        for job in jobs
    ]


@router.post(
    "/jobs/{execution_id}/result",
    response_model=AutomationExecutionRead,
    summary="Report the result of a job",
)
def submit_job_result(
    execution_id: int, payload: AgentJobResult, server: AgentServer, db: DbSession
) -> AutomationExecutionRead:
    execution = db.get(AutomationExecution, execution_id)
    if execution is None or execution.server_id != server.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Execution not found"
        )
    if execution.status not in (ExecutionStatus.PENDING, ExecutionStatus.RUNNING):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Execution is already {execution.status.value}",
        )

    automation_service.complete_execution(db, execution, payload)
    audit_service.record(
        db,
        username=f"agent:{server.hostname}",
        action=execution.task_key,
        target=server.hostname,
        result=(
            audit_service.AuditResult.SUCCESS
            if payload.success
            else audit_service.AuditResult.FAILURE
        ),
        details={"execution_id": execution.id, "exit_code": payload.exit_code},
        commit=False,
    )
    db.commit()
    db.refresh(execution)
    return AutomationExecutionRead.model_validate(execution)
