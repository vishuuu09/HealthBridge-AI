"""HealthBridge AI - Main application entry point for Prior Authorization & Claims Intelligence Platform."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: initialize database on startup."""
    await init_db()
    yield


app = FastAPI(
    title="HealthBridge AI API",
    description="Enterprise Healthcare Prior Authorization & Claims Intelligence Platform",
    version="0.1.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    lifespan=lifespan,
)

# Enable CORS for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Root endpoint
@app.get("/", tags=["root"])
async def root():
    """Root endpoint returning API info."""
    return {
        "message": "Welcome to HealthBridge AI API",
        "version": "0.1.0",
        "docs": "/api/docs",
    }

# Health check
@app.get("/health", tags=["root"])
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "healthbridge-ai"}

# Include API routers
from app.api import auth, prior_auth, claims, policies, fhir, patients  # noqa: E402,F401

app.include_router(auth.router, tags=["auth"])
app.include_router(prior_auth.router, tags=["prior-authorization"])
app.include_router(claims.router, tags=["claims"])
app.include_router(policies.router, tags=["policies"])
app.include_router(fhir.router, tags=["fhir"])
app.include_router(patients.router, tags=["patients"])
