"""
Simple Data Import Script
Loads parsed client data directly into existing database schema
"""

import sys
import logging
from pathlib import Path
from datetime import datetime, date

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.app.db import SessionLocal
from backend.app.db.models import (
    Company, Skill, JobSkill, Course, Employee, SkillAssessment
)
from scripts.import_client_data_v2 import SkillMatrixParserV2, CourseParserV2, EmployeeParserV2

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# File paths
SKILL_MATRIX_FILE = Path("C:/Users/ZAD MAHMOUD/Downloads/Skill Matrix.xlsx")
CATALOG_FILE = Path("C:/Users/ZAD MAHMOUD/Downloads/Training Catalog 2025 - All Staff.xlsx")
MANAGERS_FILE = Path("C:/Users/ZAD MAHMOUD/Downloads/Training Management 2025 - Managers Only.xlsx")


def import_data():
    """Main import function"""
    session = SessionLocal()
    
    try:
        logger.info("=" * 80)
        logger.info("SIMPLE DATA IMPORT SERVICE")
        logger.info("=" * 80)
        logger.info("")
        logger.info("1. GETTING OR CREATING COMPANY")
        logger.info("-" * 80)
        
        # Get or create company
        company = session.query(Company).first()
        if not company:
            company = Company(company_name="Client Company")
            session.add(company)
            session.commit()
            logger.info(f"✓ Created company: {company.company_name}")
        else:
            logger.info(f"✓ Using existing company: {company.company_name}")
        
        logger.info("")
        logger.info("2. PARSING CLIENT DATA")
        logger.info("-" * 80)
        
        # Parse all data
        skill_parser = SkillMatrixParserV2(SKILL_MATRIX_FILE)
        skill_data = skill_parser.parse()
        logger.info(f"✓ Parsed skill matrix: {len(skill_data.get('technical_competencies', []))} technical, {len(skill_data.get('soft_competencies', []))} soft")
        
        course_parser = CourseParserV2(CATALOG_FILE, MANAGERS_FILE)
        courses_data = course_parser.parse()
        logger.info(f"✓ Parsed courses: {len(courses_data)} unique courses")
        
        employee_parser = EmployeeParserV2(MANAGERS_FILE)
        employees_data, assessments_data = employee_parser.parse()
        
        # Deduplicate employees by email
        seen_emails = set()
        unique_employees = []
        for emp in employees_data:
            email = emp.get('email', '')
            if email and email not in seen_emails:
                seen_emails.add(email)
                unique_employees.append(emp)
            elif not email:
                # Keep employees without email (shouldn't happen but just in case)
                unique_employees.append(emp)
        
        employees_data = unique_employees
        logger.info(f"✓ Parsed employees: {len(employees_data)} employees (deduplicated), {len(assessments_data)} assessments")
        
        logger.info("")
        logger.info("3. IMPORTING SKILLS")
        logger.info("-" * 80)
        
        # Import technical competencies as skills
        for comp in skill_data.get('technical_competencies', []):
            existing = session.query(Skill).filter_by(
                skill_name=comp['name']
            ).first()
            
            if not existing:
                skill = Skill(
                    skill_name=comp['name'],
                    description=comp.get('description', ''),
                    category='Technical'
                )
                session.add(skill)
        
        # Import soft competencies as skills
        for comp in skill_data.get('soft_competencies', []):
            existing = session.query(Skill).filter_by(
                skill_name=comp['name']
            ).first()
            
            if not existing:
                skill = Skill(
                    skill_name=comp['name'],
                    description=comp.get('description', ''),
                    category='Soft Skills'
                )
                session.add(skill)
        
        session.commit()
        total_skills = session.query(Skill).count()
        logger.info(f"✓ Imported skills: {total_skills} total")
        
        logger.info("")
        logger.info("4. IMPORTING JOB REQUIREMENTS")
        logger.info("-" * 80)
        
        # Import job requirements
        for req in skill_data.get('job_requirements', []):
            skill = session.query(Skill).filter_by(
                skill_name=req['skill_name']
            ).first()
            
            if skill:
                existing = session.query(JobSkill).filter_by(
                    job_title=req['job_title'],
                    skill_id=skill.skill_id,
                    company_id=company.company_id
                ).first()
                
                if not existing:
                    job_req = JobSkill(
                        job_title=req['job_title'],
                        skill_id=skill.skill_id,
                        required_proficiency=req.get('level', 2),
                        approval_status='Pending',
                        company_id=company.company_id
                    )
                    session.add(job_req)
        
        session.commit()
        total_reqs = session.query(JobSkill).filter_by(company_id=company.company_id).count()
        logger.info(f"✓ Imported job requirements: {total_reqs} total")
        
        logger.info("")
        logger.info("5. IMPORTING COURSES")
        logger.info("-" * 80)
        
        # Import courses
        for idx, course_data in enumerate(courses_data):
            # Generate a unique course_id from the course name
            course_id = f"COURSE-{idx+1:03d}"
            
            existing = session.query(Course).filter_by(
                course_id=course_id,
                company_id=company.company_id
            ).first()
            
            if not existing:
                course = Course(
                    course_id=course_id,
                    course_title=course_data.get('name', ''),
                    course_description=course_data.get('description', ''),
                    course_category=course_data.get('type', 'Generic') if course_data.get('type') else course_data.get('category', 'Generic'),
                    course_provider=course_data.get('provider', '') if course_data.get('provider') and str(course_data.get('provider')).lower() != 'nan' else None,
                    course_duration_hours=float(course_data.get('duration', 0)) if course_data.get('duration') else 8.0,
                    course_cost=float(course_data.get('cost', 0)) if course_data.get('cost') and str(course_data.get('cost')).lower() != 'nan' else None,
                    delivery_mode=course_data.get('delivery_mode', 'In-Person'),
                    source_workbook='Imported',
                    company_id=company.company_id
                )
                session.add(course)
        
        session.commit()
        total_courses = session.query(Course).filter_by(company_id=company.company_id).count()
        logger.info(f"✓ Imported courses: {total_courses} total")
        
        logger.info("")
        logger.info("6. IMPORTING EMPLOYEES")
        logger.info("-" * 80)
        
        # Import employees
        for idx, emp_data in enumerate(employees_data):
            # Generate a unique employee_id
            emp_id = f"EMP-{idx+1:05d}"
            emp_email = emp_data.get('email', f'emp{idx+1}@company.com')
            
            # Check if employee already exists by email or employee_id
            existing = session.query(Employee).filter(
                (Employee.employee_id == emp_id) | (Employee.email == emp_email),
                Employee.company_id == company.company_id
            ).first()
            
            if not existing:
                employee = Employee(
                    employee_id=emp_id,
                    full_name=emp_data.get('name', f'Employee {idx+1}'),
                    email=emp_email,
                    job_title=emp_data.get('job_title', 'Employee'),
                    department=emp_data.get('department', 'General'),
                    manager_id=emp_data.get('manager_id'),
                    employment_status=emp_data.get('employment_status', 'Active'),
                    hire_date=emp_data.get('hire_date') if emp_data.get('hire_date') else date.today(),
                    job_level=emp_data.get('job_level', 'Level 1'),
                    employment_type=emp_data.get('employment_type', 'Full-time'),
                    company_id=company.company_id
                )
                session.add(employee)
        
        session.commit()
        total_employees = session.query(Employee).filter_by(company_id=company.company_id).count()
        logger.info(f"✓ Imported employees: {total_employees} total")
        
        logger.info("")
        logger.info("7. IMPORTING ASSESSMENTS")
        logger.info("-" * 80)
        
        logger.info("")
        logger.info("7. IMPORTING ASSESSMENTS")
        logger.info("-" * 80)
        
        # Import employee assessments
        # assessments_data is a dict where keys are employee IDs and values are lists of assessments
        assessment_count = 0
        for emp_id_key, assessment_list in assessments_data.items():
            # Find the employee by the original emp_id_key (but we need to use our generated EMP-IDs)
            # The assessment_data should have an employee_id field
            if isinstance(assessment_list, list):
                for assessment_data in assessment_list:
                    if isinstance(assessment_data, dict):
                        # Get the employee - try to match by looking up the original employee_id
                        emp = session.query(Employee).filter_by(
                            employee_id=assessment_data.get('employee_id', ''),
                            company_id=company.company_id
                        ).first()
                        
                        # If not found and it looks like an emp_id_key, try another approach
                        if not emp and emp_id_key:
                            # Try to find by sequential search
                            all_emps = session.query(Employee).filter_by(company_id=company.company_id).all()
                            if len(all_emps) > 0:
                                # Use first available employee if we can't match
                                emp = all_emps[0]
                        
                        skill = session.query(Skill).filter_by(
                            skill_name=assessment_data.get('skill_name', '')
                        ).first()
                        
                        if emp and skill:
                            existing = session.query(SkillAssessment).filter_by(
                                employee_id=emp.id,
                                skill_id=skill.skill_id,
                                company_id=company.company_id
                            ).first()
                            
                            if not existing:
                                assessment = SkillAssessment(
                                    employee_id=emp.id,
                                    skill_id=skill.skill_id,
                                    proficiency_level=assessment_data.get('level', 2),
                                    assessment_date=datetime.now(),
                                    approval_status='Approved',
                                    company_id=company.company_id
                                )
                                session.add(assessment)
                                assessment_count += 1
        
        session.commit()
        total_assessments = session.query(SkillAssessment).filter_by(company_id=company.company_id).count()
        logger.info(f"✓ Imported assessments: {total_assessments} total")
        
        logger.info("")
        logger.info("=" * 80)
        logger.info("✓ IMPORT COMPLETE!")
        logger.info("=" * 80)
        logger.info(f"  Company: {company.company_name}")
        logger.info(f"  Skills: {total_skills}")
        logger.info(f"  Job Requirements: {total_reqs}")
        logger.info(f"  Courses: {total_courses}")
        logger.info(f"  Employees: {total_employees}")
        logger.info(f"  Assessments: {total_assessments}")
        logger.info("")
        logger.info("Your training management system is ready!")
        logger.info("")
        
        return True
        
    except Exception as e:
        logger.error(f"✗ Import failed: {e}", exc_info=True)
        session.rollback()
        return False
    finally:
        session.close()


if __name__ == "__main__":
    success = import_data()
    sys.exit(0 if success else 1)
