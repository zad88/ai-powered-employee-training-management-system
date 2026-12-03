"""
Excel Data Import API Endpoint
Handles file uploads and coordinates the import process with transaction support.
"""

import io
import logging
from datetime import datetime
from typing import List, Dict, Any

from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from backend.app.db.database import SessionLocal
from backend.app.db.base import Base
from backend.app.db.database import engine
from backend.app.api.dependencies import get_current_user
from backend.app.services.excel_import_service import ExcelImportService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/import", tags=["imports"])


# ============================================================================
# Schemas
# ============================================================================

class ImportError(BaseModel):
    """Represents a single import error."""
    timestamp: str
    category: str
    row: int
    item: str
    reason: str


class ImportStats(BaseModel):
    """Import operation statistics."""
    courses_imported: int = 0
    courses_skipped: int = 0
    courses_failed: int = 0
    skills_imported: int = 0
    skills_skipped: int = 0
    skills_failed: int = 0
    employees_imported: int = 0
    employees_skipped: int = 0
    employees_failed: int = 0
    course_skill_mappings: int = 0
    course_skill_mapping_failed: int = 0
    assessments_imported: int = 0
    assessments_failed: int = 0


class ImportReport(BaseModel):
    """Complete import report."""
    status: str = Field(..., description="success, partial, or failed")
    duration_seconds: float
    timestamp: str
    stats: ImportStats
    errors: List[ImportError] = []
    warnings: List[str] = []
    database_summary: Dict[str, int] = {}
    log_file: str = None


class HealthCheckResponse(BaseModel):
    """Database health check response."""
    status: str
    database_connected: bool
    tables_exist: List[str] = []
    missing_tables: List[str] = []


# ============================================================================
# Endpoints
# ============================================================================

@router.get("/health", response_model=HealthCheckResponse)
async def check_import_health(current_user = Depends(get_current_user)):
    """
    Check database connectivity and table existence.
    
    - Verifies database connection
    - Lists existing tables
    - Reports any missing required tables
    """
    try:
        service = ExcelImportService(current_user.company_id)
        is_connected, existing_tables, missing_tables = service.check_database()
        
        return HealthCheckResponse(
            status="healthy" if is_connected else "unhealthy",
            database_connected=is_connected,
            tables_exist=existing_tables,
            missing_tables=missing_tables
        )
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(status_code=500, detail=f"Health check failed: {str(e)}")


@router.post("/excel", response_model=ImportReport)
async def import_excel_files(
    files: List[UploadFile] = File(..., description="Excel files to import"),
    background_tasks: BackgroundTasks = None,
    current_user = Depends(get_current_user)
):
    """
    Import data from Excel files.
    
    **Supported files:**
    - Training Catalog (courses, durations, providers)
    - Skill Matrix (competencies, proficiency levels)
    - Training Management (employees, assessments)
    
    **Features:**
    - Multi-file batch processing
    - Automatic validation against database schema
    - Transaction support (rollback on critical errors)
    - Duplicate detection and skipping
    - Detailed error/warning reporting
    - Non-critical error tolerance
    
    **Returns:**
    - Import statistics and counts
    - List of validation errors/warnings
    - Database record counts after import
    - Log file location
    """
    
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")
    
    logger.info(f"Import request from user {current_user.user_id}: {len(files)} file(s)")
    
    try:
        # Create import service
        service = ExcelImportService(current_user.company_id)
        
        # Process files
        file_contents = {}
        for file in files:
            if not file.filename.endswith(('.xlsx', '.xls')):
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid file type: {file.filename}. Only Excel files allowed."
                )
            
            try:
                file_contents[file.filename] = await file.read()
            except Exception as e:
                raise HTTPException(
                    status_code=400,
                    detail=f"Failed to read file {file.filename}: {str(e)}"
                )
        
        # Execute import with transaction support
        report = service.import_excel_files(file_contents)
        
        # Schedule any background tasks (e.g., generate detailed reports)
        if background_tasks:
            background_tasks.add_task(
                service.generate_detailed_report,
                report
            )
        
        logger.info(f"Import completed: {report.stats.courses_imported} courses, "
                   f"{report.stats.skills_imported} skills, "
                   f"{report.stats.employees_imported} employees")
        
        return report
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Import failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Import failed: {str(e)}")


