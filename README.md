# HealthBridge AI - Enterprise Healthcare Prior Authorization & Claims Intelligence Platform

## Overview
HealthBridge AI is a production-oriented AI platform that helps healthcare operations teams process prior authorization requests, understand insurance policies, validate claims, and identify missing documentation.

## Technology Stack
- **Backend**: Python, FastAPI
- **AI Orchestration**: LangGraph, LangChain
- **RAG**: ChromaDB, embeddings, reranking
- **LLM**: Azure OpenAI integration
- **Frontend**: React, TypeScript
- **Database**: PostgreSQL
- **Healthcare Interoperability**: FHIR R4
- **Cloud**: Azure services
- **Security**: JWT, RBAC, audit logging
- **Testing**: Pytest, API integration tests
- **Deployment**: Docker, GitHub Actions

## Project Structure
```
HealthBridgeAI/
├── app/                    # Main application package
│   ├── api/               # REST API routes (auth, prior-auth, claims, policies)
│   ├── core/              # Configuration, database setup, dependencies
│   ├── models/            # SQLAlchemy models (AuthorizationRequest, Policy, Claim, etc.)
│   ├── schemas/           # Pydantic schemas for request/response validation
│   ├── services/          # Business logic layer (policy service, LLM service, validation service)
│   ├── repositories/      # Data access pattern
│   ├── llm/               # LLM integration and agent orchestration
│   ├── rag/               # Document ingestion and retrieval pipeline
│   └── agents/            # LangGraph multi-agent workflows
├── docs/                    # Project documentation
│   ├── requirements.md
│   ├── architecture.md
│   └── api_documentation.md
├── data/                    # Sample data and synthetic datasets
│   ├── sample_policies/
│   └── fhir_samples/
├── tests/                   # Test suite
│   ├── unit/
│   └── integration/
├── scripts/                 # Utility scripts
│   └── ingest_pipeline.py
├── docker/                  # Docker configuration
│   ├── Dockerfile
│   └── docker-compose.yml
├── .github/workflows/       # CI/CD pipelines
└── setup.py/poetry.lock     # Dependency management
```

## Quick Start
```bash
# Install dependencies
pip install -r requirements.txt

# Set up environment variables
cp .env.example .env
# Configure: DATABASE_URL, AZURE_OPENAI_KEY, etc.

# Run the development server
uvicorn app.main:app --reload

# Access API docs at http://localhost:8000/api/docs