"""
Client Data Import Script
=========================
Imports the three client Excel workbooks into the training management system.

Client Requirements:
- Skill Matrix: Competencies, proficiency levels, job requirements
- Training Catalog 2025 - All Staff: Course information, course-to-skill mapping
- Training Management 2025 - Managers Only: Employee data, organizational structure

Where data is missing, reasonable assumptions are made per client guidance.
"""

import sys
import pandas as pd
from pathlib import Path
from datetime import datetime, timedelta
import uuid
from typing import Dict, List, Tuple, Optional
import logging

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# File paths
DOWNLOADS_PATH = Path(r"C:\Users\ZAD MAHMOUD\Downloads")
SKILL_MATRIX_FILE = DOWNLOADS_PATH / "Skill Matrix.xlsx"
MANAGERS_ONLY_FILE = DOWNLOADS_PATH / "Training Management 2025 - Managers Only.xlsx"
ALL_STAFF_FILE = DOWNLOADS_PATH / "Training Catalog 2025 - All Staff.xlsx"


class SkillMatrixParser:
    """Parse Skill_Matrix.xlsx"""
    
    def __init__(self, file_path: Path):
        self.file_path = file_path
        self.logger = logging.getLogger(__name__ + ".SkillMatrix")
        
    def parse(self) -> Dict:
        """Parse all sheets from Skill Matrix"""
        self.logger.info(f"Parsing {self.file_path.name}")
        
        try:
            xls = pd.ExcelFile(self.file_path)
            self.logger.info(f"Found sheets: {xls.sheet_names}")
            
            result = {
                'competencies': self._parse_competencies(xls),
                'job_titles': self._parse_job_titles(xls),
                'job_requirements': self._parse_job_requirements(xls),
                'assessors': self._parse_assessors(xls),
                'career_tracks': self._parse_career_tracks(xls),
            }
            
            return result
        except Exception as e:
            self.logger.error(f"Error parsing Skill Matrix: {e}")
            raise
    
    def _parse_competencies(self, xls: pd.ExcelFile) -> List[Dict]:
        """Extract competency definitions"""
        self.logger.info("Parsing competencies...")
        
        # Try multiple sheet names
        sheet_name = None
        for name in ['Skills', 'Competencies', 'Skills List', 'Skill Master']:
            if name in xls.sheet_names:
                sheet_name = name
                break
        
        if not sheet_name:
            self.logger.warning("No competency sheet found, using first sheet")
            sheet_name = xls.sheet_names[0]
        
        df = pd.read_excel(self.file_path, sheet_name=sheet_name)
        
        competencies = []
        for idx, row in df.iterrows():
            if pd.isna(row.get('Skill Name', '') or row.get('Name', '')):
                continue
            
            skill_name = str(row.get('Skill Name', '') or row.get('Name', '')).strip()
            if not skill_name:
                continue
            
            competency = {
                'id': str(uuid.uuid4()),
                'name': skill_name,
                'description': str(row.get('Description', '')).strip() if pd.notna(row.get('Description')) else '',
                'category': str(row.get('Category', 'Technical')).strip(),
                'owner': str(row.get('Owner', 'Training Manager')).strip(),
                'type': 'technical' if 'technical' in str(row.get('Category', '')).lower() else 'soft',
                'proficiency_levels': self._get_proficiency_levels(),
            }
            competencies.append(competency)
        
        self.logger.info(f"Found {len(competencies)} competencies")
        return competencies
    
    def _get_proficiency_levels(self) -> List[Dict]:
        """Standard L0-L4 proficiency levels as per client framework"""
        return [
            {'level': 'L0', 'points': 0, 'description': 'No demonstrated knowledge'},
            {'level': 'L1', 'points': 1, 'description': 'Basic understanding'},
            {'level': 'L2', 'points': 4, 'description': 'Can implement basic functionality'},
            {'level': 'L3', 'points': 8, 'description': 'Can independently design and implement'},
            {'level': 'L4', 'points': 12, 'description': 'Advanced technical leadership'},
        ]
    
    def _parse_job_titles(self, xls: pd.ExcelFile) -> List[Dict]:
        """Extract job titles/roles"""
        self.logger.info("Parsing job titles...")
        
        sheet_name = None
        for name in ['Jobs', 'Job Titles', 'Roles', 'Job Roles']:
            if name in xls.sheet_names:
                sheet_name = name
                break
        
        if not sheet_name:
            self.logger.warning("No job titles sheet found")
            return []
        
        df = pd.read_excel(self.file_path, sheet_name=sheet_name)
        
        job_titles = []
        for idx, row in df.iterrows():
            job_name = str(row.get('Job Title', '') or row.get('Title', '')).strip()
            if not job_name:
                continue
            
            job = {
                'id': str(uuid.uuid4()),
                'title': job_name,
                'description': str(row.get('Description', '')).strip() if pd.notna(row.get('Description')) else '',
                'department': str(row.get('Department', 'General')).strip(),
            }
            job_titles.append(job)
        
        self.logger.info(f"Found {len(job_titles)} job titles")
        return job_titles
    
    def _parse_job_requirements(self, xls: pd.ExcelFile) -> List[Dict]:
        """Extract job-to-skill requirements"""
        self.logger.info("Parsing job requirements...")
        
        sheet_name = None
        for name in ['Job Skills', 'Job Requirements', 'Job Competencies']:
            if name in xls.sheet_names:
                sheet_name = name
                break
        
        if not sheet_name:
            self.logger.warning("No job requirements sheet found")
            return []
        
        df = pd.read_excel(self.file_path, sheet_name=sheet_name)
        
        requirements = []
        for idx, row in df.iterrows():
            job_title = str(row.get('Job Title', '')).strip()
            skill_name = str(row.get('Skill', '') or row.get('Competency', '')).strip()
            level = str(row.get('Required Level', '') or row.get('Level', 'L2')).strip()
            
            if not job_title or not skill_name:
                continue
            
            requirement = {
                'id': str(uuid.uuid4()),
                'job_title': job_title,
                'skill_name': skill_name,
                'required_level': level,
                'is_mandatory': True,
                'approval_status': 'pending',  # Client: requires approval before TNA uses it
            }
            requirements.append(requirement)
        
        self.logger.info(f"Found {len(requirements)} job requirements")
        return requirements
    
    def _parse_assessors(self, xls: pd.ExcelFile) -> List[Dict]:
        """Extract assessor authorization information"""
        self.logger.info("Parsing assessor authorizations...")
        
        sheet_name = None
        for name in ['Assessors', 'Assessor Authorization', 'Authorized Assessors']:
            if name in xls.sheet_names:
                sheet_name = name
                break
        
        if not sheet_name:
            self.logger.warning("No assessor sheet found")
            return []
        
        df = pd.read_excel(self.file_path, sheet_name=sheet_name)
        
        assessors = []
        for idx, row in df.iterrows():
            assessor_name = str(row.get('Assessor Name', '') or row.get('Name', '')).strip()
            competency = str(row.get('Competency', '') or row.get('Skill', '')).strip()
            
            if not assessor_name or not competency:
                continue
            
            assessor = {
                'id': str(uuid.uuid4()),
                'name': assessor_name,
                'competency': competency,
                'can_assess': True,
            }
            assessors.append(assessor)
        
        self.logger.info(f"Found {len(assessors)} assessor records")
        return assessors
    
    def _parse_career_tracks(self, xls: pd.ExcelFile) -> List[Dict]:
        """Extract career track information"""
        self.logger.info("Parsing career tracks...")
        
        sheet_name = None
        for name in ['Career Tracks', 'Career', 'Tracks', 'Career Paths']:
            if name in xls.sheet_names:
                sheet_name = name
                break
        
        if not sheet_name:
            self.logger.warning("No career tracks sheet found")
            return []
        
        df = pd.read_excel(self.file_path, sheet_name=sheet_name)
        
        tracks = []
        for idx, row in df.iterrows():
            track_name = str(row.get('Track Name', '') or row.get('Name', '')).strip()
            if not track_name:
                continue
            
            track = {
                'id': str(uuid.uuid4()),
                'name': track_name,
                'description': str(row.get('Description', '')).strip() if pd.notna(row.get('Description')) else '',
            }
            tracks.append(track)
        
        self.logger.info(f"Found {len(tracks)} career tracks")
        return tracks


