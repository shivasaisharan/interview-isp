import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.core.database import engine, Base, SessionLocal
from app.services.seed_service import seed_database, ensure_schema_columns, ensure_primary_hr_admin
from app.services.decision_service import recover_historical_decisions
from app.services.activity_service import backfill_historical_recruitment_activities

# Routers
from app.api.v1.auth import router as auth_router
from app.api.v1.candidate import router as candidate_router
from app.api.v1.jobs import router as jobs_router, hr_jobs_router
from app.api.v1.applications import router as applications_router
from app.api.v1.interviews import router as interviews_router
from app.api.v1.reports import router as reports_router
from app.api.v1.rankings import router as rankings_router
from app.api.v1.decisions import router as decisions_router
from app.api.v1.hr_decisions import router as hr_decisions_router, hr_base_router
from app.api.v1.activity import router as activity_router, candidate_activities_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.organization import router as organization_router
from app.api.v1.analytics import router as analytics_router, audit_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Ensure tables & additive schema columns exist, seed demo data, restore admin
    Base.metadata.create_all(bind=engine)
    ensure_schema_columns(engine)
    db = SessionLocal()
    try:
        seed_database(db)
        if ensure_primary_hr_admin(db):
            print("[RBAC Migration] Restored primary administrator role for hr@smartrecruit.io in global-tech.")
        recovered = recover_historical_decisions(db)
        if recovered > 0:
            print(f"[Decision History Migration] Successfully recovered {recovered} historical decision records.")
        backfilled_activities = backfill_historical_recruitment_activities(db)
        if backfilled_activities > 0:
            print(f"[Activity History Migration] Successfully backfilled {backfilled_activities} recruitment activity records.")
    finally:
        db.close()
    yield
    # Shutdown

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="End-to-End — Intelligent Resume Analysis, Smart Candidate Matching and AI-Powered Mock Interviews.",
    lifespan=lifespan
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount upload directory
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(settings.UPLOAD_DIR)), name="uploads")

# Include API v1 routers
prefix = settings.API_V1_PREFIX
app.include_router(auth_router, prefix=prefix)
app.include_router(candidate_router, prefix=prefix)
app.include_router(jobs_router, prefix=prefix)
app.include_router(hr_jobs_router, prefix=prefix)
app.include_router(applications_router, prefix=prefix)
app.include_router(interviews_router, prefix=prefix)
app.include_router(reports_router, prefix=prefix)
app.include_router(rankings_router, prefix=prefix)
app.include_router(decisions_router, prefix=prefix)
app.include_router(hr_decisions_router, prefix=prefix)
app.include_router(hr_base_router, prefix=prefix)
app.include_router(hr_base_router, prefix="")
app.include_router(activity_router, prefix=prefix)
app.include_router(candidate_activities_router, prefix=prefix)
app.include_router(notifications_router, prefix=prefix)
app.include_router(organization_router, prefix=prefix)
app.include_router(analytics_router, prefix=prefix)
app.include_router(audit_router, prefix=prefix)

@app.get("/")
def root():
    return {
        "status": "online",
        "product": settings.PROJECT_NAME,
        "brand": "End-to-End",
        "project_title": "End-to-End",
        "tagline": "Intelligent Resume Analysis, Smart Candidate Matching and AI-Powered Mock Interviews.",
        "version": settings.VERSION,
        "api_v1": f"{settings.API_V1_PREFIX}/docs",
        "modules": [
            "AI-Based Resume Parsing",
            "Automated Skill Extraction",
            "Resume and Job Description Matching",
            "Candidate Eligibility Screening",
            "AI-Generated Interview Questions",
            "Interactive Voice & Text AI Mock Interviews",
            "AI Interview Performance Evaluation",
            "Candidate Scoring and Top-5 Ranking",
            "HR Review and Final Hiring Decisions",
            "Supporting Exam Proctoring & Recording Integrity"
        ]
    }
