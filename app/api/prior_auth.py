"""HealthBridge AI - Prior Authorization API routes."""

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_
from typing import List, Optional

from app.core.database import get_db, init_db
from app.core.config import settings
from app.schemas import (
    PriorAuthorizationRequestCreate,
    PriorAuthorizationRequestUpdate,
    PriorAuthorizationRequest,
    HealthBridgeResponse,
    ErrorResponse,
)
from app.models import Policy, Patient, AuthorizationRequest, Claim, AuditLog
from app.rag import ingest_policy
from app.agents import run_validation_workflow

import json
import uuid
from datetime import datetime

router = APIRouter(prefix="/prior-auth", tags=["prior-authorization"])


@router.post(
    "/requests",
    response_model=PriorAuthorizationRequest,
    status_code=status.HTTP_201_CREATED,
    response_model_by_alias=False,
)
async def create_authorization_request(
    request: PriorAuthorizationRequestCreate,
    db: AsyncSession = Depends(get_db),
):
    """Create a new prior authorization request."""
    # Validate patient exists
    result = await db.execute(select(Patient).where(Patient.id == request.patient_id))
    patient = result.scalar_one_or_none()
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient with ID {request.patient_id} not found",
        )

    # Validate policy if provided
    if request.policy_id:
        result = await db.execute(select(Policy).where(Policy.id == request.policy_id))
        policy = result.scalar_one_or_none()
        if not policy:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Policy with ID {request.policy_id} not found",
            )
    else:
        policy = None

    # Create authorization request
    request_id = f"HBA-{uuid.uuid4().hex[:8].upper()}"
    new_request = AuthorizationRequest(
        request_id=request_id,
        patient_id=request.patient_id,
        policy_id=request.policy_id,
        request_type=request.request_type,
        requested_service=request.requested_service,
        clinical_indication=request.clinical_indication,
        urgency_level=request.urgency_level,
        status="submitted",
        audit_log=[],
    )

    db.add(new_request)
    await db.commit()
    await db.refresh(new_request)

    # Log audit event
    audit_entry = {
        "action": "created",
        "entity_type": "authorization_request",
        "entity_id": new_request.id,
        "user_id": "system",
        "details": {"request_id": request_id, "patient_id": request.patient_id},
    }
    new_request.audit_log.append(audit_entry)
    await db.commit()

    # Trigger RAG + agent workflow
    if policy:
        # Ingest policy if not already embedded
        await ingest_policy(db, policy.id)

        # Run validation workflow
        workflow_result = await run_validation_workflow(
            request_id=new_request.request_id,
            patient_id=request.patient_id,
            policy_id=policy.id,
            requested_service=request.requested_service,
            clinical_indication=request.clinical_indication,
            urgency_level=request.urgency_level,
        )

        # Update request with workflow results
        new_request.coverage_analysis = workflow_result.get("coverage_analysis")
        new_request.missing_documentation = workflow_result.get("missing_documentation")
        new_request.decision_support = workflow_result.get("decision_support")
        new_request.status = workflow_result.get("status", "under_review")

        # Log audit event for workflow completion
        audit_entry = {
            "action": "workflow_completed",
            "entity_type": "authorization_request",
            "entity_id": new_request.id,
            "user_id": "system",
            "details": {"workflow_result": workflow_result},
        }
        new_request.audit_log.append(audit_entry)

    await db.commit()

    return PriorAuthorizationRequest.from_orm(new_request)  # noqa: F821


@router.get(
    "/requests/{request_id}",
    response_model=PriorAuthorizationRequest,
    response_model_by_alias=False,
)
async def get_authorization_request(
    request_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get a prior authorization request by request ID."""
    # Find by request_id (external ID)
    result = await db.execute(
        select(AuthorizationRequest).where(AuthorizationRequest.request_id == request_id)
    )
    request_obj = result.scalar_one_or_none()

    if not request_obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Authorization request {request_id} not found",
        )

    return PriorAuthorizationRequest.from_orm(request_obj)  # noqa: F821


@router.put(
    "/requests/{request_id}/status",
    response_model=PriorAuthorizationRequest,
    response_model_by_alias=False,
)
async def update_request_status(
    request_id: str,
    status_update: PriorAuthorizationRequestUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Update a request status (human reviewer)."""
    result = await db.execute(
        select(AuthorizationRequest).where(AuthorizationRequest.request_id == request_id)
    )
    request_obj = result.scalar_one_or_none()

    if not request_obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Authorization request {request_id} not found",
        )

    # Update status
    request_obj.status = status_update.status
    if status_update.reviewed_by:
        request_obj.reviewed_by = status_update.reviewed_by
    if status_update.notes:
        # Add to audit log
        audit_entry = {
            "action": "status_updated",
            "entity_type": "authorization_request",
            "entity_id": request_obj.id,
            "user_id": status_update.reviewed_by or "system",
            "details": {"status": status_update.status, "notes": status_update.notes},
        }
        request_obj.audit_log.append(audit_entry)

    request_obj.reviewed_at = datetime.utcnow()
    await db.commit()
    await db.refresh(request_obj)

    return PriorAuthorizationRequest.from_orm(request_obj)  # noqa: F821


@router.post(
    "/requests/{request_id}/analyze",
    response_model=HealthBridgeResponse,
)
async def analyze_request(
    request_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Run full analysis on a prior authorization request."""
    result = await db.execute(
        select(AuthorizationRequest).where(AuthorizationRequest.request_id == request_id)
    )
    request_obj = result.scalar_one_or_none()

    if not request_obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Authorization request {request_id} not found",
        )

    # If already has coverage analysis, return it
    if request_obj.coverage_analysis:
        return HealthBridgeResponse(
            success=True,
            message="Analysis already completed",
            data=request_obj.coverage_analysis,
        )

    # Get patient and policy
    patient_result = await db.execute(select(Patient).where(Patient.id == request_obj.patient_id))
    patient = patient_result.scalar_one_or_none()

    policy_result = None
    if request_obj.policy_id:
        policy_result = await db.execute(select(Policy).where(Policy.id == request_obj.policy_id))
        policy = policy_result.scalar_one_or_none()
    else:
        policy = None

    # Run validation workflow
    workflow_result = await run_validation_workflow(
        request_id=request_obj.request_id,
        patient_id=request_obj.patient_id,
        policy_id=request_obj.policy_id,
        requested_service=request_obj.requested_service,
        clinical_indication=request_obj.clinical_indication,
        urgency_level=request_obj.urgency_level,
    )

    # Update request
    request_obj.coverage_analysis = workflow_result.get("coverage_analysis")
    request_obj.missing_documentation = workflow_result.get("missing_documentation")
    request_obj.decision_support = workflow_result.get("decision_support")
    request_obj.status = workflow_result.get("status", request_obj.status)
    request_obj.reviewed_at = datetime.utcnow()

    # Log audit
    audit_entry = {
        "action": "analyzed",
        "entity_type": "authorization_request",
        "entity_id": request_obj.id,
        "user_id": "system",
        "details": {"workflow_keys": list(workflow_result.keys())},
    }
    request_obj.audit_log.append(audit_entry)

    await db.commit()

    return HealthBridgeResponse(
        success=True,
        message="Analysis completed successfully",
        data=workflow_result,
    )