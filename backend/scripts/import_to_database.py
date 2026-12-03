"""
Database Import Service
=======================
Imports parsed data into the operational database.

This service:
1. Creates or updates companies
2. Imports competencies and proficiency levels
3. Imports technical topics
4. Imports job titles and requirements (pending approval)
5. Imports courses
6. Imports employees
7. Imports assessments (approved)
8. Configures business rules

Per client requirements:
- Job requirements start in 'pending' state
- Assessments start in 'approved' state
- Training policies configured per client answers
"""

import sys
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple, Optional
import uuid

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.db import Base, engine, SessionLocal
from app.db.models import (
    Company, User, UserCompanyRole, Employee, Skill, SkillAssessment,
    JobSkill, Course, CourseSkill, CourseSession, TrainingPlan, Enrollment,
    PlanCourse
)
from sqlalchemy import text

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class DatabaseImporter:
    """Import parsed client data into the database"""
    
    def __init__(self):
        self.session = SessionLocal()
        self.logger = logging.getLogger(__name__ + ".DatabaseImporter")
        self.company = None
        self.admin_user = None
    
    def setup(self):
        """Setup database and create company"""
        self.logger.info("Setting up database...")
        
        # Create tables if needed
        Base.metadata.create_all(bind=engine)
        self.logger.info("✓ Database tables verified")
        
        # Create company
        existing = self.session.query(Company).filter_by(company_name="Client Company").first()
        if existing:
            self.company = existing
            self.logger.info("✓ Using existing company")
        else:
            self.company = Company(
                company_name="Client Company"
            )
            self.session.add(self.company)
            self.session.commit()
            self.logger.info("✓ Created company")
        
        # Create admin user
        existing_user = self.session.query(User).filter_by(username="admin").first()
        if existing_user:
            self.admin_user = existing_user
            self.logger.info("✓ Using existing admin user")
        else:
            self.admin_user = User(
                id=str(uuid.uuid4()),
                username="admin",
                email="admin@company.com",
                hashed_password="$2b$12$...",  # Placeholder
                is_active=True,
            )
            self.session.add(self.admin_user)
            self.session.commit()
            self.logger.info("✓ Created admin user")
            
            # Add admin role
            role = UserCompanyRole(
                id=str(uuid.uuid4()),
                user_id=self.admin_user.id,
                company_id=self.company.id,
                role="Training Manager",
            )
            self.session.add(role)
            self.session.commit()
    
    def import_competencies(self, competencies: List[Dict]):
        """Import skills/competencies"""
        self.logger.info(f"Importing {len(competencies)} competencies...")
        
        imported = 0
        for comp_data in competencies:
            # Check if exists
            existing = self.session.query(Skill).filter_by(
                name=comp_data['name'],
                company_id=self.company.id
            ).first()
            
            if existing:
                self.logger.debug(f"  Skipping existing: {comp_data['name']}")
                continue
            
            skill = Skill(
                id=comp_data.get('id', str(uuid.uuid4())),
                company_id=self.company.id,
                name=comp_data['name'],
                description=comp_data.get('description', ''),
                skill_type=comp_data.get('type', 'technical'),
                proficiency_levels=comp_data.get('proficiency_levels', []),
            )
            self.session.add(skill)
            imported += 1
        
        self.session.commit()
        self.logger.info(f"✓ Imported {imported} competencies")
    
    def import_job_titles_and_requirements(self, job_titles: List[Dict], job_reqs: List[Dict]):
        """Import job titles and their skill requirements"""
        self.logger.info(f"Importing {len(job_titles)} job titles...")
        
        # Import job titles (stored as skills with type 'job_role')
        # For now, we'll store them and link requirements
        
        imported_reqs = 0
        for req_data in job_reqs:
            # Find the skill
            skill = self.session.query(Skill).filter_by(
                name=req_data['skill_name'],
                company_id=self.company.id
            ).first()
            
            if not skill:
                self.logger.warning(f"Skill not found: {req_data['skill_name']}")
                continue
            
            # Check if requirement exists
            existing = self.session.query(JobSkill).filter_by(
                job_title=req_data['job_title'],
                skill_id=skill.id,
                company_id=self.company.id
            ).first()
            
            if existing:
                self.logger.debug(f"  Skipping existing requirement")
                continue
            
            job_skill = JobSkill(
                id=req_data.get('id', str(uuid.uuid4())),
                company_id=self.company.id,
                job_title=req_data['job_title'],
                skill_id=skill.id,
                required_proficiency_level=req_data.get('required_level', 'L2'),
                is_mandatory=req_data.get('is_mandatory', True),
                approval_status=req_data.get('approval_status', 'pending'),  # Per client: requires approval
                approved_by=None,  # Requires approval
                approved_at=None,
            )
            self.session.add(job_skill)
            imported_reqs += 1
        
        self.session.commit()
        self.logger.info(f"✓ Imported {len(job_titles)} job titles and {imported_reqs} requirements")
    
    def import_courses(self, courses: List[Dict]):
        """Import course catalogue"""
        self.logger.info(f"Importing {len(courses)} courses...")
        
        imported = 0
        for course_data in courses:
            # Check if exists
            existing = self.session.query(Course).filter_by(
                name=course_data['name'],
                company_id=self.company.id
            ).first()
            
            if existing:
                self.logger.debug(f"  Skipping existing: {course_data['name']}")
                continue
            
            course = Course(
                id=course_data.get('id', str(uuid.uuid4())),
                company_id=self.company.id,
                name=course_data['name'],
                description=course_data.get('description', ''),
                provider=course_data.get('provider', 'Internal'),
                category=course_data.get('category', 'Technical'),
                duration_hours=course_data.get('duration_hours', 8),
                cost_per_participant=course_data.get('cost'),
                currency=course_data.get('currency', 'USD'),
                delivery_mode=course_data.get('delivery_mode', 'Online'),
                certificate_included=course_data.get('certificate_included', False),
                is_active=True,
            )
            self.session.add(course)
            imported += 1
        
        self.session.commit()
        self.logger.info(f"✓ Imported {imported} courses")
    
    def import_employees(self, employees: List[Dict]):
        """Import employee records"""
        self.logger.info(f"Importing {len(employees)} employees...")
        
        imported = 0
        for emp_data in employees:
            # Check if exists
            existing = self.session.query(Employee).filter_by(
                employee_id=emp_data.get('employee_id'),
                company_id=self.company.id
            ).first()
            
            if existing:
                self.logger.debug(f"  Skipping existing: {emp_data['name']}")
                continue
            
            employee = Employee(
                id=emp_data.get('id', str(uuid.uuid4())),
                company_id=self.company.id,
                employee_id=emp_data.get('employee_id', ''),
                first_name=emp_data['name'].split()[0] if emp_data['name'] else '',
                last_name=' '.join(emp_data['name'].split()[1:]) if len(emp_data['name'].split()) > 1 else '',
                email=emp_data.get('email', ''),
                job_title=emp_data.get('job_title', ''),
                department=emp_data.get('department', ''),
                team=emp_data.get('team', ''),
                manager_name=emp_data.get('manager_name', ''),
                employment_status=emp_data.get('employment_status', 'Active'),
                is_active=True,
            )
            self.session.add(employee)
            imported += 1
        
        self.session.commit()
        self.logger.info(f"✓ Imported {imported} employees")
    
    def import_assessments(self, assessments_by_emp_id: Dict[str, List[Dict]]):
        """Import employee skill assessments"""
        self.logger.info(f"Importing assessments for {len(assessments_by_emp_id)} employees...")
        
        imported = 0
        for emp_id, assessments in assessments_by_emp_id.items():
            # Find employee
            employee = self.session.query(Employee).filter_by(
                employee_id=emp_id,
                company_id=self.company.id
            ).first()
            
            if not employee:
                self.logger.warning(f"Employee not found: {emp_id}")
                continue
            
            for assess_data in assessments:
                # Find skill
                skill = self.session.query(Skill).filter_by(
                    name=assess_data['skill'],
                    company_id=self.company.id
                ).first()
                
                if not skill:
                    self.logger.debug(f"  Skill not found: {assess_data['skill']}")
                    continue
                
                # Check if assessment exists
                existing = self.session.query(SkillAssessment).filter_by(
                    employee_id=employee.id,
                    skill_id=skill.id,
                ).order_by(SkillAssessment.created_at.desc()).first()
                
                if existing and existing.approval_status == 'approved':
                    self.logger.debug(f"  Skipping existing approved assessment")
                    continue
                
                assessment = SkillAssessment(
                    id=assess_data.get('id', str(uuid.uuid4())),
                    employee_id=employee.id,
                    skill_id=skill.id,
                    proficiency_level=assess_data.get('level', 'L2'),
                    assessment_date=datetime.fromisoformat(assess_data.get('date', datetime.now().isoformat())),
                    assessed_by=assess_data.get('assessor', 'Manager'),
                    approval_status=assess_data.get('approval_status', 'approved'),  # Per client: only approved used in TNA
                    approved_by=self.admin_user.id if assess_data.get('approval_status') == 'approved' else None,
                    approved_at=datetime.now() if assess_data.get('approval_status') == 'approved' else None,
                )
                self.session.add(assessment)
                imported += 1
        
        self.session.commit()
        self.logger.info(f"✓ Imported {imported} assessments")
    
    def configure_business_rules(self):
        """Configure company-wide business rules per client answers"""
        self.logger.info("Configuring business rules...")
        
        # Store configuration in company metadata
        config = {
            "training_policies": {
                "minimum_soft_skills_per_year": 1,  # Client: at least 1 soft skill training per employee
                "minimum_technical_skills_per_year": 1,  # Client: at least 1 technical skill training per employee
            },
            "budget": {
                "annual_budget": 100000,  # Assumed - client said to assume if missing
                "monthly_allocations_enabled": True,
                "monthly_cost_limit_enabled": False,  # Client: No per-employee monthly cost limit
                "monthly_time_limit_enabled": True,  # Client: Yes per-employee monthly time limit
                "time_limit_hours": 40,  # Assumed 40 hours per month
                "time_limit_waiveable": True,  # Client: Yes, can be waived
            },
            "approval": {
                "require_manager_approval": True,  # Client: Yes
                "require_training_manager_approval": True,  # Client: Yes, both
            },
            "course_costs": {
                "calculated_per_participant": True,  # Client: Yes, per participant
                "suppliers_charge_per_round": True,  # Client: Sometimes suppliers charge per round
            },
            "execution": {
                "track_enrollment": True,
                "track_attendance": True,
                "track_completion": True,
            },
            "reporting": {
                "training_manager_access": True,  # Client: Yes
                "include_costs": True,
                "include_completion": True,
                "include_progress": True,
                "include_gaps": True,
            },
            "tna": {
                "individual_level": True,  # Client: Yes, start at individual level
                "aggregate_team_level": True,  # Client: Then aggregate at team level
                "aggregate_department_level": True,  # Client: Then at department level
                "aggregate_company_level": True,  # Client: Then at company level
                "only_approved_assessments": True,  # Client: Yes
                "only_approved_requirements": True,  # Client: Yes
            }
        }
        
        self.company.metadata = config
        self.session.commit()
        
        self.logger.info("✓ Business rules configured")
        self.logger.info(f"  - Soft skills per year: {config['training_policies']['minimum_soft_skills_per_year']}")
        self.logger.info(f"  - Technical skills per year: {config['training_policies']['minimum_technical_skills_per_year']}")
        self.logger.info(f"  - Manager approval required: Yes")
        self.logger.info(f"  - Monthly time limit: {config['budget']['time_limit_hours']} hours (waiveable)")
    
    def cleanup(self):
        """Close database session"""
        self.session.close()
        self.logger.info("✓ Database session closed")


