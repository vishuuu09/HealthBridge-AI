# HealthBridge AI — Agentic Healthcare Claims & Prior Authorization Platform

An AI-powered healthcare workflow platform designed to streamline prior authorization, claims analysis, and healthcare policy assistance using Retrieval-Augmented Generation (RAG), agentic workflows, and FHIR-based interoperability.

## Overview

HealthBridge AI simulates healthcare administrative workflows by combining AI-powered policy retrieval with structured patient and claims data.

The platform is designed to help users:
- Retrieve relevant healthcare policy information using semantic search.
- Analyze prior authorization requests against policy guidelines.
- Assist with claims and eligibility-related workflows.
- Access structured patient information through FHIR-compatible APIs.
- Route decisions requiring human oversight for review.

**Note:** This is a portfolio project using synthetic healthcare data. It is not intended for real clinical decisions or production healthcare use.

## Key Features

- **Agentic AI Workflows:** Uses specialized agents to support healthcare administrative tasks.
- **Policy RAG:** Retrieves relevant policy information to support grounded responses.
- **Prior Authorization:** Supports structured prior authorization request workflows.
- **Claims Management:** Provides APIs for claims-related operations.
- **FHIR Integration:** Supports FHIR-oriented patient data exchange.
- **Authentication:** JWT-based authentication and access control.
- **Human Review:** Supports workflows that require human oversight.
- **Automated Testing:** Includes tests for API endpoints and core functionality.

## Architecture

```text
                Client / API Consumer
                         |
                         v
                  FastAPI Backend
                         |
          +--------------+--------------+
          |              |              |
          v              v              v
      Patient APIs   Claims APIs   Prior Auth APIs
          |              |              |
          +--------------+--------------+
                         |
                         v
                  Agentic Workflows
                         |
                 +-------+-------+
                 |               |
                 v               v
             RAG Engine      AI Agents
                 |               |
                 v               v
          Policy Knowledge   Workflow Logic
                 |
                 v
          Vector Database
                         |
                         v
                Database Layer
                         |
                         v
                PostgreSQL / SQLite
```

## Tech Stack

| Category | Technologies |
|---|---|
| Backend | Python, FastAPI |
| AI / Agentic AI | LangChain, LangGraph |
| RAG | ChromaDB, Sentence Transformers |
| Database | SQLAlchemy, PostgreSQL / SQLite |
| Healthcare Interoperability | FHIR |
| Authentication | JWT |
| Testing | Pytest, HTTPX |
| DevOps | Docker, GitHub Actions |

*The listed technologies describe the project stack; optional integrations and deployment components may require additional configuration.*

## Project Structure

```text
HealthBridgeAI/
│
├── app/
│   ├── api/
│   │   ├── auth.py
│   │   ├── claims.py
│   │   ├── fhir.py
│   │   ├── patients.py
│   │   ├── policies.py
│   │   └── prior_auth.py
│   │
│   ├── core/
│   │   ├── config.py
│   │   └── database.py
│   │
│   ├── agents.py
│   ├── main.py
│   ├── models.py
│   ├── rag.py
│   └── schemas.py
│
├── scripts/
│   └── ingest_pipeline.py
│
├── tests/
│   ├── conftest.py
│   ├── test_auth.py
│   ├── test_health.py
│   ├── test_patients_fhir.py
│   ├── test_policies_claims.py
│   ├── test_prior_auth.py
│   └── test_rag.py
│
├── docker/
│   ├── Dockerfile
│   └── docker-compose.yml
│
├── .github/
│   └── workflows/
│       └── ci.yml
│
├── requirements.txt
├── pytest.ini
└── README.md
```

## Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/vishuuu09/HealthBridge-AI.git
cd HealthBridge-AI
```

### 2. Create a virtual environment

**Windows PowerShell:**

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root.

```env
HB_DATABASE_URL=sqlite+aiosqlite:///./healthbridge.db

HB_AZURE_OPENAI_API_KEY=
HB_AZURE_OPENAI_ENDPOINT=
HB_AZURE_OPENAI_DEPLOYMENT_NAME=gpt-4o

HB_CHROMA_PERSIST_DIR=./chroma_db

HB_SECRET_KEY=replace-with-a-secure-secret
HB_DEBUG=true
```

Add valid AI provider credentials only if you have configured that integration. Never commit your `.env` file.

### 5. Run the application

```bash
uvicorn app.main:app --reload
```

The API will be available at:

```text
http://localhost:8000
```

Interactive API documentation:

```text
http://localhost:8000/docs
```

## Running Tests

Run the test suite using:

```bash
pytest -v
```

## Docker

Docker configuration is included in the project.

Once the Docker configuration is verified, you can build and run the application using:

```bash
docker compose -f docker/docker-compose.yml up --build
```

## Security & Responsible AI

- Uses synthetic data for development and demonstration.
- Provides authentication and access-control mechanisms.
- Supports human oversight for sensitive administrative workflows.
- Designed around policy-grounded information retrieval.
- Not intended to replace healthcare professionals or make autonomous clinical decisions.

## Future Improvements

- Expand FHIR R4 resource coverage.
- Improve policy retrieval and citation evaluation.
- Add workflow observability and audit reporting.
- Enhance human-in-the-loop approval workflows.
- Add deployment automation and monitoring.

## Author

**Sai Vishal Mittapalli**

- GitHub: [@vishuuu09](https://github.com/vishuuu09)

---

*Built as an AI engineering portfolio project exploring agentic workflows, RAG, healthcare interoperability, and backend engineering.*
