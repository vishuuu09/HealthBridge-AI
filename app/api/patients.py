"""HealthBridge AI - Patient management API routes."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List, Optional

from app.core.database import get_db
from app.schemas import (
    Patient,
    PatientCreate,
    HealthBridgeResponse,
    ErrorResponse,
)
from app.models import Patient as PatientModel


router = APIRouter(prefix="/patients", tags=["patients"])


def _parse_dob(dob: Optional[str]) -> Optional[datetime]:
    """Parse a YYYY-MM-DD string into a datetime, or None."""
    if not dob:
        return None
    try:
        return datetime.strptime(dob[:10], "%Y-%m-%d")
    except ValueError:
        return None


def _format_dob(dob) -> Optional[str]:
    """Format a datetime dob as YYYY-MM-DD, or None."""
    return dob.strftime("%Y-%m-%d") if dob else None


@router.post(
    "/",
    response_model=Patient,
    status_code=status.HTTP_201_CREATED,
    response_model_by_alias=False,
)
async def create_patient(
    patient_create: PatientCreate,
    db: AsyncSession = Depends(get_db),
):
    """Create a new patient record."""
    # Check if patient with same FHIR ID already exists
    if patient_create.fhir_id:
        result = await db.execute(
            select(PatientModel).where(PatientModel.fhir_id == patient_create.fhir_id)
        )
        existing = result.scalar_one_or_none()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Patient with FHIR ID {patient_create.fhir_id} already exists",
            )

    # Create patient
    new_patient = PatientModel(
        fhir_id=patient_create.fhir_id,
        name=patient_create.name,
        dob=_parse_dob(patient_create.dob),
        gender=patient_create.gender,
        insurance_id=patient_create.insurance_id,
    )

    db.add(new_patient)
    await db.commit()
    await db.refresh(new_patient)

    return Patient(
        id=new_patient.id,
        fhir_id=new_patient.fhir_id,
        name=new_patient.name,
        dob=_format_dob(new_patient.dob),
        gender=new_patient.gender,
        insurance_id=new_patient.insurance_id,
        created_at=str(new_patient.created_at) if new_patient.created_at else "",
        updated_at=str(new_patient.updated_at) if new_patient.updated_at else "",
    )


@router.get(
    "/",
    response_model=List[Patient],
    response_model_by_alias=False,
)
async def list_patients(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    """List all patients."""
    result = await db.execute(
        select(PatientModel).offset(skip).limit(limit)
    )
    patients = result.scalars().all()

    return [
        Patient(
            id=p.id,
            fhir_id=p.fhir_id,
            name=p.name,
            dob=_format_dob(p.dob),
            gender=p.gender,
            insurance_id=p.insurance_id,
            created_at=str(p.created_at) if p.created_at else "",
            updated_at=str(p.updated_at) if p.updated_at else "",
        )
        for p in patients
    ]


@router.get(
    "/{patient_id}",
    response_model=Patient,
    response_model_by_alias=False,
)
async def get_patient(
    patient_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get a specific patient by ID."""
    result = await db.execute(
        select(PatientModel).where(PatientModel.id == patient_id)
    )
    patient = result.scalar_one_or_none()

    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient with ID {patient_id} not found",
        )

    return Patient(
        id=patient.id,
        fhir_id=patient.fhir_id,
        name=patient.name,
        dob=_format_dob(patient.dob),
        gender=patient.gender,
        insurance_id=patient.insurance_id,
        created_at=str(patient.created_at) if patient.created_at else "",
        updated_at=str(patient.updated_at) if patient.updated_at else "",
    )


@router.put(
    "/{patient_id}",
    response_model=Patient,
    response_model_by_alias=False,
)
async def update_patient(
    patient_id: int,
    patient_update: PatientCreate,
    db: AsyncSession = Depends(get_db),
):
    """Update a patient record."""
    result = await db.execute(
        select(PatientModel).where(PatientModel.id == patient_id)
    )
    patient = result.scalar_one_or_none()

    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient with ID {patient_id} not found",
        )

    # Update fields
    patient.name = patient_update.name
    patient.dob = _parse_dob(patient_update.dob)
    patient.gender = patient_update.gender
    patient.insurance_id = patient_update.insurance_id

    await db.commit()
    await db.refresh(patient)

    return Patient(
        id=patient.id,
        fhir_id=patient.fhir_id,
        name=patient.name,
        dob=_format_dob(patient.dob),
        gender=patient.gender,
        insurance_id=patient.insurance_id,
        created_at=str(patient.created_at) if patient.created_at else "",
        updated_at=str(patient.updated_at) if patient.updated_at else "",
    )