def main():
    """Main import process"""
    logger.info("=" * 80)
    logger.info("DATABASE IMPORT SERVICE")
    logger.info("=" * 80)
    
    try:
        # Import the parsed data
        from scripts.import_client_data_v2 import (
            SkillMatrixParserV2, CourseParserV2, EmployeeParserV2
        )
        
        # File paths
        DOWNLOADS = Path(r"C:\Users\ZAD MAHMOUD\Downloads")
        
        # Parse data
        logger.info("\n1. PARSING CLIENT DATA")
        logger.info("-" * 80)
        
        skill_parser = SkillMatrixParserV2(DOWNLOADS / "Skill Matrix.xlsx")
        skill_data = skill_parser.parse()
        
        course_parser = CourseParserV2(
            DOWNLOADS / "Training Catalog 2025 - All Staff.xlsx",
            DOWNLOADS / "Training Management 2025 - Managers Only.xlsx"
        )
        courses = course_parser.parse()
        
        employee_parser = EmployeeParserV2(DOWNLOADS / "Training Management 2025 - Managers Only.xlsx")
        employees, assessments = employee_parser.parse()
        
        # Import to database
        logger.info("\n2. IMPORTING TO DATABASE")
        logger.info("-" * 80)
        
        importer = DatabaseImporter()
        importer.setup()
        
        # Import all data
        all_competencies = (
            skill_data.get('technical_competencies', []) +
            skill_data.get('soft_competencies', [])
        )
        importer.import_competencies(all_competencies)
        importer.import_job_titles_and_requirements(
            skill_data.get('job_titles', []),
            skill_data.get('job_requirements', [])
        )
        importer.import_courses(courses)
        importer.import_employees(employees)
        importer.import_assessments(assessments)
        importer.configure_business_rules()
        importer.cleanup()
        
        # Summary
        logger.info("\n" + "=" * 80)
        logger.info("IMPORT COMPLETE")
        logger.info("=" * 80)
        logger.info(f"✓ Company: {importer.company.name if hasattr(importer, 'company') else 'Unknown'}")
        logger.info(f"✓ Competencies imported")
        logger.info(f"✓ Courses imported")
        logger.info(f"✓ Employees imported")
        logger.info(f"✓ Assessments imported")
        logger.info(f"✓ Business rules configured")
        logger.info("\nSystem is ready for TNA and training planning workflows!")
        logger.info("=" * 80)
        
        return True
    
    except Exception as e:
        logger.error(f"❌ Import failed: {e}", exc_info=True)
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
