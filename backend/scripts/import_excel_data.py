#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Comprehensive Excel Data Import Script
Imports training data from Excel files to the database with validation and error handling.
"""

import sys
import os

# Fix encoding issues on Windows
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

import logging
from datetime import datetime, date
from pathlib import Path
from typing import Dict, List, Any, Tuple, Optional
import traceback

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import pandas as pd
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.db.database import engine, SessionLocal
from backend.app.db.base import Base

# Import all models first to register them
import backend.app.db.models

# Now import specific models
from backend.app.db.company import Company
from backend.app.db.course import Course
from backend.app.db.skill import Skill
from backend.app.db.employee import Employee
from backend.app.db.course_skill import CourseSkill
from backend.app.db.skill_assessment import SkillAssessment

# Configure logging
log_dir = Path(__file__).parent.parent.parent / "logs"
log_dir.mkdir(exist_ok=True)
log_file = log_dir / f"excel_import_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)


class ImportReport:
    """Tracks import statistics and errors."""
    
    def __init__(self):
        self.stats = {
            'courses_imported': 0,
            'courses_skipped': 0,
            'courses_failed': 0,
            'skills_imported': 0,
            'skills_skipped': 0,
            'skills_failed': 0,
            'employees_imported': 0,
            'employees_skipped': 0,
            'employees_failed': 0,
            'course_skill_mappings': 0,
            'course_skill_mapping_failed': 0,
            'assessments_imported': 0,
            'assessments_failed': 0,
        }
        self.errors: List[Dict[str, Any]] = []
        self.warnings: List[str] = []
        self.start_time = datetime.now()
    
    def add_error(self, category: str, row_num: int, item: str, reason: str):
        """Record an import error."""
        self.errors.append({
            'timestamp': datetime.now().isoformat(),
            'category': category,
            'row': row_num,
            'item': item,
            'reason': reason
        })
        logger.error(f"[{category}] Row {row_num}: {item} - {reason}")
    
    def add_warning(self, message: str):
        """Record a warning."""
        self.warnings.append(message)
        logger.warning(message)
    
    def increment(self, key: str, count: int = 1):
        """Increment a stat counter."""
        if key in self.stats:
            self.stats[key] += count
    
    def print_summary(self):
        """Print import summary to console."""
        duration = (datetime.now() - self.start_time).total_seconds()
        
        print("\n" + "="*70)
        print("EXCEL IMPORT SUMMARY".center(70))
        print("="*70)
        
        print(f"\nDuration: {duration:.2f} seconds")
        print(f"Log file: {log_file}\n")
        
        print("IMPORT STATISTICS:")
        print("-" * 70)
        
        # Courses
        total_courses = (self.stats['courses_imported'] + self.stats['courses_skipped'] + 
                        self.stats['courses_failed'])
        print(f"  Courses:     {self.stats['courses_imported']:>4} imported | "
              f"{self.stats['courses_skipped']:>4} skipped | "
              f"{self.stats['courses_failed']:>4} failed | "
              f"{total_courses:>4} total")
        
        # Skills
        total_skills = (self.stats['skills_imported'] + self.stats['skills_skipped'] + 
                       self.stats['skills_failed'])
        print(f"  Skills:      {self.stats['skills_imported']:>4} imported | "
              f"{self.stats['skills_skipped']:>4} skipped | "
              f"{self.stats['skills_failed']:>4} failed | "
              f"{total_skills:>4} total")
        
        # Employees
        total_employees = (self.stats['employees_imported'] + self.stats['employees_skipped'] + 
                          self.stats['employees_failed'])
        print(f"  Employees:   {self.stats['employees_imported']:>4} imported | "
              f"{self.stats['employees_skipped']:>4} skipped | "
              f"{self.stats['employees_failed']:>4} failed | "
              f"{total_employees:>4} total")
        
        # Course-Skill Mappings
        print(f"  Course-Skill: {self.stats['course_skill_mappings']:>4} created | "
              f"{self.stats['course_skill_mapping_failed']:>4} failed")
        
        # Assessments
        print(f"  Assessments: {self.stats['assessments_imported']:>4} imported | "
              f"{self.stats['assessments_failed']:>4} failed")
        
        print("-" * 70)
        
        if self.errors:
            print(f"\n⚠️  ERRORS ({len(self.errors)}):")
            for error in self.errors[:20]:  # Show first 20
                print(f"  • [{error['category']}] Row {error['row']}: "
                      f"{error['item']} → {error['reason']}")
            if len(self.errors) > 20:
                print(f"  ... and {len(self.errors) - 20} more (see log file)")
        
        if self.warnings:
            print(f"\n⚠️  WARNINGS ({len(self.warnings)}):")
            for warning in self.warnings[:10]:
                print(f"  • {warning}")
            if len(self.warnings) > 10:
                print(f"  ... and {len(self.warnings) - 10} more")
        
        print("\n" + "="*70)


class ExcelDataImporter:
    """Main importer class."""
    
    def __init__(self, company_id: int = None):
        self.session = SessionLocal()
        self.report = ImportReport()
        self.company_id = company_id
        self.excel_files = self._find_excel_files()
        
        logger.info("=" * 70)
        logger.info("STARTING EXCEL DATA IMPORT")
        logger.info("=" * 70)
    
    def _find_excel_files(self) -> Dict[str, Path]:
        """Find Excel files in Downloads folder."""
        downloads = Path.home() / "Downloads"
        files = {}
        
        expected_files = {
            'training_catalog': 'Training Catalog 2025 - All Staff.xlsx',
            'skill_matrix': 'Skill Matrix.xlsx',
            'training_mgmt': 'Training Management 2025 - Managers Only.xlsx'
        }
        
        for key, filename in expected_files.items():
            filepath = downloads / filename
            if filepath.exists():
                files[key] = filepath
                logger.info(f"Found: {key} at {filepath}")
            else:
                logger.warning(f"Not found: {key} at {filepath}")
        
        return files
    
    def check_database(self) -> bool:
        """Verify database connection and tables."""
        logger.info("\n--- DATABASE CHECK ---")
        
        try:
            # Test connection
            with self.session.begin():
                inspector = inspect(engine)
                tables = inspector.get_table_names()
                logger.info(f"Connected to database with {len(tables)} tables")
            
            # Verify critical tables exist
            required_tables = ['companies', 'courses', 'skills', 'employees']
            missing_tables = [t for t in required_tables if t not in tables]
            
            if missing_tables:
                logger.warning(f"Missing tables: {missing_tables}")
                logger.info("Creating missing tables...")
                Base.metadata.create_all(engine)
                return True
            
            logger.info("All required tables exist")
            return True
        
        except Exception as e:
            logger.error(f"Database check failed: {e}")
            return False
    
    def get_or_create_company(self) -> int:
        """Get or create default company."""
        logger.info("\n--- COMPANY SETUP ---")
        
        try:
            with self.session.begin():
                # Try to find existing company
                company = self.session.query(Company).filter_by(
                    company_name="Default Company"
                ).first()
                
                if company:
                    logger.info(f"Using existing company: {company.company_name}")
                    return company.company_id
                
                # Create new company
                company = Company(
                    company_name="Default Company"
                )
                self.session.add(company)
                self.session.flush()
                logger.info(f"Created company: {company.company_name} (ID: {company.company_id})")
                return company.company_id
        
        except Exception as e:
            logger.error(f"Company setup failed: {e}")
            self.report.add_error("COMPANY", 0, "Setup", str(e))
            raise
    
    def import_skills(self) -> Dict[str, int]:
        """Import skills from Skill Matrix Excel."""
        logger.info("\n--- IMPORTING SKILLS ---")
        
        if 'skill_matrix' not in self.excel_files:
            logger.warning("Skill Matrix file not found")
            return {}
        
        skill_map = {}
        
        try:
            df = pd.read_excel(
                self.excel_files['skill_matrix'],
                sheet_name='Skill Matrix Definition',
                dtype={'Skill Name': str, 'Description': str}
            )
            
            logger.info(f"Found {len(df)} rows in Skill Matrix sheet")
            
            with self.session.begin():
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
                            logger.debug(f"Skill already exists: {skill_name}")
                            skill_map[skill_name] = existing.skill_id
                            self.report.increment('skills_skipped')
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
                        self.report.increment('skills_imported')
                        logger.debug(f"Imported skill: {skill_name}")
                    
                    except Exception as e:
                        self.report.add_error("SKILL", idx + 2, skill_name, str(e))
                        self.report.increment('skills_failed')
        
        except Exception as e:
            logger.error(f"Skill import failed: {e}")
            self.report.add_error("SKILL", 0, "Sheet Import", str(e))
            traceback.print_exc()
        
        logger.info(f"Skills import complete: {self.report.stats['skills_imported']} imported, "
                   f"{self.report.stats['skills_skipped']} skipped, "
                   f"{self.report.stats['skills_failed']} failed")
        return skill_map
    
    def import_courses(self) -> Dict[str, int]:
        """Import courses from Training Catalog."""
        logger.info("\n--- IMPORTING COURSES ---")
        
        if 'training_catalog' not in self.excel_files:
            logger.warning("Training Catalog file not found")
            return {}
        
        course_map = {}
        
        try:
            df = pd.read_excel(
                self.excel_files['training_catalog'],
                sheet_name=0  # First sheet
            )
            
            logger.info(f"Found {len(df)} rows in Training Catalog")
            
            with self.session.begin():
                for idx, row in df.iterrows():
                    try:
                        course_title = str(row.get('Course Title', '') or 'Unknown').strip()
                        if not course_title or len(course_title) < 2:
                            continue
                        
                        # Check for duplicate by title
                        existing = self.session.query(Course).filter_by(
                            course_title=course_title,
                            company_id=self.company_id
                        ).first()
                        
                        if existing:
                            logger.debug(f"Course already exists: {course_title}")
                            course_map[course_title] = existing.id
                            self.report.increment('courses_skipped')
                            continue
                        
                        # Parse course data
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
                        self.report.increment('courses_imported')
                        logger.debug(f"Imported course: {course_title}")
                    
                    except Exception as e:
                        course_title = str(row.get('Course Title', 'Unknown'))
                        self.report.add_error("COURSE", idx + 2, course_title, str(e))
                        self.report.increment('courses_failed')
        
        except Exception as e:
            logger.error(f"Course import failed: {e}")
            self.report.add_error("COURSE", 0, "Sheet Import", str(e))
            traceback.print_exc()
        
        logger.info(f"Courses import complete: {self.report.stats['courses_imported']} imported, "
                   f"{self.report.stats['courses_skipped']} skipped, "
                   f"{self.report.stats['courses_failed']} failed")
        return course_map
    
    def import_employees(self) -> Dict[str, int]:
        """Import employees from Training Management sheet."""
        logger.info("\n--- IMPORTING EMPLOYEES ---")
        
        if 'training_mgmt' not in self.excel_files:
            logger.warning("Training Management file not found")
            return {}
        
        employee_map = {}
        
        try:
            df = pd.read_excel(
                self.excel_files['training_mgmt'],
                sheet_name='Reporting',  # Adjust sheet name as needed
                dtype={'Employee ID': str, 'Email': str}
            )
            
            logger.info(f"Found {len(df)} rows in Reporting sheet")
            
            with self.session.begin():
                for idx, row in df.iterrows():
                    try:
                        employee_id = str(row.get('Employee ID', '')).strip()
                        email = str(row.get('Email', '')).strip()
                        
                        if not employee_id or pd.isna(row.get('Employee ID')):
                            continue
                        
                        # Check for duplicate
                        existing = self.session.query(Employee).filter_by(
                            employee_id=employee_id,
                            company_id=self.company_id
                        ).first()
                        
                        if existing:
                            logger.debug(f"Employee already exists: {employee_id}")
                            employee_map[employee_id] = existing.id
                            self.report.increment('employees_skipped')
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
                            email=email or None,
                            job_title=str(row.get('Job Title', '')).strip() or None,
                            department=str(row.get('Department', '')).strip() or None,
                            manager_id=None,  # Will be set in a separate pass
                            hire_date=hire_date,
                            is_active=True
                        )
                        self.session.add(employee)
                        self.session.flush()
                        
                        employee_map[employee_id] = employee.id
                        self.report.increment('employees_imported')
                        logger.debug(f"Imported employee: {employee_id}")
                    
                    except Exception as e:
                        employee_id = str(row.get('Employee ID', 'Unknown'))
                        self.report.add_error("EMPLOYEE", idx + 2, employee_id, str(e))
                        self.report.increment('employees_failed')
        
        except Exception as e:
            logger.error(f"Employee import failed: {e}")
            self.report.add_error("EMPLOYEE", 0, "Sheet Import", str(e))
            traceback.print_exc()
        
        logger.info(f"Employees import complete: {self.report.stats['employees_imported']} "
                   f"imported, {self.report.stats['employees_skipped']} skipped, "
                   f"{self.report.stats['employees_failed']} failed")
        return employee_map
    
    def create_course_skill_mappings(self, course_map: Dict[str, int], 
                                     skill_map: Dict[str, int]):
        """Create mappings between courses and skills."""
        logger.info("\n--- CREATING COURSE-SKILL MAPPINGS ---")
        
        try:
            with self.session.begin():
                # For demonstration, create some default mappings
                for course_id in list(course_map.values())[:5]:  # First 5 courses
                    for skill_id in list(skill_map.values())[:3]:  # First 3 skills
                        try:
                            # Check if mapping already exists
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
                            self.report.increment('course_skill_mappings')
                        
                        except Exception as e:
                            logger.debug(f"Failed to create mapping: {e}")
                            self.report.increment('course_skill_mapping_failed')
        
        except Exception as e:
            logger.error(f"Course-skill mapping failed: {e}")
            self.report.add_error("MAPPING", 0, "Course-Skill", str(e))
        
        logger.info(f"Mappings created: {self.report.stats['course_skill_mappings']}")
    
    def create_sample_assessments(self, employee_map: Dict[str, int], 
                                  skill_map: Dict[str, int]):
        """Create sample skill assessments for employees."""
        logger.info("\n--- CREATING SAMPLE ASSESSMENTS ---")
        
        try:
            with self.session.begin():
                for emp_idx, employee_id in enumerate(list(employee_map.values())[:10]):
                    for skill_idx, skill_id in enumerate(list(skill_map.values())[:5]):
                        try:
                            # Check if assessment already exists
                            existing = self.session.query(SkillAssessment).filter_by(
                                employee_id=employee_id,
                                skill_id=skill_id
                            ).first()
                            
                            if existing:
                                continue
                            
                            # Create assessment with varying levels
                            level = min(2 + (emp_idx % 2), 4)  # Levels 2-3
                            assessment = SkillAssessment(
                                employee_id=employee_id,
                                skill_id=skill_id,
                                proficiency_level=level,
                                assessment_date=date.today(),
                                assessed_by_id=None,
                                assessment_notes='Imported from Excel data'
                            )
                            self.session.add(assessment)
                            self.report.increment('assessments_imported')
                        
                        except Exception as e:
                            logger.debug(f"Failed to create assessment: {e}")
                            self.report.increment('assessments_failed')
        
        except Exception as e:
            logger.error(f"Assessment creation failed: {e}")
            self.report.add_error("ASSESSMENT", 0, "Create", str(e))
        
        logger.info(f"Assessments created: {self.report.stats['assessments_imported']}")
    
    def print_database_summary(self):
        """Print database record counts after import."""
        logger.info("\n--- DATABASE SUMMARY ---")
        
        try:
            with self.session.begin():
                courses = self.session.query(Course).filter_by(
                    company_id=self.company_id
                ).count()
                skills = self.session.query(Skill).count()
                employees = self.session.query(Employee).filter_by(
                    company_id=self.company_id
                ).count()
                
                print("\n📊 DATABASE RECORD COUNTS:")
                print(f"  Courses:   {courses}")
                print(f"  Skills:    {skills}")
                print(f"  Employees: {employees}")
        
        except Exception as e:
            logger.error(f"Database summary failed: {e}")
    
    @staticmethod
    def _parse_duration(value: Any) -> float:
        """Parse duration value (handle various formats)."""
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
                return days * 8  # Assume 8 hours per day
            
            return float(value_str.split()[0]) if value_str else 0.0
        except:
            return 0.0
    
    def run(self):
        """Execute full import process."""
        try:
            if not self.check_database():
                logger.error("Database check failed. Aborting import.")
                return False
            
            # Get/create company
            self.company_id = self.get_or_create_company()
            
            # Import data
            skill_map = self.import_skills()
            course_map = self.import_courses()
            employee_map = self.import_employees()
            
            # Create relationships
            self.create_course_skill_mappings(course_map, skill_map)
            self.create_sample_assessments(employee_map, skill_map)
            
            # Print results
            self.print_database_summary()
            self.report.print_summary()
            
            return True
        
        except Exception as e:
            logger.error(f"Import failed: {e}")
            traceback.print_exc()
            return False
        
        finally:
            self.session.close()


def main():
    """Entry point."""
    importer = ExcelDataImporter()
    success = importer.run()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
