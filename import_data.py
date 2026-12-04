#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Excel Data Import Script for Training Management System

Imports data from:
1. Training Catalog 2025 - All Staff.xlsx
2. Skill Matrix.xlsx
3. Training Management 2025 - Managers Only.xlsx

Into the PostgreSQL database.
"""

import os
import sys
import logging
import argparse
import decimal
import hashlib
from datetime import datetime, date
from decimal import Decimal
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from dotenv import load_dotenv

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent / "backend"))

from app.db.base import Base
from app.db.models import *
from app.db.database import SessionLocal, engine

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('import_data.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

class ExcelDataImporter:
    """Main class for importing Excel data into the database."""
    
    def __init__(self):
        self.session = SessionLocal()
        self.company_id = 1  # Assuming company_id = 1 for now
        self.stats = {
            'courses': 0,
            'skills': 0,
            'employees': 0,
            'assessments': 0,
            'course_skills': 0,
            'sessions': 0,
            'errors': 0
        }
        self.errors = []
        
    def log(self, level, msg):
        """Log message with consistent formatting."""
        logger.log(level, msg)
        
    def log_error(self, msg):
        """Log and track errors."""
        logger.error(msg)
        self.errors.append(msg)
        self.stats['errors'] += 1
        
    # ==================== PHASE 1: IMPORT COURSES ====================
    
    def import_courses(self, excel_file):
        """Import courses from Training Catalog Excel file."""
        self.log(logging.INFO, f"\n{'='*60}")
        self.log(logging.INFO, "PHASE 1: Importing Courses")
        self.log(logging.INFO, f"{'='*60}")
        
        try:
            df = pd.read_excel(excel_file, sheet_name='Catalog')
            self.log(logging.INFO, f"Found {len(df)} courses in Catalog sheet")
            existing_course_ids = {
                course_id for (course_id,) in self.session.query(Course.course_id).filter(
                    Course.company_id == self.company_id
                ).all()
            }
            
            for idx, row in df.iterrows():
                try:
                    course_name = str(row.get('Name', '')).strip()
                    if not course_name or course_name.lower() == 'nan':
                        continue
                    
                    if course_name in existing_course_ids:
                        self.log(logging.DEBUG, f"Course '{course_name}' already exists, skipping")
                        continue
                    
                    # Create new course
                    course = Course(
                        company_id=self.company_id,
                        course_id=course_name,
                        course_title=course_name,
                        course_description=str(row.get('Content', '')).strip()[:500],
                        course_provider=str(row.get('Provider', '')).strip(),
                        course_category=str(row.get('Category', '')).strip() or "General",
                        course_duration_hours=self._safe_float(row.get('Duration (hrs)', 0)),
                        delivery_mode="Online",  # Default
                        is_active=True,
                        source_key=f"catalog_{idx}",
                        source_workbook="Training Catalog 2025 - All Staff.xlsx",
                        source_worksheet="Catalog",
                        source_row=idx
                    )
                    
                    self.session.add(course)
                    existing_course_ids.add(course_name)
                    self.stats['courses'] += 1
                    
                except Exception as e:
                    self.log_error(f"Row {idx}: Error importing course: {str(e)}")
                    continue
            
            self.session.commit()
            self.log(logging.INFO, f"Successfully imported {self.stats['courses']} courses")
            
        except Exception as e:
            self.log_error(f"PHASE 1 FAILED: {str(e)}")
            self.session.rollback()
            raise
            
    # ==================== PHASE 2: IMPORT SKILLS ====================
    
    def import_skills(self, excel_file):
        """Import skills from Skill Matrix Excel file."""
        self.log(logging.INFO, f"\n{'='*60}")
        self.log(logging.INFO, "PHASE 2: Importing Skills")
        self.log(logging.INFO, f"{'='*60}")
        
        try:
            # Import from Help File sheet
            df = pd.read_excel(excel_file, sheet_name='Help File')
            self.log(logging.INFO, f"Found {len(df)} skill records in Help File sheet")
            
            imported_skills = set()
            
            for idx, row in df.iterrows():
                try:
                    skill_name = str(row.get('Skill', '')).strip()
                    if not skill_name or skill_name.lower() == 'nan' or skill_name in imported_skills:
                        continue
                    
                    # Check if skill already exists
                    existing = self.session.query(Skill).filter(
                        Skill.skill_name == skill_name
                    ).first()
                    
                    if existing:
                        self.log(logging.DEBUG, f"Skill '{skill_name}' already exists, skipping")
                        continue
                    
                    # Create new skill
                    skill = Skill(
                        skill_name=skill_name,
                        description=str(row.get('Definition', '')).strip()[:1000],
                        category="Technical",
                        proficiency_levels=["L0", "L1", "L2", "L3", "L4"]
                    )
                    
                    self.session.add(skill)
                    imported_skills.add(skill_name)
                    self.stats['skills'] += 1
                    
                except Exception as e:
                    self.log_error(f"Row {idx}: Error importing skill: {str(e)}")
                    continue
            
            # Also import soft skills from Skill Matrix Definition
            df_soft = pd.read_excel(excel_file, sheet_name='Soft Skills competences')
            self.log(logging.INFO, f"Found {len(df_soft)} soft skills in Soft Skills competences sheet")
            
            for idx, row in df_soft.iterrows():
                try:
                    skill_name = str(row.get('Competency Framework', '')).strip()
                    if not skill_name or skill_name.lower() == 'nan' or skill_name in imported_skills:
                        continue
                    
                    # Check if skill already exists
                    existing = self.session.query(Skill).filter(
                        Skill.skill_name == skill_name
                    ).first()
                    
                    if existing:
                        continue
                    
                    # Create new soft skill
                    skill = Skill(
                        skill_name=skill_name,
                        description=f"Competency: {skill_name}",
                        category="Soft Skills",
                        proficiency_levels=["L1", "L2", "L3", "L4"]
                    )
                    
                    self.session.add(skill)
                    imported_skills.add(skill_name)
                    self.stats['skills'] += 1
                    
                except Exception as e:
                    self.log_error(f"Row {idx}: Error importing soft skill: {str(e)}")
                    continue
            
            self.session.commit()
            self.log(logging.INFO, f"Successfully imported {self.stats['skills']} skills")
            
        except Exception as e:
            self.log_error(f"PHASE 2 FAILED: {str(e)}")
            self.session.rollback()
            raise
            
    # ==================== PHASE 3: IMPORT EMPLOYEES ====================
    
    def import_employees(self, excel_file):
        """Import employees from Training Management Excel file."""
        self.log(logging.INFO, f"\n{'='*60}")
        self.log(logging.INFO, "PHASE 3: Importing Employees")
        self.log(logging.INFO, f"{'='*60}")
        
        try:
            df = pd.read_excel(excel_file, sheet_name='Reporting')
            self.log(logging.INFO, f"Found {len(df)} employee records in Reporting sheet")
            
            for idx, row in df.iterrows():
                try:
                    employee_id = str(row.get('Column1', '')).strip() or str(row.get('HR Code', '')).strip()
                    if not employee_id or employee_id.lower() in ['nan', 'column1', 'hr code']:
                        continue
                    
                    full_name = str(row.get('Column2', '')).strip() or str(row.get('Name', '')).strip()
                    if not full_name or full_name.lower() == 'nan':
                        continue
                    
                    # Check if employee already exists
                    existing = self.session.query(Employee).filter(
                        Employee.company_id == self.company_id,
                        Employee.employee_id == employee_id
                    ).first()
                    
                    if existing:
                        self.log(logging.DEBUG, f"Employee '{full_name}' ({employee_id}) already exists, skipping")
                        continue
                    
                    manager_value = row.get('Column3', row.get('Manager'))
                    manager_name = (
                        str(manager_value).strip()
                        if pd.notna(manager_value) else None
                    )
                    if not manager_name or manager_name.lower() in ['column3', 'manager']:
                        manager_name = None
                    elif len(manager_name) > 150:
                        raise ValueError("Manager name exceeds 150 characters")
                    
                    # Create new employee
                    employee = Employee(
                        company_id=self.company_id,
                        employee_id=employee_id,
                        full_name=full_name,
                        email=self._placeholder_email(employee_id),
                        job_title="Employee",  # Default, can be enhanced
                        department="General",  # Default
                        reported_manager_name=manager_name,
                        employment_status="Active",
                        hire_date=date.today(),
                        job_level="Individual Contributor",
                        employment_type="Full-time"
                    )
                    
                    self.session.add(employee)
                    self.stats['employees'] += 1
                    
                except Exception as e:
                    self.log_error(f"Row {idx}: Error importing employee: {str(e)}")
                    continue
            
            self.session.commit()
            self.log(logging.INFO, f"Successfully imported {self.stats['employees']} employees")
            
        except Exception as e:
            self.log_error(f"PHASE 3 FAILED: {str(e)}")
            self.session.rollback()
            raise
            
    # ==================== PHASE 4: IMPORT ASSESSMENTS ====================
    
    def import_skill_assessments(self, excel_file):
        """Create sample skill assessments for employees."""
        self.log(logging.INFO, f"\n{'='*60}")
        self.log(logging.INFO, "PHASE 4: Creating Sample Skill Assessments")
        self.log(logging.INFO, f"{'='*60}")
        
        try:
            # Get all employees and skills
            employees = self.session.query(Employee).filter(
                Employee.company_id == self.company_id
            ).all()
            skills = self.session.query(Skill).all()
            
            self.log(logging.INFO, f"Found {len(employees)} employees and {len(skills)} skills")
            
            if not employees or not skills:
                self.log(logging.WARNING, "No employees or skills found, skipping assessments")
                return
            
            # Create sample assessments
            assessment_count = 0
            for idx, employee in enumerate(employees):
                try:
                    # Assign up to 3-5 random skills to each employee
                    import random
                    num_skills = random.randint(min(3, len(skills)), min(5, len(skills)))
                    assigned_skills = random.sample(skills, num_skills)
                    
                    for skill in assigned_skills:
                        # Check if assessment already exists
                        existing = self.session.query(SkillAssessment).filter(
                            SkillAssessment.employee_id == employee.id,
                            SkillAssessment.skill_id == skill.skill_id
                        ).first()
                        
                        if existing:
                            continue
                        
                        # Create assessment
                        assessment = SkillAssessment(
                            company_id=self.company_id,
                            employee_id=employee.id,
                            skill_id=skill.skill_id,
                            proficiency_level=random.choice([1, 2, 3]),
                            assessment_source="System Import",
                            assessment_date=date.today(),
                            assessed_by=None,
                            evidence_quality="Low",
                            evidence_status="Pending Review",
                            assessor_comments="Generated sample assessment; requires review."
                        )
                        
                        self.session.add(assessment)
                        assessment_count += 1
                        self.stats['assessments'] += 1
                        
                except Exception as e:
                    self.log_error(f"Employee {idx}: Error creating assessment: {str(e)}")
                    continue
            
            self.session.commit()
            self.log(logging.INFO, f"Created {self.stats['assessments']} sample skill assessments")
            
        except Exception as e:
            self.log_error(f"PHASE 4 FAILED: {str(e)}")
            self.session.rollback()
            raise
            
    # ==================== HELPER METHODS ====================

    @staticmethod
    def _placeholder_email(employee_id):
        digest = hashlib.sha256(employee_id.encode('utf-8')).hexdigest()
        return f"imported-{digest}@example.com"
    
    def _safe_float(self, val):
        """Safely convert value to float."""
        try:
            if val is None or (isinstance(val, float) and pd.isna(val)):
                return 0.0
            return float(val)
        except (ValueError, TypeError):
            return 0.0
            
    def _safe_decimal(self, val):
        """Safely convert value to Decimal."""
        try:
            if val is None or (isinstance(val, float) and pd.isna(val)):
                return Decimal('0.00')
            return Decimal(str(val))
        except (ValueError, TypeError, decimal.InvalidOperation):
            return Decimal('0.00')
            
    # ==================== MAIN IMPORT ORCHESTRATION ====================
    
    def run_import(self, training_catalog_file, skill_matrix_file, training_mgmt_file, sample_assessments=False):
        """Execute the complete import workflow."""
        try:
            self.log(logging.INFO, f"\n\n{'*'*70}")
            self.log(logging.INFO, f"{'*'*70}")
            self.log(logging.INFO, "STARTING EXCEL DATA IMPORT")
            self.log(logging.INFO, f"{'*'*70}")
            self.log(logging.INFO, f"{'*'*70}\n")
            
            self.log(logging.INFO, f"Database: {os.getenv('SQLALCHEMY_DATABASE_URL', 'Not configured')}")
            self.log(logging.INFO, f"Company ID: {self.company_id}")
            
            # Execute import phases
            self.import_courses(training_catalog_file)
            self.import_skills(skill_matrix_file)
            self.import_employees(training_mgmt_file)
            if sample_assessments:
                self.import_skill_assessments(skill_matrix_file)
            
            # Print summary
            self.log(logging.INFO, f"\n{'='*60}")
            self.log(logging.INFO, "IMPORT SUMMARY")
            self.log(logging.INFO, f"{'='*60}")
            self.log(logging.INFO, f"Courses imported:        {self.stats['courses']}")
            self.log(logging.INFO, f"Skills imported:         {self.stats['skills']}")
            self.log(logging.INFO, f"Employees imported:      {self.stats['employees']}")
            self.log(logging.INFO, f"Assessments created:     {self.stats['assessments']}")
            self.log(logging.INFO, f"Errors encountered:      {self.stats['errors']}")
            
            if self.errors:
                self.log(logging.WARNING, f"\n{'='*60}")
                self.log(logging.WARNING, "ERROR DETAILS:")
                self.log(logging.WARNING, f"{'='*60}")
                for error in self.errors[:20]:  # Show first 20 errors
                    self.log(logging.WARNING, f"  - {error}")
                if len(self.errors) > 20:
                    self.log(logging.WARNING, f"  ... and {len(self.errors) - 20} more errors")
            
            self.log(logging.INFO, f"\n{'='*60}")
            self.log(logging.INFO, "IMPORT COMPLETE")
            self.log(logging.INFO, f"{'='*60}\n")
            
            return True
            
        except Exception as e:
            self.log_error(f"IMPORT FAILED: {str(e)}")
            return False
            
        finally:
            self.session.close()


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Import Excel data into Training Management System"
    )
    parser.add_argument(
        '--training-catalog',
        default=r'C:\Users\ZAD MAHMOUD\Downloads\Training Catalog 2025 - All Staff.xlsx',
        help='Path to Training Catalog Excel file'
    )
    parser.add_argument(
        '--skill-matrix',
        default=r'C:\Users\ZAD MAHMOUD\Downloads\Skill Matrix.xlsx',
        help='Path to Skill Matrix Excel file'
    )
    parser.add_argument(
        '--training-mgmt',
        default=r'C:\Users\ZAD MAHMOUD\Downloads\Training Management 2025 - Managers Only.xlsx',
        help='Path to Training Management Excel file'
    )
    parser.add_argument(
        '--sample-assessments',
        action='store_true',
        help='Generate synthetic pending-review assessments (not real employee evaluations)'
    )
    
    args = parser.parse_args()
    
    # Verify files exist
    for file_path, name in [
        (args.training_catalog, "Training Catalog"),
        (args.skill_matrix, "Skill Matrix"),
        (args.training_mgmt, "Training Management")
    ]:
        if not os.path.exists(file_path):
            logger.error(f"{name} file not found: {file_path}")
            sys.exit(1)
    
    # Run import
    importer = ExcelDataImporter()
    success = importer.run_import(
        args.training_catalog,
        args.skill_matrix,
        args.training_mgmt,
        sample_assessments=args.sample_assessments
    )
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
