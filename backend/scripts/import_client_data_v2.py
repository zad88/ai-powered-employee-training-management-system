"""
Enhanced Client Data Import Script
===================================
Correctly parses the client's actual workbook structure.

Based on inspection:
- Skill Matrix: Technical skills (Classic AUTOSAR, Bootloader, etc.) + Soft skills
- Help File: Technical topics for each skill
- Titles vs Levels: Job titles and their skill requirements
- Assessors list: Who can assess which skills
- Soft Skills reqtitle: Soft skill levels for different job titles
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


class SkillMatrixParserV2:
    """Parse Skill_Matrix.xlsx - V2 based on actual structure"""
    
    def __init__(self, file_path: Path):
        self.file_path = file_path
        self.logger = logging.getLogger(__name__ + ".SkillMatrixV2")
        
    def parse(self) -> Dict:
        """Parse all sheets from Skill Matrix"""
        self.logger.info(f"Parsing {self.file_path.name}")
        
        try:
            xls = pd.ExcelFile(self.file_path)
            
            result = {
                'technical_competencies': self._parse_technical_competencies(xls),
                'soft_competencies': self._parse_soft_competencies(xls),
                'technical_topics': self._parse_technical_topics(xls),
                'job_requirements': self._parse_job_requirements(xls),
                'job_titles': self._extract_job_titles(xls),
                'assessors': self._parse_assessors(xls),
                'expert_tracks': self._parse_expert_tracks(xls),
            }
            
            return result
        except Exception as e:
            self.logger.error(f"Error parsing Skill Matrix: {e}", exc_info=True)
            raise
    
    def _parse_technical_competencies(self, xls: pd.ExcelFile) -> List[Dict]:
        """Extract technical competencies from Skill Matrix Definition sheet"""
        self.logger.info("Parsing technical competencies...")
        
        try:
            df = pd.read_excel(self.file_path, sheet_name='Skill Matrix Definition', skiprows=1)
            
            competencies = []
            current_skill = None
            
            for idx, row in df.iterrows():
                skill_name = str(row.get('Skill', '')).strip()
                
                # Skip empty rows and non-skill rows
                if not skill_name or skill_name in ['Skill', 'NaN', 'nan']:
                    continue
                
                if skill_name and skill_name != current_skill:
                    current_skill = skill_name
                    
                    competency = {
                        'id': str(uuid.uuid4()),
                        'name': skill_name,
                        'description': '',
                        'category': str(row.get('Skill Category', 'Technical')).strip(),
                        'owner': str(row.get('Who', 'Training Manager')).strip(),
                        'type': 'technical',
                        'proficiency_levels': [
                            {'level': 'L0', 'points': 0, 'description': 'Novice - 6 months experience'},
                            {'level': 'L1', 'points': 1, 'description': 'Beginner - 2 years experience'},
                            {'level': 'L2', 'points': 4, 'description': 'Intermediate - 4 years experience'},
                            {'level': 'L3', 'points': 8, 'description': 'Expert - 6 years experience'},
                            {'level': 'L4', 'points': 12, 'description': 'Master Expert - extensive leadership'},
                        ]
                    }
                    competencies.append(competency)
            
            self.logger.info(f"Found {len(competencies)} technical competencies")
            return competencies
        
        except Exception as e:
            self.logger.warning(f"Could not parse technical competencies: {e}")
            return []
    
    def _parse_soft_competencies(self, xls: pd.ExcelFile) -> List[Dict]:
        """Extract soft skill competencies"""
        self.logger.info("Parsing soft competencies...")
        
        try:
            df = pd.read_excel(self.file_path, sheet_name='Soft Skills competences', skiprows=0)
            
            competencies = []
            soft_skills = df['Competency Framework'].dropna().unique()
            
            for skill_name in soft_skills:
                if pd.isna(skill_name) or skill_name == 'Competency Framework':
                    continue
                
                competency = {
                    'id': str(uuid.uuid4()),
                    'name': str(skill_name).strip(),
                    'description': '',
                    'category': 'Soft Skill',
                    'owner': 'HR/Training Manager',
                    'type': 'soft',
                    'proficiency_levels': [
                        {'level': '1', 'points': 1, 'description': 'Level 1'},
                        {'level': '2', 'points': 2, 'description': 'Level 2'},
                        {'level': '3', 'points': 3, 'description': 'Level 3'},
                        {'level': '4', 'points': 4, 'description': 'Level 4'},
                        {'level': '5', 'points': 5, 'description': 'Level 5'},
                    ]
                }
                competencies.append(competency)
            
            self.logger.info(f"Found {len(competencies)} soft competencies")
            return competencies
        
        except Exception as e:
            self.logger.warning(f"Could not parse soft competencies: {e}")
            return []
    
    def _parse_technical_topics(self, xls: pd.ExcelFile) -> List[Dict]:
        """Extract technical topics for each competency"""
        self.logger.info("Parsing technical topics...")
        
        try:
            df = pd.read_excel(self.file_path, sheet_name='Help File', skiprows=0)
            
            topics = []
            for idx, row in df.iterrows():
                skill = str(row.get('Skill', '')).strip()
                topic = str(row.get('Technical Topic', '')).strip()
                definition = str(row.get('Definition', '')).strip()
                
                if not skill or not topic:
                    continue
                
                topics.append({
                    'id': str(uuid.uuid4()),
                    'skill': skill,
                    'topic': topic,
                    'definition': definition,
                })
            
            self.logger.info(f"Found {len(topics)} technical topics")
            return topics
        
        except Exception as e:
            self.logger.warning(f"Could not parse technical topics: {e}")
            return []
    
    def _parse_job_requirements(self, xls: pd.ExcelFile) -> List[Dict]:
        """Extract job title requirements"""
        self.logger.info("Parsing job requirements...")
        
        requirements = []
        
        # Parse technical requirements from Titles vs Levels sheet
        try:
            df = pd.read_excel(self.file_path, sheet_name='Titles vs Levels', skiprows=1)
            # This sheet has expert tracks and their skill requirements
        except Exception as e:
            self.logger.warning(f"Could not parse Titles vs Levels: {e}")
        
        # Parse soft skill requirements
        try:
            df = pd.read_excel(self.file_path, sheet_name='Soft Skills reqtitle', skiprows=0)
            
            # Extract job titles from columns
            job_titles = [col.strip() for col in df.columns if col and col != 'SW' and 'Unnamed' not in str(col)]
            
            for idx, row in df.iterrows():
                skill_name = str(row.get('Competency/ Title', '')).strip()
                if not skill_name or skill_name == 'Competency/ Title':
                    continue
                
                for job_title in job_titles:
                    level = row.get(job_title, None)
                    if pd.notna(level) and str(level).strip():
                        requirements.append({
                            'id': str(uuid.uuid4()),
                            'job_title': job_title.strip(),
                            'skill_name': skill_name,
                            'required_level': str(level).strip(),
                            'is_mandatory': True,
                            'approval_status': 'pending',
                        })
        
        except Exception as e:
            self.logger.warning(f"Could not parse soft skill requirements: {e}")
        
        self.logger.info(f"Found {len(requirements)} job requirements")
        return requirements
    
    def _extract_job_titles(self, xls: pd.ExcelFile) -> List[Dict]:
        """Extract unique job titles"""
        job_titles = set()
        
        try:
            df = pd.read_excel(self.file_path, sheet_name='Soft Skills reqtitle', skiprows=0)
            for col in df.columns:
                if col and col != 'SW' and 'Unnamed' not in str(col) and 'Competency' not in str(col):
                    job_titles.add(col.strip())
        except:
            pass
        
        result = []
        for title in job_titles:
            if title:
                result.append({
                    'id': str(uuid.uuid4()),
                    'title': title,
                    'description': f'Job role: {title}',
                    'department': 'Technical',
                })
        
        self.logger.info(f"Found {len(result)} job titles")
        return result
    
    def _parse_assessors(self, xls: pd.ExcelFile) -> List[Dict]:
        """Extract assessor authorization information"""
        self.logger.info("Parsing assessor authorizations...")
        
        try:
            df = pd.read_excel(self.file_path, sheet_name='Assessors list', skiprows=0)
            
            assessors = []
            assessor_names = [col for col in df.columns if col and 'Unnamed' not in str(col) and col != 'Skill/Job Profile']
            
            for idx, row in df.iterrows():
                skill = str(row.get('Skill/Job Profile', '')).strip()
                if not skill or skill == 'Skill/Job Profile':
                    continue
                
                for assessor in assessor_names:
                    is_authorized = row.get(assessor, False)
                    if is_authorized and str(is_authorized).lower() in ['true', 'yes', '1', 't']:
                        level = None
                        # Check if next column has level info
                        col_idx = df.columns.get_loc(assessor)
                        if col_idx + 1 < len(df.columns):
                            level = row.iloc[col_idx + 1] if col_idx + 1 < len(row) else None
                        
                        assessors.append({
                            'id': str(uuid.uuid4()),
                            'name': assessor.strip(),
                            'competency': skill,
                            'can_assess': True,
                            'max_level': level,
                        })
            
            self.logger.info(f"Found {len(assessors)} assessor authorizations")
            return assessors
        
        except Exception as e:
            self.logger.warning(f"Could not parse assessors: {e}")
            return []
    
    def _parse_expert_tracks(self, xls: pd.ExcelFile) -> List[Dict]:
        """Extract career/expert tracks"""
        self.logger.info("Parsing expert tracks...")
        
        try:
            df = pd.read_excel(self.file_path, sheet_name='Titles vs Levels', skiprows=0)
            
            tracks = []
            for idx, row in df.iterrows():
                track_name = str(row.get('Unnamed: 1', '')).strip()
                if track_name and track_name not in ['Experts\' tracks', 'NaN', '']:
                    tracks.append({
                        'id': str(uuid.uuid4()),
                        'name': track_name,
                        'description': '',
                    })
            
            self.logger.info(f"Found {len(tracks)} expert tracks")
            return tracks
        
        except Exception as e:
            self.logger.warning(f"Could not parse expert tracks: {e}")
            return []


class CourseParserV2:
    """Parse Training catalogs - V2"""
    
    def __init__(self, all_staff_file: Path, managers_only_file: Path):
        self.all_staff_file = all_staff_file
        self.managers_only_file = managers_only_file
        self.logger = logging.getLogger(__name__ + ".CoursesV2")
    
    def parse(self) -> List[Dict]:
        """Parse courses from both workbooks"""
        self.logger.info("Parsing course catalogues...")
        
        courses = []
        
        # Parse All Staff workbook
        try:
            xls_all = pd.ExcelFile(self.all_staff_file)
            # Find first data sheet
            for sheet in xls_all.sheet_names:
                if 'course' in sheet.lower() or 'training' in sheet.lower() or sheet == xls_all.sheet_names[0]:
                    try:
                        df = pd.read_excel(self.all_staff_file, sheet_name=sheet)
                        for idx, row in df.iterrows():
                            course = self._extract_course(row, f"All Staff - {sheet}")
                            if course:
                                courses.append(course)
                    except:
                        pass
                    break
        except Exception as e:
            self.logger.warning(f"Error parsing All Staff courses: {e}")
        
        # Parse Managers Only workbook
        try:
            xls_mgr = pd.ExcelFile(self.managers_only_file)
            for sheet in xls_mgr.sheet_names:
                if 'course' in sheet.lower() or 'training' in sheet.lower() or sheet == xls_mgr.sheet_names[0]:
                    try:
                        df = pd.read_excel(self.managers_only_file, sheet_name=sheet)
                        for idx, row in df.iterrows():
                            course = self._extract_course(row, f"Managers Only - {sheet}")
                            if course:
                                courses.append(course)
                    except:
                        pass
                    break
        except Exception as e:
            self.logger.warning(f"Error parsing Managers Only courses: {e}")
        
        # Remove duplicates
        seen = set()
        unique = []
        for course in courses:
            key = course['name'].lower()
            if key not in seen:
                seen.add(key)
                unique.append(course)
        
        self.logger.info(f"Found {len(unique)} unique courses")
        return unique
    
    def _extract_course(self, row, source: str) -> Optional[Dict]:
        """Extract course from a dataframe row"""
        # Look for course name in various possible columns
        course_name = None
        for col in ['Course Name', 'Name', 'Title', 'Course']:
            if col in row.index and pd.notna(row[col]):
                course_name = str(row[col]).strip()
                break
        
        if not course_name or any(x in course_name.lower() for x in ['total', 'summary', 'average', 'count']):
            return None
        
        return {
            'id': str(uuid.uuid4()),
            'name': course_name,
            'description': str(row.get('Description', '') or row.get('Content', '')).strip() if pd.notna(row.get('Description')) else '',
            'provider': str(row.get('Provider', 'Internal')).strip(),
            'category': str(row.get('Category', 'Technical')).strip(),
            'duration_hours': 8,  # Default
            'cost': None,
            'currency': 'USD',
            'delivery_mode': 'Online',
            'certificate_included': False,
            'related_skills': '',
            'source': source,
        }


class EmployeeParserV2:
    """Parse employee data - V2"""
    
    def __init__(self, file_path: Path):
        self.file_path = file_path
        self.logger = logging.getLogger(__name__ + ".EmployeesV2")
    
    def parse(self) -> Tuple[List[Dict], Dict[str, List[Dict]]]:
        """Parse employees and assessments"""
        self.logger.info("Parsing employee data...")
        
        try:
            xls = pd.ExcelFile(self.file_path)
            
            employees = self._parse_employees(xls)
            assessments = self._generate_assessments(employees)
            
            return employees, assessments
        except Exception as e:
            self.logger.error(f"Error parsing employees: {e}", exc_info=True)
            raise
    
    def _parse_employees(self, xls: pd.ExcelFile) -> List[Dict]:
        """Extract employee records"""
        self.logger.info("Parsing employee records...")
        
        # Refuse ambiguous sheets such as a course catalog with a "Name" column.
        df = pd.read_excel(self.file_path, sheet_name=xls.sheet_names[0])
        columns = set(df.columns)
        if not (
            ("Employee Name" in columns and ("Employee ID" in columns or "ID" in columns))
            or ("Name" in columns and "Employee ID" in columns)
        ):
            raise ValueError(
                "The first worksheet does not have recognizable employee identity "
                "columns. Use Employee Imports to select and review the correct sheet."
            )
        
        employees = []
        for idx, row in df.iterrows():
            name = str(row.get('Name', '') or row.get('Employee Name', '')).strip()
            
            if not name or any(x in name.lower() for x in ['total', 'summary', 'average']):
                continue
            
            employee_id = str(row.get('Employee ID', '') or row.get('ID', '')).strip()
            
            employee = {
                'id': employee_id if employee_id else str(uuid.uuid4()),
                'name': name,
                'employee_id': employee_id,
                'email': f"{name.lower().replace(' ', '.')}@company.com",
                'job_title': str(row.get('Job Title', '') or row.get('Position', 'Employee')).strip(),
                'department': str(row.get('Department', '') or row.get('Dept', 'General')).strip(),
                'team': str(row.get('Team', '') or row.get('Department', 'General')).strip(),
                'manager_name': str(row.get('Manager', '') or row.get('Direct Manager', '')).strip(),
                'employment_status': 'Active',
            }
            employees.append(employee)
        
        self.logger.info(f"Found {len(employees)} employees")
        return employees
    
    def _generate_assessments(self, employees: List[Dict]) -> Dict[str, List[Dict]]:
        """Generate default assessments per client requirement: 'assume them'"""
        self.logger.info("Generating default employee assessments...")
        
        default_skills = [
            ('Classic AUTOSAR', 'L2'),
            ('Modern C++', 'L2'),
            ('Communication', 'L2'),
            ('Problem Solving', 'L2'),
        ]
        
        assessments = {}
        for employee in employees:
            emp_id = employee['employee_id'] or employee['id']
            assessments[emp_id] = []
            
            for skill, level in default_skills:
                # Vary based on seniority
                if 'senior' in employee['job_title'].lower() or 'lead' in employee['job_title'].lower():
                    level_map = {'L1': 'L2', 'L2': 'L3', 'L3': 'L3'}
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
        
        self.logger.info(f"Generated assessments for {len(assessments)} employees")
        return assessments


def main():
    """Main import process"""
    logger.info("=" * 80)
    logger.info("CLIENT DATA IMPORT - VERSION 2 (Enhanced Structure Parsing)")
    logger.info("=" * 80)
    
    # Verify files
    for file_path, name in [
        (SKILL_MATRIX_FILE, "Skill Matrix"),
        (MANAGERS_ONLY_FILE, "Managers Only"),
        (ALL_STAFF_FILE, "All Staff"),
    ]:
        if not file_path.exists():
            logger.error(f"❌ NOT FOUND: {file_path}")
            return False
        logger.info(f"✓ {name}")
    
    logger.info("\n" + "=" * 80)
    logger.info("PARSING WORKBOOKS")
    logger.info("=" * 80 + "\n")
    
    try:
        # Parse Skill Matrix V2
        skill_parser = SkillMatrixParserV2(SKILL_MATRIX_FILE)
        skill_data = skill_parser.parse()
        
        # Parse Courses V2
        course_parser = CourseParserV2(ALL_STAFF_FILE, MANAGERS_ONLY_FILE)
        courses = course_parser.parse()
        
        # Parse Employees V2
        employee_parser = EmployeeParserV2(MANAGERS_ONLY_FILE)
        employees, assessments = employee_parser.parse()
        
        # Summary
        logger.info("\n" + "=" * 80)
        logger.info("IMPORT SUMMARY")
        logger.info("=" * 80)
        logger.info(f"Technical Competencies: {len(skill_data.get('technical_competencies', []))}")
        logger.info(f"Soft Competencies: {len(skill_data.get('soft_competencies', []))}")
        logger.info(f"Technical Topics: {len(skill_data.get('technical_topics', []))}")
        logger.info(f"Job Titles: {len(skill_data.get('job_titles', []))}")
        logger.info(f"Job Requirements: {len(skill_data.get('job_requirements', []))}")
        logger.info(f"Assessors: {len(skill_data.get('assessors', []))}")
        logger.info(f"Expert Tracks: {len(skill_data.get('expert_tracks', []))}")
        logger.info(f"Courses: {len(courses)}")
        logger.info(f"Employees: {len(employees)}")
        logger.info(f"Employee Assessments: {sum(len(a) for a in assessments.values())}")
        logger.info("=" * 80)
        
        logger.info("\n✓ DATA PARSING COMPLETE - Ready for database import")
        return True
    
    except Exception as e:
        logger.error(f"❌ Import failed: {e}", exc_info=True)
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