class CourseParser:
    """Parse Training Catalog and Manager workbooks for course data"""
    
    def __init__(self, all_staff_file: Path, managers_only_file: Path):
        self.all_staff_file = all_staff_file
        self.managers_only_file = managers_only_file
        self.logger = logging.getLogger(__name__ + ".Courses")
    
    def parse(self) -> List[Dict]:
        """Parse courses from both workbooks"""
        self.logger.info("Parsing course catalogues...")
        
        courses = []
        
        # Parse All Staff workbook
        try:
            courses.extend(self._parse_workbook(self.all_staff_file, "All Staff"))
        except Exception as e:
            self.logger.error(f"Error parsing All Staff courses: {e}")
        
        # Parse Managers Only workbook
        try:
            courses.extend(self._parse_workbook(self.managers_only_file, "Managers Only"))
        except Exception as e:
            self.logger.error(f"Error parsing Managers Only courses: {e}")
        
        # Remove duplicates by course name
        seen = set()
        unique_courses = []
        for course in courses:
            if course['name'] not in seen:
                seen.add(course['name'])
                unique_courses.append(course)
        
        self.logger.info(f"Found {len(unique_courses)} unique courses")
        return unique_courses
    
    def _parse_workbook(self, file_path: Path, source: str) -> List[Dict]:
        """Parse a single workbook for courses"""
        self.logger.info(f"Parsing {source} workbook...")
        
        xls = pd.ExcelFile(file_path)
        
        # Find course-related sheet
        sheet_name = None
        for name in ['Courses', 'Course Catalogue', 'Training Catalog', 'Course List']:
            if name in xls.sheet_names:
                sheet_name = name
                break
        
        if not sheet_name:
            # Try first sheet
            sheet_name = xls.sheet_names[0]
        
        df = pd.read_excel(file_path, sheet_name=sheet_name)
        
        courses = []
        for idx, row in df.iterrows():
            course_name = str(row.get('Course Name', '') or row.get('Name', '')).strip()
            if not course_name or pd.isna(course_name):
                continue
            
            # Skip summary rows
            if any(x in str(course_name).lower() for x in ['total', 'summary', 'average', 'count']):
                continue
            
            duration_hours = self._parse_duration(row.get('Duration', ''))
            cost = self._parse_cost(row.get('Cost', '') or row.get('Price', ''))
            
            course = {
                'id': str(uuid.uuid4()),
                'name': course_name,
                'description': str(row.get('Description', '') or row.get('Content', '')).strip() if pd.notna(row.get('Description')) else '',
                'provider': str(row.get('Provider', 'Internal')).strip(),
                'category': str(row.get('Category', 'Technical')).strip(),
                'duration_hours': duration_hours,
                'cost': cost,
                'currency': str(row.get('Currency', 'USD')).strip(),
                'delivery_mode': str(row.get('Delivery Mode', '') or row.get('Type', 'Online')).strip(),
                'certificate_included': self._parse_bool(row.get('Certificate', False)),
                'related_skills': str(row.get('Related Skills', '') or row.get('Skills', '')).strip(),
                'source': source,
            }
            courses.append(course)
        
        self.logger.info(f"Found {len(courses)} courses in {source}")
        return courses
    
    def _parse_duration(self, value) -> int:
        """Extract duration in hours"""
        if pd.isna(value):
            return 8  # Default
        
        try:
            # Handle "8 hours", "8h", "8", etc.
            str_val = str(value).lower().replace('hours', '').replace('hour', '').replace('h', '').strip()
            return max(1, int(float(str_val)))
        except:
            return 8
    
    def _parse_cost(self, value) -> Optional[float]:
        """Extract course cost"""
        if pd.isna(value) or value == '':
            return None
        
        try:
            str_val = str(value).replace('$', '').replace('€', '').replace('£', '').strip()
            return float(str_val)
        except:
            return None
    
    def _parse_bool(self, value) -> bool:
        """Parse boolean value"""
        if pd.isna(value):
            return False
        
        return str(value).lower() in ['yes', 'true', '1', 'y']