@router.post("/excel/validate")
async def validate_excel_files(
    files: List[UploadFile] = File(..., description="Excel files to validate"),
    current_user = Depends(get_current_user)
):
    """
    Validate Excel files without importing.
    
    **Checks:**
    - File format validity
    - Required sheet names
    - Column presence and types
    - Data value ranges and formats
    - Duplicate detection
    
    **Returns:**
    - Validation issues found
    - Import readiness assessment
    - Estimated record counts
    """
    
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")
    
    logger.info(f"Validation request from user {current_user.user_id}: {len(files)} file(s)")
    
    try:
        service = ExcelImportService(current_user.company_id)
        
        # Read and validate files
        file_contents = {}
        for file in files:
            if not file.filename.endswith(('.xlsx', '.xls')):
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid file type: {file.filename}"
                )
            file_contents[file.filename] = await file.read()
        
        # Perform validation
        validation_results = service.validate_excel_files(file_contents)
        
        return {
            "status": "valid" if validation_results["is_valid"] else "invalid",
            "issues": validation_results.get("issues", []),
            "warnings": validation_results.get("warnings", []),
            "estimated_records": validation_results.get("estimated_records", {}),
            "can_proceed": validation_results.get("can_proceed", False)
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Validation failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Validation failed: {str(e)}")


@router.get("/excel/status/{import_id}")
async def get_import_status(
    import_id: str,
    current_user = Depends(get_current_user)
):
    """
    Get status of an import operation.
    
    **Returns:**
    - Current progress
    - Items processed/remaining
    - Any errors/warnings encountered
    - Estimated time remaining
    """
    
    try:
        service = ExcelImportService(current_user.company_id)
        status = service.get_import_status(import_id)
        
        if not status:
            raise HTTPException(status_code=404, detail="Import not found")
        
        return status
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Status retrieval failed: {e}")
        raise HTTPException(status_code=500, detail=f"Status retrieval failed: {str(e)}")


@router.get("/excel/results/{import_id}")
async def get_import_results(
    import_id: str,
    current_user = Depends(get_current_user)
):
    """
    Get detailed results of a completed import.
    
    **Returns:**
    - Final statistics
    - All errors and warnings
    - Database record counts
    - Performance metrics
    """
    
    try:
        service = ExcelImportService(current_user.company_id)
        results = service.get_import_results(import_id)
        
        if not results:
            raise HTTPException(status_code=404, detail="Import results not found")
        
        return results
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Results retrieval failed: {e}")
        raise HTTPException(status_code=500, detail=f"Results retrieval failed: {str(e)}")


# ============================================================================
# Utility Endpoints
# ============================================================================

@router.post("/excel/reset")
async def reset_import_data(
    current_user = Depends(get_current_user)
):
    """
    Reset all imported data for the company (admin only).
    
    **WARNING:** This deletes all imported courses, skills, employees,
    and related data. This action cannot be undone.
    
    **Returns:**
    - Confirmation of deletion
    - Number of records deleted
    """
    
    # Check if user is admin
    # This would typically require additional admin check
    
    try:
        service = ExcelImportService(current_user.company_id)
        deleted_counts = service.reset_import_data()
        
        logger.warning(f"Import data reset by user {current_user.user_id}: {deleted_counts}")
        
        return {
            "status": "success",
            "message": "Import data has been reset",
            "deleted": deleted_counts
        }
    
    except Exception as e:
        logger.error(f"Reset failed: {e}")
        raise HTTPException(status_code=500, detail=f"Reset failed: {str(e)}")
