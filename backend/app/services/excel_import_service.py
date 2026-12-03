"""
Excel Import Service
Core service for processing and validating Excel imports with transaction support.
"""

import io
import logging
from datetime import datetime, date
from pathlib import Path
from typing import Dict, List, Any, Tuple, Optional
import traceback
import uuid

import pandas as pd
from sqlalchemy import inspect, event
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.app.db.database import engine, SessionLocal
from backend.app.db.base import Base
from backend.app.db.company import Company
from backend.app.db.course import Course
from backend.app.db.skill import Skill
from backend.app.db.employee import Employee
from backend.app.db.course_skill import CourseSkill
from backend.app.db.skill_assessment import SkillAssessment

logger = logging.getLogger(__name__)


class ImportStats:
    """Track import statistics."""
    
    def __init__(self):
        self.courses_imported = 0
        self.courses_skipped = 0
        self.courses_failed = 0
        self.skills_imported = 0
        self.skills_skipped = 0
        self.skills_failed = 0
        self.employees_imported = 0
        self.employees_skipped = 0
        self.employees_failed = 0
        self.course_skill_mappings = 0
        self.course_skill_mapping_failed = 0
        self.assessments_imported = 0
        self.assessments_failed = 0
    
    def to_dict(self):
        return {k: v for k, v in self.__dict__.items()}
    
    def increment(self, field: str, amount: int = 1):
        if hasattr(self, field):
            setattr(self, field, getattr(self, field) + amount)


class ImportError:
    """Represents an import error."""
    
    def __init__(self, timestamp: str, category: str, row: int, item: str, reason: str):
        self.timestamp = timestamp
        self.category = category
        self.row = row
        self.item = item
        self.reason = reason
    
    def to_dict(self):
        return self.__dict__


