"""HealthBridge AI - Database models for healthcare entities."""

from sqlalchemy import (
    Column, Integer, String, Float, DateTime, Text, Boolean, JSON, Index, ForeignKey
)
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship, Session

from app.core.database import Base


class User(Base):
    """User model for authentication and RBAC."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(200), nullable=False, unique=True)
    hashed_password = Column(Text, nullable=False)
    role = Column(String(50), nullable=False, default="clinician")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    # Relationships
    requests = relationship("AuthorizationRequest", back_populates="requested_by")
    audit_log = relationship("AuditLog", back_populates="user")


class Policy(Base):
    """Insurance policy document model."""
    __tablename__ = "policies"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False, unique=True)
    version = Column(String(50), nullable=False, default="1.0")
    content = Column(Text, nullable=False)  # Full policy text
    embedding = Column(JSON, nullable=True)  # Vector embedding for RAG
    metadata = Column(JSON, nullable=True)  # Chunking info, source metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    requests = relationship("AuthorizationRequest", back_populates="policy")
    chunks = relationship("Chunk", back_populates="policy", cascade="all, delete-orphan")


class Patient(Base):
    """Patient/FHIR Patient resource model."""
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, index=True)
    fhir_id = Column(String(100), nullable=True, unique=True)  # External FHIR ID
    name = Column(String(200), nullable=False)
    dob = Column(DateTime, nullable=True)  # Date of birth
    gender = Column(String(50), nullable=True)
    insurance_id = Column(String(100), nullable=True)
    metadata = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    requests = relationship("AuthorizationRequest", back_populates="patient")
    claims = relationship("Claim", back_populates="patient")

    __table_args__ = (
        Index("ix_patients_fhir_id", "fhir_id"),
    )


class AuthorizationRequest(Base):
    """Prior authorization request model."""
    __tablename__ = "authorization_requests"

    id = Column(Integer, primary_key=True, index=True)
    request_id = Column(String(100), nullable=False, unique=True)  # External request ID
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False)  # FK to patients
    policy_id = Column(Integer, ForeignKey("policies.id"), nullable=True)  # FK to policies
    requested_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    # Request details
    request_type = Column(String(100), nullable=False)  # e.g., "procedure", "medication", "device"
    requested_service = Column(Text, nullable=False)
    clinical_indication = Column(Text, nullable=True)
    urgency_level = Column(String(20), nullable=True)  # "routine", "urgent", "emergency"

    # Status tracking
    status = Column(String(50), nullable=False, default="submitted")  # submitted, under_review, approved, denied
    priority = Column(String(20), nullable=True)

    # LLM analysis results
    coverage_analysis = Column(JSON, nullable=True)  # LLM coverage determination
    missing_documentation = Column(JSON, nullable=True)  # Identified gaps
    decision_support = Column(JSON, nullable=True)  # Agent workflow output

    # Audit trail
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    reviewed_by = Column(String(100), nullable=True)  # Human reviewer or "system"
    audit_log = Column(JSON, nullable=True)  # Change history

    # Relationships
    patient = relationship("Patient", back_populates="requests")
    policy = relationship("Policy", back_populates="requests")
    requested_by = relationship("User", back_populates="requests")

    __table_args__ = (
        Index("ix_authorization_requests_request_id", "request_id"),
        Index("ix_authorization_requests_patient_id", "patient_id"),
        Index("ix_authorization_requests_status", "status"),
    )


class Claim(Base):
    """Claims processing model."""
    __tablename__ = "claims"

    id = Column(Integer, primary_key=True, index=True)
    claim_id = Column(String(100), nullable=False, unique=True)  # External claim ID
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False)  # FK to patients
    policy_id = Column(Integer, ForeignKey("policies.id"), nullable=True)  # FK to policies

    # Claim details
    service_date = Column(DateTime, nullable=True)
    diagnosis_codes = Column(JSON, nullable=True)  # ICD codes
    procedure_codes = Column(JSON, nullable=True)  # CPT/HCPCS codes
    billed_amount = Column(Float, nullable=True)
    allowed_amount = Column(Float, nullable=True)

    # Status
    status = Column(String(50), nullable=False, default="pending")  # pending, under_review, approved, denied
    review_status = Column(String(50), nullable=True)  # Detailed review state

    # LLM analysis
    coverage_analysis = Column(JSON, nullable=True)
    clinical_validation = Column(JSON, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    reviewed_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    patient = relationship("Patient", back_populates="claims")
    policy = relationship("Policy", back_populates="claims")

    __table_args__ = (
        Index("ix_claims_claim_id", "claim_id"),
        Index("ix_claims_patient_id", "patient_id"),
    )


class AuditLog(Base):
    """Audit log for all changes (RBAC, security, compliance)."""
    __tablename__ = "audit_log"

    id = Column(Integer, primary_key=True, index=True)
    action = Column(String(100), nullable=False)  # Created, updated, approved, denied, etc.
    entity_type = Column(String(50), nullable=False)  # policy, request, claim, patient
    entity_id = Column(Integer, nullable=False)
    user_id = Column(String(100), nullable=True)  # "system" or human user
    details = Column(JSON, nullable=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())

    # Relationship
    user = relationship("User", back_populates="audit_log")


class Chunk(Base):
    """Document chunk for RAG pipeline."""
    __tablename__ = "chunks"

    id = Column(Integer, primary_key=True, index=True)
    policy_id = Column(Integer, ForeignKey("policies.id"), nullable=True)  # FK to policies
    chunk_index = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)  # Text chunk
    embedding = Column(JSON, nullable=True)  # Vector embedding
    metadata = Column(JSON, nullable=True)  # Source page, section, etc.
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    policy = relationship("Policy", back_populates="chunks")