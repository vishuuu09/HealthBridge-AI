"""HealthBridge AI - Claims API routes."""

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from typing import List, Optional
import uuid  # Added

from app.core.database import get_db
from app.schemas import (
    ClaimCreate,
    Claim,
    HealthBridgeResponse,
    ErrorResponse,
)
from app.models import Claim as ClaimModel, Patient, Policy


router = APIRouter(prefix="/claims", tags=["claims"])


@router.post(
    "/",
    response_model=Claim,
    status_code=status.HTTP_201_CREATED,
    response_model_by_alias=False,
)
async def create_claim(
    claim_create: ClaimCreate,
    db: AsyncSession = Depends(get_db),
):
    """Create a new claim record."""
    # Validate patient exists
    patient_result = await db.execute(
        select(Patient).where(Patient.id == claim_create.patient_id)
    )
    patient = patient_result.scalar_one_or_none()
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient with ID {claim_create.patient_id} not found",
        )

    # Validate policy if provided
    policy = None
    if claim_create.policy_id:
        policy_result = await db.execute(
            select(Policy).where(Policy.id == claim_create.policy_id)
        )
        policy = policy_result.scalar_one_or_none()
        if not policy:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Policy with ID {claim_create.policy_id} not found",
            )

    # Create claim
    claim_id = f"CLM-{uuid.uuid4().hex[:8].upper()}"
    new_claim = ClaimModel(
        claim_id=claim_id,
        patient_id=claim_create.patient_id,
        policy_id=claim_create.policy_id,
        service_date=claim_create.service_date,
        diagnosis_codes=claim_create.diagnosis_codes,
        procedure_codes=claim_create.procedure_codes,
        billed_amount=claim_create.billed_amount,
        allowed_amount=claim_create.allowed_amount,
        status="pending",
        review_status="submitted",
    )

    db.add(new_claim)
    await db.commit()
    await db.refresh(new_claim)

    return Claim(
        id=new_claim.id,
        claim_id=new_claim.claim_id,
        patient_id=new_claim.patient_id,
        policy_id=new_claim.policy_id,
        service_date=str(new_claim.service_date) if new_claim.service_date else None,
        diagnosis_codes=new_claim.diagnosis_codes,
        procedure_codes=new_claim.procedure_codes,
        billed_amount=new_claim.billed_amount,
        allowed_amount=new_claim.allowed_amount,
        status=new_claim.status,
        review_status=new_claim.review_status,
        created_at=str(new_claim.created_at) if new_claim.created_at else None,
        reviewed_at=str(new_claim.reviewed_at) if new_claim.reviewed_at else None,
    )


@router.get(
    "/{claim_id}",
    response_model=Claim,
    response_model_by_alias=False,
)
async def get_claim(
    claim_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get a claim by claim ID."""
    result = await db.execute(
        select(ClaimModel).where(ClaimModel.claim_id == claim_id)
    )
    claim = result.scalar_one_or_none()

    if not claim:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Claim with ID {claim_id} not found",
        )

    return Claim(
        id=claim.id,
        claim_id=claim.claim_id,
        patient_id=claim.patient_id,
        policy_id=claim.policy_id,
        service_date=str(claim.service_date) if claim.service_date else None,
        diagnosis_codes=claim.diagnosis_codes,
        procedure_codes=claim.procedure_codes,
        billed_amount=claim.billed_amount,
        allowed_amount=claim.allowed_amount,
        status=claim.status,
        review_status=claim.review_status,
        created_at=str(claim.created_at) if claim.created_at else None,
        reviewed_at=str(claim.reviewed_at) if claim.reviewed_at else None,
    )


@router.post(
    "/{claim_id}/analyze",
    response_model=HealthBridgeResponse,
)
async def analyze_claim(
    claim_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Analyze a claim using LLM and RAG."""
    result = await db.execute(
        select(ClaimModel).where(ClaimModel.claim_id == claim_id)
    )
    claim = result.scalar_one_or_none()

    if not claim:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Claim with ID {claim_id} not found",
        )

    # Get patient and policy
    patient_result = await db.execute(select(Patient).where(Patient.id == claim.patient_id))
    patient = patient_result.scalar_one_or_none()

    policy_result = None
    if claim.policy_id:
        policy_result = await db.execute(select(Policy).where(Policy.id == claim.policy_id))
        policy = policy_result.scalar_one_or_none()
    else:
        policy = None

    # Build analysis question
    question = f"""
    Claims analysis for: Claim {claim.claim_id}
    Service: Based on diagnosis/procedure codes
    Diagnosis codes: {claim.diagnosis_codes}
    Procedure codes: {claim.procedure_codes}
    Billed amount: {claim.billed_amount}
    Allowed amount: {claim.allowed_amount}

    Analyze this claim against the insurance policy for coverage validity,
    medical necessity, and any potential issues. Provide:
    1. Coverage determination
    2. Key findings
    3. Recommendations
    """

    from app.rag import get_source_grounded_answer
    rag_result = await get_source_grounded_answer(question, n_context_chunks=3)

    return HealthBridgeResponse(
        success=True,
        message="Claim analysis completed",
        data={
            "claim_id": claim.claim_id,
            "analysis": rag_result.get("context", "No analysis available"),
            "citations": rag_result.get("citations", []),
            "patient_id": claim.patient_id,
        },
    )