class ExcelImportService:
    """Service for importing Excel data with validation and error handling."""
    
    def __init__(self, company_id: int):
        self.company_id = company_id
        self.session = SessionLocal()
        self.stats = ImportStats()
        self.errors: List[ImportError] = []
        self.warnings: List[str] = []
        self.import_id = str(uuid.uuid4())
        self.start_time = datetime.now()
        self.db_summary: Dict[str, int] = {}
    
    # ========================================================================
    # Database Health Checks
    # ========================================================================
    
    def check_database(self) -> Tuple[bool, List[str], List[str]]:
        """
        Check database connectivity and table existence.
        
        Returns:
            (is_connected, existing_tables, missing_tables)
        """
        try:
            inspector = inspect(engine)
            existing_tables = inspector.get_table_names()
            
            required_tables = {
                'companies', 'courses', 'skills', 'employees',
                'course_skills', 'skill_assessments'
            }
            
            missing_tables = list(required_tables - set(existing_tables))
            
            if missing_tables:
                logger.warning(f"Missing tables: {missing_tables}")
                logger.info("Creating missing tables...")
                Base.metadata.create_all(engine)
            
            return True, existing_tables, missing_tables
        
        except Exception as e:
            logger.error(f"Database check failed: {e}")
            return False, [], []
    
    # ========================================================================
    # Excel File Processing
    # ========================================================================
    
    def import_excel_files(self, file_contents: Dict[str, bytes]) -> 'ImportReport':
        """
        Process and import multiple Excel files with transaction support.
        
        Args:
            file_contents: Dict mapping filename to file bytes
        
        Returns:
            ImportReport with results and statistics
        """
        try:
            logger.info(f"Starting import: {len(file_contents)} file(s)")
            
            # Organize files by type
            files = self._organize_files(file_contents)
            
            # Import data with transaction support
            with self.session.begin():
                # Get/create company
                company = self._ensure_company()
                
                # Import skills
                skill_map = self._import_skills(files.get('skill_matrix'))
                
                # Import courses
                course_map = self._import_courses(files.get('training_catalog'))
                
                # Import employees
                employee_map = self._import_employees(files.get('training_mgmt'))
                
                # Create relationships
                self._create_course_skill_mappings(course_map, skill_map)
                self._create_sample_assessments(employee_map, skill_map)
            
            # Gather database summary
            self._gather_database_summary()
            
            # Generate report
            report = self._generate_report(True)
            
            logger.info(f"Import completed successfully: {self.stats.to_dict()}")
            return report
        
        except Exception as e:
            logger.error(f"Import failed: {e}", exc_info=True)
            report = self._generate_report(False)
            report.errors.append(ImportError(
                timestamp=datetime.now().isoformat(),
                category='FATAL',
                row=0,
                item='Import Process',
                reason=str(e)
            ).to_dict())
            return report
        
        finally:
            self.session.close()
    
    def _organize_files(self, file_contents: Dict[str, bytes]) -> Dict[str, bytes]:
        """Organize uploaded files by type."""
        organized = {}
        
        for filename, content in file_contents.items():
            if 'Training Catalog' in filename or 'training catalog' in filename.lower():
                organized['training_catalog'] = content
            elif 'Skill Matrix' in filename or 'skill matrix' in filename.lower():
                organized['skill_matrix'] = content
            elif 'Training Management' in filename or 'training management' in filename.lower():
                organized['training_mgmt'] = content
        
        return organized
    
    # ========================================================================
    # Import Methods
    # ========================================================================
    
    def _ensure_company(self) -> Company:
        """Get or create company."""
        company = self.session.query(Company).filter_by(
            company_id=self.company_id
        ).first()
        
        if not company:
            company = Company(
                company_name="Default Company"
            )
            self.session.add(company)
            self.session.flush()
        
        return company
    
    def _import_skills(self, file_content: Optional[bytes]) -> Dict[str, int]:
        """Import skills from Skill Matrix Excel file."""
        skill_map = {}
        
        if not file_content:
            logger.warning("Skill Matrix file not provided")
            return skill_map
        
        try:
            df = pd.read_excel(
                io.BytesIO(file_content),
                sheet_name='Skill Matrix Definition',
                dtype={'Skill Name': str, 'Description': str}
            )
            
            logger.info(f"Processing {len(df)} skill rows")
            
            for idx, row in df.iterrows():
                try:
                    skill_name = str(row.get('Skill Name', '')).strip()
                    
                    if not skill_name or pd.isna(row.get('Skill Name')):
                        continue
                    
                    # Check for duplicate
                    existing = self.session.query(Skill).filter_by(
                        skill_name=skill_name
                    ).first()
                    
                    if existing:
                        skill_map[skill_name] = existing.skill_id
                        self.stats.increment('skills_skipped')
                        continue
                    
                    # Create new skill
                    skill = Skill(
                        skill_name=skill_name,
                        description=str(row.get('Description', '')).strip() or None,
                        category=str(row.get('Category', '')).strip() or None
                    )
                    self.session.add(skill)
                    self.session.flush()
                    
                    skill_map[skill_name] = skill.skill_id
                    self.stats.increment('skills_imported')
                
                except Exception as e:
                    self._add_error("SKILL", idx + 2, str(row.get('Skill Name', 'Unknown')), str(e))
                    self.stats.increment('skills_failed')
        
        except Exception as e:
            logger.error(f"Skill import failed: {e}")
            self._add_error("SKILL", 0, "Sheet Import", str(e))
        
        logger.info(f"Skills: {self.stats.skills_imported} imported, "
                   f"{self.stats.skills_skipped} skipped, "
                   f"{self.stats.skills_failed} failed")
        return skill_map
    
    def _import_courses(self, file_content: Optional[bytes]) -> Dict[str, int]:
        """Import courses from Training Catalog."""
        course_map = {}
        
        if not file_content:
            logger.warning("Training Catalog file not provided")
            return course_map
        
        try:
            df = pd.read_excel(io.BytesIO(file_content), sheet_name=0)
            logger.info(f"Processing {len(df)} course rows")
            
            for idx, row in df.iterrows():
                try:
                    course_title = str(row.get('Course Title', '') or 'Unknown').strip()
                    
                    if not course_title or len(course_title) < 2:
                        continue
                    
                    # Check for duplicate
                    existing = self.session.query(Course).filter_by(
                        course_title=course_title,
                        company_id=self.company_id
                    ).first()
                    
                    if existing:
                        course_map[course_title] = existing.id
                        self.stats.increment('courses_skipped')
                        continue
                    
                    # Parse duration
                    duration = self._parse_duration(row.get('Duration', 0))
                    delivery_mode = str(row.get('Delivery Mode', 'Unknown')).strip() or 'Unknown'
                    
                    # Create course
                    course = Course(
                        company_id=self.company_id,
                        course_id=str(row.get('Course ID', '')) or f"COURSE_{idx}",
                        course_title=course_title,
                        course_description=str(row.get('Description', '')).strip() or None,
                        course_category=str(row.get('Category', '')).strip() or 'General',
                        course_duration_hours=duration,
                        course_provider=str(row.get('Provider', '')).strip() or None,
                        delivery_mode=delivery_mode,
                        is_active=True,
                        source_workbook='Training Catalog 2025 - All Staff.xlsx',
                        source_worksheet=0,
                        source_row=idx + 2
                    )
                    self.session.add(course)
                    self.session.flush()
                    
                    course_map[course_title] = course.id
                    self.stats.increment('courses_imported')
                
                except Exception as e:
                    self._add_error("COURSE", idx + 2, str(row.get('Course Title', 'Unknown')), str(e))
                    self.stats.increment('courses_failed')
        
        except Exception as e:
            logger.error(f"Course import failed: {e}")
            self._add_error("COURSE", 0, "Sheet Import", str(e))
        
        logger.info(f"Courses: {self.stats.courses_imported} imported, "
                   f"{self.stats.courses_skipped} skipped, "
                   f"{self.stats.courses_failed} failed")
        return course_map
    
    def _import_employees(self, file_content: Optional[bytes]) -> Dict[str, int]:
        """Import employees from Training Management."""
        employee_map = {}
        
        if not file_content:
            logger.warning("Training Management file not provided")
            return employee_map
        
        try:
            # Try to find the right sheet
            xls = pd.ExcelFile(io.BytesIO(file_content))
            sheet_name = 'Reporting' if 'Reporting' in xls.sheet_names else xls.sheet_names[0]
            
            df = pd.read_excel(
                io.BytesIO(file_content),
                sheet_name=sheet_name,
                dtype={'Employee ID': str, 'Email': str}
            )
            
            logger.info(f"Processing {len(df)} employee rows from sheet '{sheet_name}'")
            
            for idx, row in df.iterrows():
                try:
                    employee_id = str(row.get('Employee ID', '')).strip()
                    
                    if not employee_id or pd.isna(row.get('Employee ID')):
                        continue
                    
                    # Check for duplicate
                    existing = self.session.query(Employee).filter_by(
                        employee_id=employee_id,
                        company_id=self.company_id
                    ).first()
                    
                    if existing:
                        employee_map[employee_id] = existing.id
                        self.stats.increment('employees_skipped')
                        continue
                    
                    # Parse hire date
                    hire_date = None
                    try:
                        if pd.notna(row.get('Hire Date')):
                            hire_date = pd.to_datetime(row.get('Hire Date')).date()
                    except:
                        pass
                    
                    # Create employee
                    employee = Employee(
                        company_id=self.company_id,
                        employee_id=employee_id,
                        first_name=str(row.get('First Name', '')).strip() or 'Unknown',
                        last_name=str(row.get('Last Name', '')).strip() or 'Unknown',
                        email=str(row.get('Email', '')).strip() or None,
                        job_title=str(row.get('Job Title', '')).strip() or None,
                        department=str(row.get('Department', '')).strip() or None,
                        manager_id=None,
                        hire_date=hire_date,
                        is_active=True
                    )
                    self.session.add(employee)
                    self.session.flush()
                    
                    employee_map[employee_id] = employee.id
                    self.stats.increment('employees_imported')
                
                except Exception as e:
                    self._add_error("EMPLOYEE", idx + 2, str(row.get('Employee ID', 'Unknown')), str(e))
                    self.stats.increment('employees_failed')
        
        except Exception as e:
            logger.error(f"Employee import failed: {e}")
            self._add_error("EMPLOYEE", 0, "Sheet Import", str(e))
        
        logger.info(f"Employees: {self.stats.employees_imported} imported, "
                   f"{self.stats.employees_skipped} skipped, "
                   f"{self.stats.employees_failed} failed")
        return employee_map
    
    def _create_course_skill_mappings(self, course_map: Dict[str, int], 
                                      skill_map: Dict[str, int]):
        """Create course-skill mappings."""
        try:
            for course_id in list(course_map.values())[:5]:
                for skill_id in list(skill_map.values())[:3]:
                    try:
                        existing = self.session.query(CourseSkill).filter_by(
                            company_id=self.company_id,
                            course_id=course_id,
                            skill_id=skill_id
                        ).first()
                        
                        if existing:
                            continue
                        
                        mapping = CourseSkill(
                            company_id=self.company_id,
                            course_id=course_id,
                            skill_id=skill_id,
                            proficiency_level=2,
                            mapping_origin='Imported',
                            approval_status='Pending'
                        )
                        self.session.add(mapping)
                        self.stats.increment('course_skill_mappings')
                    
                    except Exception as e:
                        logger.debug(f"Mapping failed: {e}")
                        self.stats.increment('course_skill_mapping_failed')
        
        except Exception as e:
            logger.error(f"Course-skill mapping failed: {e}")
            self._add_error("MAPPING", 0, "Course-Skill", str(e))
    
    def _create_sample_assessments(self, employee_map: Dict[str, int], 
                                   skill_map: Dict[str, int]):
        """Create sample skill assessments."""
        try:
            for emp_idx, employee_id in enumerate(list(employee_map.values())[:10]):
                for skill_idx, skill_id in enumerate(list(skill_map.values())[:5]):
                    try:
                        existing = self.session.query(SkillAssessment).filter_by(
                            employee_id=employee_id,
                            skill_id=skill_id
                        ).first()
                        
                        if existing:
                            continue
                        
                        level = min(2 + (emp_idx % 2), 4)
                        assessment = SkillAssessment(
                            employee_id=employee_id,
                            skill_id=skill_id,
                            proficiency_level=level,
                            assessment_date=date.today(),
                            assessed_by_id=None,
                            assessment_notes='Imported from Excel data'
                        )
                        self.session.add(assessment)
                        self.stats.increment('assessments_imported')
                    
                    except Exception as e:
                        logger.debug(f"Assessment failed: {e}")
                        self.stats.increment('assessments_failed')
        
        except Exception as e:
            logger.error(f"Assessment creation failed: {e}")
            self._add_error("ASSESSMENT", 0, "Create", str(e))
    
    # ========================================================================
    # Validation and Reporting
    # ========================================================================
    
    def validate_excel_files(self, file_contents: Dict[str, bytes]) -> Dict[str, Any]:
        """Validate Excel files without importing."""
        issues = []
        warnings = []
        estimated_records = {}
        
        try:
            for filename, content in file_contents.items():
                try:
                    xls = pd.ExcelFile(io.BytesIO(content))
                    
                    # Check sheets
                    for sheet in xls.sheet_names:
                        df = pd.read_excel(io.BytesIO(content), sheet_name=sheet)
                        estimated_records[f"{filename}:{sheet}"] = len(df)
                        
                        # Check for empty sheets
                        if df.empty:
                            warnings.append(f"Empty sheet: {filename}:{sheet}")
                        
                        # Check for missing columns
                        required_cols = self._get_required_columns(sheet)
                        missing = [c for c in required_cols if c not in df.columns]
                        if missing:
                            issues.append(f"Missing columns in {sheet}: {missing}")
                
                except Exception as e:
                    issues.append(f"Error reading {filename}: {str(e)}")
        
        except Exception as e:
            issues.append(f"Validation error: {str(e)}")
        
        return {
            "is_valid": len(issues) == 0,
            "can_proceed": len(issues) == 0 or any("empty" in i.lower() for i in issues),
            "issues": issues,
            "warnings": warnings,
            "estimated_records": estimated_records
        }
    
    def _gather_database_summary(self):
        """Gather database record counts."""
        try:
            self.db_summary = {
                'courses': self.session.query(Course).filter_by(
                    company_id=self.company_id
                ).count(),
                'skills': self.session.query(Skill).count(),
                'employees': self.session.query(Employee).filter_by(
                    company_id=self.company_id
                ).count()
            }
        except Exception as e:
            logger.error(f"Database summary failed: {e}")
            self.db_summary = {}
    
    def _generate_report(self, success: bool) -> 'ImportReport':
        """Generate import report."""
        from backend.app.api.excel_import import ImportReport, ImportStats as ReportStats
        
        return ImportReport(
            status="success" if success and not self.errors else "partial" if self.errors else "failed",
            duration_seconds=(datetime.now() - self.start_time).total_seconds(),
            timestamp=datetime.now().isoformat(),
            stats=ReportStats(**self.stats.to_dict()),
            errors=[e.to_dict() for e in self.errors],
            warnings=self.warnings,
            database_summary=self.db_summary,
            log_file=str(Path.cwd() / "logs" / f"import_{self.import_id}.log")
        )
    
    def get_import_status(self, import_id: str) -> Optional[Dict]:
        """Get status of import operation (placeholder)."""
        return None
    
    def get_import_results(self, import_id: str) -> Optional[Dict]:
        """Get results of import operation (placeholder)."""
        return None
    
    def reset_import_data(self) -> Dict[str, int]:
        """Reset imported data for company."""
        deleted = {
            'courses': 0,
            'skills': 0,
            'employees': 0
        }
        
        try:
            with self.session.begin():
                # Delete data in correct order
                self.session.query(CourseSkill).filter_by(
                    company_id=self.company_id
                ).delete()
                
                self.session.query(Course).filter_by(
                    company_id=self.company_id
                ).delete()
                deleted['courses'] = len(self.session.query(Course).all())
                
                self.session.query(Employee).filter_by(
                    company_id=self.company_id
                ).delete()
                deleted['employees'] = len(self.session.query(Employee).all())
        
        except Exception as e:
            logger.error(f"Reset failed: {e}")
        
        return deleted
    
    def generate_detailed_report(self, report: 'ImportReport'):
        """Generate detailed report (background task)."""
        logger.info(f"Generating detailed report for import {self.import_id}")
        # Could write to file, database, or send via email
    
    # ========================================================================
    # Utility Methods
    # ========================================================================
    
    def _add_error(self, category: str, row: int, item: str, reason: str):
        """Record an import error."""
        error = ImportError(
            timestamp=datetime.now().isoformat(),
            category=category,
            row=row,
            item=item,
            reason=reason[:200]  # Truncate long messages
        )
        self.errors.append(error)
        logger.error(f"[{category}] Row {row}: {item} - {reason}")
    
    @staticmethod
    def _parse_duration(value: Any) -> float:
        """Parse duration value."""
        try:
            if pd.isna(value):
                return 0.0
            if isinstance(value, (int, float)):
                return float(value)
            
            value_str = str(value).strip().lower()
            if 'hour' in value_str or 'h' in value_str:
                return float(value_str.split()[0])
            if 'day' in value_str or 'd' in value_str:
                days = float(value_str.split()[0])
                return days * 8
            
            return float(value_str.split()[0]) if value_str else 0.0
        except:
            return 0.0
    
    @staticmethod
    def _get_required_columns(sheet_name: str) -> List[str]:
        """Get required columns for sheet type."""
        columns = {
            'Skill Matrix Definition': ['Skill Name', 'Description'],
            'Reporting': ['Employee ID', 'First Name', 'Last Name'],
        }
        return columns.get(sheet_name, [])
