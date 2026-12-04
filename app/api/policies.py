"""HealthBridge AI - Policy management API routes."""

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List, Optional

from app.core.database import get_db
from app.schemas import (
    PolicyCreate,
    Policy,
    HealthBridgeResponse,
    ErrorResponse,
)
from app.models import Policy as PolicyModel


router = APIRouter(prefix="/policies", tags=["policies"])


@router.post(
    "/ingest",
    response_model=Policy,
    status_code=status.HTTP_201_CREATED,
    response_model_by_alias=False,
)
async def ingest_policy_document(
    policy_create: PolicyCreate,
    db: AsyncSession = Depends(get_db),
):
    """Ingest a policy document into the system."""
    # Check if policy with same name already exists
    result = await db.execute(
        select(PolicyModel).where(PolicyModel.name == policy_create.name)
    )
    existing = result.scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Policy '{policy_create.name}' already exists",
        )

    # Create policy
    new_policy = PolicyModel(
        name=policy_create.name,
        version=policy_create.version,
        content=policy_create.content,
        metadata=policy_create.metadata or {},
    )

    db.add(new_policy)
    await db.commit()
    await db.refresh(new_policy)

    # Ingest into RAG pipeline
    from app.rag import ingest_policy as rag_ingest
    rag_result = await rag_ingest(db, new_policy.id)

    return Policy(
        id=new_policy.id,
        name=new_policy.name,
        version=new_policy.version,
        content=new_policy.content,
        embedding=rag_result.get("embedding"),
        created_at=str(new_policy.created_at) if new_policy.created_at else "",
        updated_at=str(new_policy.updated_at) if new_policy.updated_at else "",
    )


@router.get(
    "/",
    response_model=List[Policy],
    response_model_by_alias=False,
)
async def list_policies(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    """List all policy documents."""
    result = await db.execute(
        select(PolicyModel).offset(skip).limit(limit)
    )
    policies = result.scalars().all()

    return [
        Policy(
            id=p.id,
            name=p.name,
            version=p.version,
            content=p.content[:100] + "..." if len(p.content) > 100 else p.content,
            embedding=p.embedding,
            created_at=str(p.created_at) if p.created_at else "",
            updated_at=str(p.updated_at) if p.updated_at else "",
        )
        for p in policies
    ]


@router.get(
    "/{policy_id}",
    response_model=Policy,
    response_model_by_alias=False,
)
async def get_policy(
    policy_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get a specific policy by ID."""
    result = await db.execute(
        select(PolicyModel).where(PolicyModel.id == policy_id)
    )
    policy = result.scalar_one_or_none()

    if not policy:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Policy with ID {policy_id} not found",
        )

    return Policy(
        id=policy.id,
        name=policy.name,
        version=policy.version,
        content=policy.content,
        embedding=policy.embedding,
        created_at=str(policy.created_at) if policy.created_at else "",
        updated_at=str(policy.updated_at) if policy.updated_at else "",
    )