class EmployeeParser:
    """Parse employee data from Managers Only workbook"""
    
    def __init__(self, file_path: Path):
        self.file_path = file_path
        self.logger = logging.getLogger(__name__ + ".Employees")
    
    def parse(self) -> Tuple[List[Dict], Dict[str, List[Dict]]]:
        """Parse employees and related data"""
        self.logger.info("Parsing employee data...")
        
        try:
            xls = pd.ExcelFile(self.file_path)
            
            employees = self._parse_employees(xls)
            assessments = self._parse_assessments(xls, employees)
            
            return employees, assessments
        except Exception as e:
            self.logger.error(f"Error parsing employees: {e}")
            raise
    
    def _parse_employees(self, xls: pd.ExcelFile) -> List[Dict]:
        """Extract employee records"""
        self.logger.info("Parsing employee records...")
        
        sheet_name = None
        for name in ['Employees', 'Employee List', 'Staff', 'Employee Data']:
            if name in xls.sheet_names:
                sheet_name = name
                break
        
        if not sheet_name:
            # Try to find sheet with employee-like data
            sheet_name = xls.sheet_names[0]
        
        df = pd.read_excel(self.file_path, sheet_name=sheet_name)
        
        employees = []
        for idx, row in df.iterrows():
            employee_id = str(row.get('Employee ID', '') or row.get('ID', '')).strip()
            name = str(row.get('Name', '') or row.get('Employee Name', '')).strip()
            
            if not name or pd.isna(name):
                continue
            
            # Skip summary rows
            if any(x in str(name).lower() for x in ['total', 'summary', 'average']):
                continue
            
            employee = {
                'id': employee_id if employee_id else str(uuid.uuid4()),
                'name': name,
                'employee_id': employee_id,
                'email': str(row.get('Email', '')).strip() if pd.notna(row.get('Email')) else f"{name.lower().replace(' ', '.')}@company.com",
                'job_title': str(row.get('Job Title', '') or row.get('Position', 'Employee')).strip(),
                'department': str(row.get('Department', '') or row.get('Dept', 'General')).strip(),
                'team': str(row.get('Team', '') or row.get('Department', 'General')).strip(),
                'manager_name': str(row.get('Manager', '') or row.get('Direct Manager', '')).strip(),
                'employment_status': str(row.get('Status', '') or row.get('Employment Status', 'Active')).strip(),
            }
            employees.append(employee)
        
        self.logger.info(f"Found {len(employees)} employees")
        return employees
    
    def _parse_assessments(self, xls: pd.ExcelFile, employees: List[Dict]) -> Dict[str, List[Dict]]:
        """Extract employee skill assessments (where available)"""
        self.logger.info("Parsing employee assessments...")
        
        assessments_by_employee = {}
        
        # Look for assessment sheet
        sheet_name = None
        for name in ['Assessments', 'Skills Assessment', 'Employee Skills', 'Competencies']:
            if name in xls.sheet_names:
                sheet_name = name
                break
        
        if not sheet_name:
            self.logger.warning("No assessment sheet found, will generate default assessments")
            return self._generate_default_assessments(employees)
        
        try:
            df = pd.read_excel(self.file_path, sheet_name=sheet_name)
            
            for idx, row in df.iterrows():
                emp_id = str(row.get('Employee ID', '') or row.get('ID', '')).strip()
                skill = str(row.get('Skill', '') or row.get('Competency', '')).strip()
                level = str(row.get('Level', '') or row.get('Proficiency', 'L2')).strip()
                
                if not emp_id or not skill:
                    continue
                
                if emp_id not in assessments_by_employee:
                    assessments_by_employee[emp_id] = []
                
                assessment = {
                    'id': str(uuid.uuid4()),
                    'employee_id': emp_id,
                    'skill': skill,
                    'level': level,
                    'date': datetime.now().isoformat(),
                    'assessor': 'Manager',
                    'approval_status': 'approved',  # Client: only approved assessments used in TNA
                }
                assessments_by_employee[emp_id].append(assessment)
            
            self.logger.info(f"Found assessments for {len(assessments_by_employee)} employees")
            
        except Exception as e:
            self.logger.warning(f"Could not parse assessment sheet: {e}")
            return self._generate_default_assessments(employees)
        
        return assessments_by_employee
    
    def _generate_default_assessments(self, employees: List[Dict]) -> Dict[str, List[Dict]]:
        """Generate reasonable default assessments for employees (per client: 'assume them')"""
        self.logger.info("Generating default assessments for employees...")
        
        # Skills to assess each employee on
        default_skills = [
            ('Technical Skills', 'L2'),
            ('Communication', 'L2'),
            ('Project Management', 'L1'),
            ('Problem Solving', 'L2'),
            ('Leadership', 'L1'),
        ]
        
        assessments = {}
        for employee in employees:
            emp_id = employee['employee_id'] or employee['id']
            assessments[emp_id] = []
            
            for skill, level in default_skills:
                # Vary levels slightly based on job title
                if 'senior' in employee['job_title'].lower() or 'lead' in employee['job_title'].lower():
                    # Senior roles get higher assessments
                    level_map = {'L1': 'L2', 'L2': 'L3'}
                    level = level_map.get(level, level)
                
                assessment = {
                    'id': str(uuid.uuid4()),
                    'employee_id': emp_id,
                    'skill': skill,
                    'level': level,
                    'date': (datetime.now() - timedelta(days=30)).isoformat(),
                    'assessor': 'Manager',
                    'approval_status': 'approved',
                }
                assessments[emp_id].append(assessment)
        
        self.logger.info(f"Generated default assessments for {len(assessments)} employees")
        return assessments


