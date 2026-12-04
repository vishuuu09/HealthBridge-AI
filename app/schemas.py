"""HealthBridge AI - Pydantic schemas for request/response validation."""

from datetime import datetime
from typing import Optional, List, Dict, Any, Union
from pydantic import BaseModel, Field, field_validator


# ===== Authentication Schemas =====

class Token(BaseModel):
    """JWT token response."""
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(default=86400)  # 24 hours in seconds


class TokenData(BaseModel):
    """Decoded token data."""
    sub: str  # subject (user ID or "system")
    roles: Optional[List[str]] = None
    aud: Optional[List[str]] = None


class UserCreate(BaseModel):
    """User creation request."""
    email: str = Field(..., description="User email address")
    password: str = Field(..., min_length=8, description="User password")
    role: str = Field(default="clinician", description="User role")


class UserInDB(BaseModel):
    """User representation in database."""
    id: str
    email: str
    role: str
    is_active: bool = True


# ===== Prior Authorization Schemas =====

class PriorAuthorizationRequestCreate(BaseModel):
    """Create a new prior authorization request."""
    request_id: str = Field(..., description="External request ID")
    patient_id: int = Field(..., description="Patient ID")
    policy_id: Optional[int] = Field(default=None, description="Policy ID")
    request_type: str = Field(..., description="Type of request")
    requested_service: str = Field(..., description="Requested service/procedure")
    clinical_indication: Optional[str] = Field(
        default=None, description="Clinical indication")
    urgency_level: str = Field(
        default="routine", description="Urgency level")
    metadata: Optional[Dict[str, Any]] = Field(
        default=None, description="Additional metadata")


class PriorAuthorizationRequestUpdate(BaseModel):
    """Update a prior authorization request status."""
    status: str = Field(
        ..., description="New status: submitted, under_review, approved, denied")
    reviewed_by: Optional[str] = Field(
        default=None, description="Reviewer ID")
    notes: Optional[str] = Field(
        default=None, description="Review notes")


class PriorAuthorizationRequest(PriorAuthorizationRequestCreate):
    """Prior authorization request response."""
    id: int
    patient_id: int
    policy_id: Optional[int]
    status: str = "submitted"
    coverage_analysis: Optional[Dict[str, Any]] = None
    missing_documentation: Optional[List[str]] = None
    decision_support: Optional[Dict[str, Any]] = None
    created_at: str
    reviewed_at: Optional[str] = None
    reviewed_by: Optional[str] = None

    class Config:
        from_attributes = True


# ===== Policy Schemas =====

class PolicyCreate(BaseModel):
    """Create/ingest a policy document."""
    name: str = Field(..., description="Policy name/identifier")
    version: str = Field(default="1.0", description="Policy version")
    content: str = Field(..., description="Full policy text content")
    metadata: Optional[Dict[str, Any]] = Field(
        default=None, description="Source metadata")


class Policy(PolicyCreate):
    """Policy response."""
    id: int
    embedding: Optional[List[float]] = None
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True


# ===== Patient Schemas =====

class PatientCreate(BaseModel):
    """Create a patient record."""
    fhir_id: Optional[str] = Field(
        default=None, description="External FHIR Patient ID")
    name: str = Field(..., description="Patient name")
    dob: Optional[str] = Field(
        default=None, description="Date of birth (YYYY-MM-DD)")
    gender: Optional[str] = Field(
        default=None, description="Patient gender")
    insurance_id: Optional[str] = Field(
        default=None, description="Insurance policy ID")

    @field_validator("dob")
    @classmethod
    def validate_dob(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        try:
            datetime.strptime(v[:10], "%Y-%m-%d")
        except ValueError:
            raise ValueError("dob must be in YYYY-MM-DD format")
        return v


class Patient(PatientCreate):
    """Patient response."""
    id: int
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True


# ===== Claim Schemas =====

class ClaimCreate(BaseModel):
    """Create a claim record."""
    claim_id: str = Field(..., description="External claim ID")
    patient_id: int = Field(..., description="Patient ID")
    policy_id: Optional[int] = Field(
        default=None, description="Policy ID")
    service_date: Optional[str] = Field(
        default=None, description="Service date (ISO format)")
    diagnosis_codes: Optional[List[str]] = Field(
        default=None, description="ICD diagnosis codes")
    procedure_codes: Optional[List[str]] = Field(
        default=None, description="CPT/HCPCS procedure codes")
    billed_amount: Optional[float] = Field(
        default=None, description="Billed amount")
    allowed_amount: Optional[float] = Field(
        default=None, description="Allowed amount")


class Claim(ClaimCreate):
    """Claim response."""
    id: int
    status: str = "pending"
    review_status: Optional[str] = None
    created_at: str
    reviewed_at: Optional[str] = None

    class Config:
        from_attributes = True


# ===== RAG / Retrieval Schemas =====

class ChunkSearchResult(BaseModel):
    """RAG search result chunk."""
    id: int
    policy_id: Optional[int]
    chunk_index: int
    content: str
    score: float = Field(default=0.0, description="Similarity score")
    metadata: Optional[Dict[str, Any]] = None

    class Config:
        from_attributes = True


class PolicySearchResult(BaseModel):
    """Policy search result with citations."""
    policy_name: str
    policy_version: str
    chunks: List[ChunkSearchResult]
    total_chunks: int


# ===== FHIR Schemas =====

class FHIRPatient(BaseModel):
    """FHIR Patient resource summary."""
    resourceType: str = "Patient"
    id: str
    meta: Optional[Dict[str, Any]] = None
    text: Optional[Dict[str, Any]] = None
    identifier: Optional[List[Dict[str, Any]]] = None
    name: Optional[List[Dict[str, Any]]] = None
    telecom: Optional[List[Dict[str, Any]]] = None
    gender: Optional[str] = None
    birthDate: Optional[str] = None
    address: Optional[List[Dict[str, Any]]] = None


class FHIRCoverage(BaseModel):
    """FHIR Coverage resource summary."""
    resourceType: str = "Coverage"
    id: str
    status: str
    type: Optional[List[Dict[str, Any]]] = None
    beneficiary: Optional[Dict[str, Any]] = None
    period: Optional[Dict[str, Any]] = None


# ===== Response Schemas =====

class HealthBridgeResponse(BaseModel):
    """Base HealthBridge response."""
    success: bool = True
    message: str
    data: Optional[Any] = None
    error: Optional[str] = None


class ErrorResponse(BaseModel):
    """Error response schema."""
    success: bool = False
    message: str
    error_code: str
    details: Optional[Dict[str, Any]] = None