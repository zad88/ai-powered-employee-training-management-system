import os
import backend.app.db.models

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.app.api.dependencies import authorize_business_request
from backend.app.api.auth import router as auth_router
from backend.app.api.tna import router as tna_router
from backend.app.api.employee_imports import router as employee_imports_router
from backend.app.api.client_imports import router as client_imports_router
from backend.app.api.skill_assessments import router as skill_assessments_router
from backend.app.api.competency_frameworks import (
    router as competency_frameworks_router,
)
from backend.app.api.health import router as health_router
from backend.app.api.employees import router as employees_router
from backend.app.api.skills import router as skills_router
from backend.app.api.job_skills import router as job_skills_router
from backend.app.api.user_management import (
    router as user_management_router,
    public_router as invitation_router,
)
from backend.app.api.courses import router as courses_router
from backend.app.api.course_certificates import router as course_certificates_router
from backend.app.api.course_skills import router as course_skills_router
from backend.app.api.course_sessions import router as course_sessions_router
from backend.app.api.training_plans import router as training_plans_router
from backend.app.api.plan_courses import router as plan_courses_router
from backend.app.api.enrollments import router as enrollments_router

from backend.app.api.session_attendance import router as session_attendance_router
from backend.app.api.session_feedback import router as session_feedback_router
from backend.app.api.enrollment_assessments import (
    router as enrollment_assessments_router
)
from backend.app.api.excel_import import router as excel_import_router


app = FastAPI(
    title="AI-Powered Employee Training Management System",
    description="Backend API for employee training management",
    version="0.1.0",
)

# Configure CORS
frontend_origins = os.getenv("FRONTEND_ORIGINS", "http://localhost:3000").split(",")
frontend_origins = [origin.strip() for origin in frontend_origins]

app.add_middleware(
    CORSMiddleware,
    allow_origins=frontend_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)



@app.get("/")
def home():
    return {"message": "AI Training Manager API is running!"}


app.include_router(health_router)
app.include_router(auth_router)
app.include_router(invitation_router)
business_auth = [Depends(authorize_business_request)]
app.include_router(tna_router, dependencies=business_auth, prefix="/api")
app.include_router(employees_router, dependencies=business_auth, prefix="/api")
app.include_router(skills_router, dependencies=business_auth, prefix="/api")
app.include_router(job_skills_router, dependencies=business_auth, prefix="/api")
app.include_router(user_management_router, dependencies=business_auth, prefix="/api")
app.include_router(courses_router, dependencies=business_auth, prefix="/api")
app.include_router(course_certificates_router, dependencies=business_auth, prefix="/api")
app.include_router(course_skills_router, dependencies=business_auth, prefix="/api")
app.include_router(skill_assessments_router, dependencies=business_auth, prefix="/api")
app.include_router(competency_frameworks_router, dependencies=business_auth, prefix="/api")
app.include_router(course_sessions_router, dependencies=business_auth, prefix="/api")
app.include_router(training_plans_router, dependencies=business_auth, prefix="/api")
app.include_router(plan_courses_router, dependencies=business_auth, prefix="/api")
app.include_router(enrollments_router, dependencies=business_auth, prefix="/api")
app.include_router(session_attendance_router, dependencies=business_auth, prefix="/api")
app.include_router(session_feedback_router, dependencies=business_auth, prefix="/api")
app.include_router(enrollment_assessments_router, dependencies=business_auth, prefix="/api")
app.include_router(employee_imports_router, dependencies=business_auth, prefix="/api")
app.include_router(client_imports_router, dependencies=business_auth, prefix="/api")
app.include_router(excel_import_router, dependencies=business_auth, prefix="/api")