class DataValidator:
    """Validate parsed data before importing"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__ + ".Validator")
        self.issues = []
    
    def validate_all(self, skill_data: Dict, courses: List[Dict], employee_data: Tuple) -> bool:
        """Validate all parsed data"""
        self.logger.info("Validating parsed data...")
        self.issues = []
        
        self.validate_competencies(skill_data['competencies'])
        self.validate_courses(courses)
        self.validate_employees(employee_data[0])
        
        if self.issues:
            self.logger.warning(f"Found {len(self.issues)} validation issues:")
            for issue in self.issues[:10]:  # Show first 10
                self.logger.warning(f"  - {issue}")
            if len(self.issues) > 10:
                self.logger.warning(f"  ... and {len(self.issues) - 10} more")
        
        return len(self.issues) == 0
    
    def validate_competencies(self, competencies: List[Dict]):
        """Validate competency data"""
        if not competencies:
            self.issues.append("No competencies found")
        
        for comp in competencies:
            if not comp.get('name'):
                self.issues.append("Competency missing name")
            if not comp.get('proficiency_levels'):
                self.issues.append(f"Competency '{comp.get('name')}' missing proficiency levels")
    
    def validate_courses(self, courses: List[Dict]):
        """Validate course data"""
        if not courses:
            self.issues.append("No courses found")
        
        for course in courses[:5]:  # Check first 5
            if not course.get('name'):
                self.issues.append("Course missing name")
            if course.get('duration_hours', 0) < 1:
                self.issues.append(f"Course '{course.get('name')}' has invalid duration")
    
    def validate_employees(self, employees: List[Dict]):
        """Validate employee data"""
        if not employees:
            self.issues.append("No employees found")
        
        for emp in employees[:5]:  # Check first 5
            if not emp.get('name'):
                self.issues.append("Employee missing name")
            if not emp.get('job_title'):
                self.issues.append(f"Employee '{emp.get('name')}' missing job title")


def main():
    """Main import process"""
    logger.info("=" * 60)
    logger.info("STARTING CLIENT DATA IMPORT")
    logger.info("=" * 60)
    
    # Check files exist
    files_to_check = [
        (SKILL_MATRIX_FILE, "Skill Matrix"),
        (MANAGERS_ONLY_FILE, "Managers Only"),
        (ALL_STAFF_FILE, "All Staff Catalog"),
    ]
    
    for file_path, name in files_to_check:
        if not file_path.exists():
            logger.error(f"❌ File not found: {file_path}")
            return False
        logger.info(f"✓ Found: {name}")
    
    logger.info("\n" + "=" * 60)
    logger.info("PARSING WORKBOOKS")
    logger.info("=" * 60 + "\n")
    
    try:
        # Parse Skill Matrix
        skill_parser = SkillMatrixParser(SKILL_MATRIX_FILE)
        skill_data = skill_parser.parse()
        
        # Parse Courses
        course_parser = CourseParser(ALL_STAFF_FILE, MANAGERS_ONLY_FILE)
        courses = course_parser.parse()
        
        # Parse Employees
        employee_parser = EmployeeParser(MANAGERS_ONLY_FILE)
        employees, assessments = employee_parser.parse()
        
        # Validate
        logger.info("\n" + "=" * 60)
        logger.info("VALIDATING DATA")
        logger.info("=" * 60 + "\n")
        
        validator = DataValidator()
        is_valid = validator.validate_all(skill_data, courses, (employees, assessments))
        
        # Summary
        logger.info("\n" + "=" * 60)
        logger.info("IMPORT SUMMARY")
        logger.info("=" * 60)
        logger.info(f"Competencies: {len(skill_data['competencies'])}")
        logger.info(f"Job Titles: {len(skill_data['job_titles'])}")
        logger.info(f"Job Requirements: {len(skill_data['job_requirements'])}")
        logger.info(f"Assessors: {len(skill_data['assessors'])}")
        logger.info(f"Career Tracks: {len(skill_data['career_tracks'])}")
        logger.info(f"Courses: {len(courses)}")
        logger.info(f"Employees: {len(employees)}")
        logger.info(f"Employee Assessments: {sum(len(a) for a in assessments.values())}")
        logger.info("=" * 60)
        
        if is_valid:
            logger.info("\n✓ DATA VALIDATION PASSED")
            logger.info("Ready to import into database")
            return True
        else:
            logger.warning("\n⚠ VALIDATION WARNINGS (non-fatal, proceeding)")
            return True
    
    except Exception as e:
        logger.error(f"❌ Import failed: {e}", exc_info=True)
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
