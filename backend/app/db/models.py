
from backend.app.db.company import Company
from backend.app.db.employee import Employee
from backend.app.db.skill import Skill
from backend.app.db.job_skill import JobSkill
from backend.app.db.skill_assessment import SkillAssessment
from backend.app.db.course import Course
from backend.app.db.course_session import CourseSession
from backend.app.db.enrollment import Enrollment
from backend.app.db.training_plan import TrainingPlan
from backend.app.db.plan_course import PlanCourse

from backend.app.db.course_skill import CourseSkill
from backend.app.db.session_attendance import SessionAttendance
from backend.app.db.session_feedback import SessionFeedback
from backend.app.db.enrollment_assessment import EnrollmentAssessment
from backend.app.db.import_batch import ImportBatch
from backend.app.db.import_row_issue import ImportRowIssue
from backend.app.db.import_mapping_profile import ImportMappingProfile
from backend.app.db.historical_training_record import HistoricalTrainingRecord

from backend.app.db.import_issue_correction import ImportIssueCorrection

from backend.app.db.auth_models import User, UserCompanyRole
from backend.app.db.user_invitation import UserInvitation, UserManagementAudit
from backend.app.db.revoked_access_token import RevokedAccessToken
from backend.app.db.odoo_connection import OdooConnection
from backend.app.db.competency_framework import (
    AssessorAuthorization,
    CareerTrack,
    CareerTrackRequirement,
    ClientImportStagingRow,
    CompetencyAssessmentTopicEvidence,
    CompetencyLevel,
    CompetencyLevelDefinition,
    CompetencyProfile,
    CompetencyProfileCompetency,
    CompetencyProfileRequirement,
    CompetencyScale,
    CompetencyTopic,
    CompetencyFrameworkVersion,
    EmployeeCareerTrack,
    FrameworkCompetency,
)
from backend.app.db.course_certificate import CourseCertificate
