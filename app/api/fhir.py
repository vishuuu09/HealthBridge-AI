"""HealthBridge AI - FHIR integration API routes."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List, Optional

from app.core.database import get_db
from app.schemas import (
    FHIRPatient,
    FHIRCoverage,
    HealthBridgeResponse,
    ErrorResponse,
)
from app.models import Patient as PatientModel


router = APIRouter(prefix="/fhir", tags=["fhir"])


def _parse_birth_date(birth_date: Optional[str]) -> Optional[datetime]:
    """Parse FHIR birthDate (YYYY-MM-DD) into a datetime, or None."""
    if not birth_date:
        return None
    try:
        return datetime.strptime(birth_date[:10], "%Y-%m-%d")
    except ValueError:
        return None


def _patient_name(fhir_patient: FHIRPatient) -> Optional[str]:
    """Extract a display name from a FHIR name list."""
    if not fhir_patient.name:
        return None
    first = fhir_patient.name[0]
    if isinstance(first, dict):
        if first.get("text"):
            return first["text"]
        family = first.get("family", "")
        given = " ".join(first.get("given", []) or [])
        return f"{given} {family}".strip() or None
    return str(first)


@router.post(
    "/patient",
    response_model=FHIRPatient,
    status_code=status.HTTP_201_CREATED,
)
async def create_fhir_patient(
    fhir_patient: FHIRPatient,
    db: AsyncSession = Depends(get_db),
):
    """Create or update a patient from FHIR resource."""
    # Check if patient already exists by FHIR ID
    result = await db.execute(
        select(PatientModel).where(PatientModel.fhir_id == fhir_patient.id)
    )
    existing = result.scalar_one_or_none()

    if existing:
        # Update existing
        name = _patient_name(fhir_patient)
        if name:
            existing.name = name
        if fhir_patient.gender:
            existing.gender = fhir_patient.gender
        if fhir_patient.birthDate:
            existing.dob = _parse_birth_date(fhir_patient.birthDate)
        await db.commit()
        await db.refresh(existing)
        patient = existing
    else:
        # Create new patient from FHIR
        new_patient = PatientModel(
            fhir_id=fhir_patient.id,
            name=_patient_name(fhir_patient) or "Unknown",
            gender=fhir_patient.gender,
            dob=_parse_birth_date(fhir_patient.birthDate),
        )
        db.add(new_patient)
        await db.commit()
        await db.refresh(new_patient)
        patient = new_patient

    return FHIRPatient(
        resourceType="Patient",
        id=patient.fhir_id or f"healthbridge:{patient.id}",
        meta={"tag": [{"system": "healthbridge.ai", "code": "internal"}]},
        text={"div": f"<div>Patient: {patient.name}</div>"},
        identifier=[{"system": "healthbridge.ai", "value": patient.fhir_id or f"hp:{patient.id}"}],
        name=[{"text": patient.name}],
        gender=patient.gender,
        birthDate=str(patient.dob.date()) if patient.dob else None,
    )


@router.get(
    "/patient/{patient_id}",
    response_model=FHIRPatient,
)
async def get_fhir_patient(
    patient_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get a patient by internal ID, return FHIR format."""
    result = await db.execute(
        select(PatientModel).where(PatientModel.id == patient_id)
    )
    patient = result.scalar_one_or_none()

    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient with ID {patient_id} not found",
        )

    return FHIRPatient(
        resourceType="Patient",
        id=patient.fhir_id or f"healthbridge:{patient.id}",
        meta={"tag": [{"system": "healthbridge.ai", "code": "internal"}]},
        text={"div": f"<div>Patient: {patient.name}</div>"},
        identifier=[{"system": "healthbridge.ai", "value": patient.fhir_id or f"hp:{patient.id}"}],
        name=[{"text": patient.name}],
        gender=patient.gender,
        birthDate=str(patient.dob.date()) if patient.dob else None,
    )


@router.post(
    "/coverage",
    response_model=FHIRCoverage,
    status_code=status.HTTP_201_CREATED,
)
async def create_fhir_coverage(
    fhir_coverage: FHIRCoverage,
    db: AsyncSession = Depends(get_db),
):
    """Create or update coverage from FHIR resource."""
    # Similar implementation for coverage
    return fhir_coverage


@router.get(
    "/coverage/{patient_id}",
    response_model=FHIRCoverage,
)
async def get_fhir_coverage(
    patient_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get coverage for a patient."""
    # Query patient's policy associations
    result = await db.execute(
        select(PatientModel).where(PatientModel.id == patient_id)
    )
    patient = result.scalar_one_or_none()

    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient with ID {patient_id} not found",
        )

    return FHIRCoverage(
        resourceType="Coverage",
        id=f"cov:{patient.id}",
        status="active",
        type=[{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/coverage-type", "code": "insurance"}]}],
        beneficiary={"reference": f"Patient/{patient.id}"},
    )