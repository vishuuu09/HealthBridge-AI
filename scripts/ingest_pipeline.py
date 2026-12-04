"""HealthBridge AI - Policy ingestion pipeline script.

This script ingests policy PDFs/text files into the RAG pipeline,
generates embeddings, and stores them in ChromaDB for later retrieval.
"""

import asyncio
import argparse
import json
import os
from typing import List, Dict, Any

from app.core.config import settings
from app.core.database import get_db, init_db
from app.schemas import PolicyCreate
from app.rag import ingest_policy


async def ingest_single_policy(
    policy_name: str,
    policy_version: str,
    policy_content: str,
    db,
):
    """Ingest a single policy document."""
    # Create policy in database
    from app.models import Policy as PolicyModel
    from sqlalchemy import select

    # Check if already exists
    result = await db.execute(
        select(PolicyModel).where(PolicyModel.name == policy_name)
    )
    existing = result.scalar_one_or_none()

    if existing:
        print(f"Policy '{policy_name}' already exists, updating...")
        # Update existing
        existing.version = policy_version
        existing.content = policy_content
        await db.commit()
        await db.refresh(existing)
        policy_id = existing.id
    else:
        # Create new
        new_policy = PolicyModel(
            name=policy_name,
            version=policy_version,
            content=policy_content,
            metadata={},
        )
        db.add(new_policy)
        await db.commit()
        await db.refresh(new_policy)
        policy_id = new_policy.id

    # Ingest into RAG pipeline
    print(f" ingesting policy '{policy_name}' into RAG pipeline...")
    rag_result = await ingest_policy(db, policy_id)

    print(f"  - Total chunks: {rag_result.get('total_chunks', 0)}")
    print(f"  - Status: {rag_result.get('status', 'unknown')}")

    return policy_id


async def ingest_policy_file(
    file_path: str,
    policy_name: Optional[str] = None,
):
    """Ingest a policy from a text file."""
    # Read the file
    if not os.path.exists(file_path):
        print(f"Error: File '{file_path}' not found")
        return

    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Use filename as policy name if not provided
    if not policy_name:
        policy_name = os.path.splitext(os.path.basename(file_path))[0]

    # Get database session
    async with get_db() as db:
        # Initialize database if needed
        await init_db()

        policy_id = await ingest_single_policy(
            policy_name=policy_name,
            policy_version="1.0",
            policy_content=content,
            db=db,
        )

    print(f"\nPolicy ingestion complete: {policy_name} (ID: {policy_id})")


async def main():
    """Main entry point for the ingestion script."""
    parser = argparse.ArgumentParser(
        description="HealthBridge AI Policy Ingestion Pipeline"
    )
    parser.add_argument(
        "file_path",
        help="Path to the policy text file to ingest"
    )
    parser.add_argument(
        "--name",
        "-n",
        help="Policy name (defaults to filename without extension)",
        default=None
    )
    parser.add_argument(
        "--version",
        "-v",
        help="Policy version (default: 1.0)",
        default="1.0"
    )

    args = parser.parse_args()

    await ingest_policy_file(
        file_path=args.file_path,
        policy_name=args.name,
    )


if __name__ == "__main__":
    asyncio.run(main())