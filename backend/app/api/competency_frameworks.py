import hashlib
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.api.dependencies import (
    AuthContext,
    ensure_employee_access,
    get_auth_context,
    get_db,
)
from backend.app.db.auth_models import User, UserCompanyRole
from backend.app.db.employee import Employee
from backend.app.db.competency_framework import (
    AssessorAuthorization,
    CareerTrack,
    CareerTrackRequirement,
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
from backend.app.db.skill import Skill
from backend.app.schemas.competency_framework import (
    AssessorAuthorizationCreate,
    AssessorAuthorizationReconciliation,
    AssessorAuthorizationReview,
    CompetencyOwnerReconciliation,
    CareerTrackAssignmentCreate,
    CareerTrackCreate,
    CareerTrackRequirementCreate,
    CareerTrackRequirementResponse,
    CompetencyLevelCreate,
    CompetencyLevelResponse,
    CompetencyProfileCreate,
    CompetencyScaleCreate,
    CompetencyScaleResponse,
    CompetencyTopicCreate,
    CompetencyTopicResponse,
    FrameworkCompetencyCreate,
    FrameworkCompetencyResponse,
    FrameworkVersionCreate,
    FrameworkVersionResponse,
)


router = APIRouter(
    prefix="/competency-frameworks",
    tags=["Competency Frameworks"],
)


def _framework(
    db: Session,
    company_id: int,
    framework_id: int,
) -> CompetencyFrameworkVersion:
    framework = db.query(CompetencyFrameworkVersion).filter(
        CompetencyFrameworkVersion.id == framework_id,
        CompetencyFrameworkVersion.company_id == company_id,
    ).first()
    if framework is None:
        raise HTTPException(404, "Competency framework version not found")
    return framework


def _draft_framework(
    db: Session,
    company_id: int,
    framework_id: int,
) -> CompetencyFrameworkVersion:
    framework = _framework(db, company_id, framework_id)
    if framework.status != "Draft":
        raise HTTPException(
            409,
            "Published or retired framework versions are immutable.",
        )
    return framework


def _scale(
    db: Session,
    framework_id: int,
    scale_id: int,
) -> CompetencyScale:
    scale = db.query(CompetencyScale).filter(
        CompetencyScale.id == scale_id,
        CompetencyScale.framework_version_id == framework_id,
    ).first()
    if scale is None:
        raise HTTPException(404, "Scale not found in this framework version")
    return scale


def _competency(
    db: Session,
    company_id: int,
    framework_id: int,
    competency_id: int,
) -> FrameworkCompetency:
    competency = db.query(FrameworkCompetency).filter(
        FrameworkCompetency.id == competency_id,
        FrameworkCompetency.company_id == company_id,
        FrameworkCompetency.framework_version_id == framework_id,
    ).first()
    if competency is None:
        raise HTTPException(404, "Competency not found in this framework version")
    return competency


def _conflict_on_commit(db: Session, message: str) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, message) from exc


@router.post(
    "/",
    response_model=FrameworkVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_framework_version(
    data: FrameworkVersionCreate,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    framework = CompetencyFrameworkVersion(
        **data.model_dump(),
        company_id=context.company_id,
        created_by_user_id=context.user.user_id,
        status="Draft",
    )
    db.add(framework)
    _conflict_on_commit(db, "This framework version already exists.")
    db.refresh(framework)
    return framework


@router.get("/", response_model=list[FrameworkVersionResponse])
def list_framework_versions(
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    return db.query(CompetencyFrameworkVersion).filter(
        CompetencyFrameworkVersion.company_id == context.company_id,
    ).order_by(
        CompetencyFrameworkVersion.created_at.desc()
    ).all()


@router.get("/{framework_id}")
def get_framework_version(
    framework_id: int,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    framework = _framework(db, context.company_id, framework_id)
    scales = db.query(CompetencyScale).filter(
        CompetencyScale.framework_version_id == framework_id
    ).order_by(CompetencyScale.scale_kind).all()
    competencies = db.query(FrameworkCompetency).filter(
        FrameworkCompetency.framework_version_id == framework_id,
        FrameworkCompetency.company_id == context.company_id,
    ).order_by(FrameworkCompetency.competency_name).all()
    tracks = db.query(CareerTrack).filter(
        CareerTrack.framework_version_id == framework_id,
        CareerTrack.company_id == context.company_id,
    ).order_by(CareerTrack.track_name).all()
    profiles = db.query(CompetencyProfile).filter(
        CompetencyProfile.framework_version_id == framework_id,
        CompetencyProfile.company_id == context.company_id,
    ).order_by(CompetencyProfile.profile_name).all()
    return {
        "framework": FrameworkVersionResponse.model_validate(framework),
        "scales": [
            {
                **CompetencyScaleResponse.model_validate(item).model_dump(),
                "levels": [
                    CompetencyLevelResponse.model_validate(level).model_dump()
                    for level in db.query(CompetencyLevel).filter(
                        CompetencyLevel.scale_id == item.id
                    ).order_by(CompetencyLevel.order_index).all()
                ],
            }
            for item in scales
        ],
        "competencies": [
            {
                **FrameworkCompetencyResponse.model_validate(item).model_dump(),
                "level_definitions": [
                    {
                        "level_id": definition.level_id,
                        "level_code": db.query(CompetencyLevel.level_code).filter(
                            CompetencyLevel.id == definition.level_id
                        ).scalar(),
                        "definition": definition.definition,
                        "definition_complete": definition.definition_complete,
                        "source_sheet": definition.source_sheet,
                        "source_row": definition.source_row,
                        "source_column": definition.source_column,
                    }
                    for definition in db.query(CompetencyLevelDefinition).filter(
                        CompetencyLevelDefinition.competency_id == item.id
                    ).order_by(CompetencyLevelDefinition.level_id).all()
                ],
                "topics": [
                    CompetencyTopicResponse.model_validate(topic).model_dump()
                    for topic in db.query(CompetencyTopic).filter(
                        CompetencyTopic.competency_id == item.id
                    ).order_by(CompetencyTopic.id).all()
                ],
            }
            for item in competencies
        ],
        "career_tracks": [
            {
                "id": track.id,
                "track_name": track.track_name,
                "description": track.description,
                "rule_status": track.rule_status,
                "source_sheet": track.source_sheet,
                "source_row": track.source_row,
                "core_points_threshold": track.core_points_threshold,
                "core_rule_enabled": track.core_rule_enabled,
                "experience_overlap_rule_enabled": (
                    track.experience_overlap_rule_enabled
                ),
                "requirements": [
                    CareerTrackRequirementResponse.model_validate(requirement).model_dump()
                    for requirement in db.query(CareerTrackRequirement).filter(
                        CareerTrackRequirement.track_id == track.id,
                        CareerTrackRequirement.company_id == context.company_id,
                    ).all()
                ],
            }
            for track in tracks
        ],
        "profiles": [
            {
                "id": profile.id,
                "profile_name": profile.profile_name,
                "competency_ids": [
                    row.competency_id
                    for row in db.query(CompetencyProfileCompetency).filter(
                        CompetencyProfileCompetency.profile_id == profile.id,
                        CompetencyProfileCompetency.company_id == context.company_id,
                    ).all()
                ],
                "requirements": [
                    {
                        "id": requirement.id,
                        "competency_id": requirement.competency_id,
                        "minimum_level_id": requirement.minimum_level_id,
                        "minimum_level_code": db.query(
                            CompetencyLevel.level_code
                        ).filter(
                            CompetencyLevel.id == requirement.minimum_level_id
                        ).scalar(),
                        "source_sheet": requirement.source_sheet,
                        "source_row": requirement.source_row,
                        "is_enabled": requirement.is_enabled,
                    }
                    for requirement in db.query(
                        CompetencyProfileRequirement
                    ).filter(
                        CompetencyProfileRequirement.profile_id == profile.id,
                        CompetencyProfileRequirement.company_id == context.company_id,
                    ).all()
                ],
            }
            for profile in profiles
        ],
    }


@router.post(
    "/{framework_id}/scales",
    response_model=CompetencyScaleResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_scale(
    framework_id: int,
    data: CompetencyScaleCreate,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    _draft_framework(db, context.company_id, framework_id)
    scale = CompetencyScale(
        framework_version_id=framework_id,
        **data.model_dump(),
    )
    db.add(scale)
    _conflict_on_commit(db, "A scale of this type already exists for this version.")
    db.refresh(scale)
    return scale


@router.post(
    "/{framework_id}/scales/{scale_id}/levels",
    response_model=CompetencyLevelResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_level(
    framework_id: int,
    scale_id: int,
    data: CompetencyLevelCreate,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    _draft_framework(db, context.company_id, framework_id)
    _scale(db, framework_id, scale_id)
    level = CompetencyLevel(scale_id=scale_id, **data.model_dump())
    db.add(level)
    _conflict_on_commit(db, "This level code or order already exists in the scale.")
    db.refresh(level)
    return level


@router.post(
    "/{framework_id}/competencies",
    response_model=FrameworkCompetencyResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_competency(
    framework_id: int,
    data: FrameworkCompetencyCreate,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    _draft_framework(db, context.company_id, framework_id)
    scale = _scale(db, framework_id, data.scale_id)
    if scale.scale_kind != data.competency_kind:
        raise HTTPException(422, "Competency and proficiency scale kinds must match.")
    if data.global_skill_id is not None:
        exists = db.query(Skill.skill_id).filter(
            Skill.skill_id == data.global_skill_id
        ).first()
        if exists is None:
            raise HTTPException(404, "Shared catalogue skill not found.")
    if data.owner_employee_id is not None:
        ensure_employee_access(context, db, data.owner_employee_id)
    competency = FrameworkCompetency(
        framework_version_id=framework_id,
        company_id=context.company_id,
        **data.model_dump(),
    )
    db.add(competency)
    _conflict_on_commit(db, "This competency already exists in this version.")
    db.refresh(competency)
    return competency


@router.patch(
    "/{framework_id}/competencies/{competency_id}/owner"
)
def reconcile_competency_owner(
    framework_id: int,
    competency_id: int,
    data: CompetencyOwnerReconciliation,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    _draft_framework(db, context.company_id, framework_id)
    competency = _competency(
        db, context.company_id, framework_id, competency_id
    )
    employee = db.query(Employee).filter(
        Employee.id == data.employee_id,
        Employee.company_id == context.company_id,
    ).first()
    if employee is None:
        raise HTTPException(404, "Skill owner must be an employee in this company.")
    competency.owner_employee_id = employee.id
    db.commit()
    db.refresh(competency)
    return {
        "competency_id": competency.id,
        "owner_employee_id": competency.owner_employee_id,
        "owner_source": competency.owner_source,
    }


@router.post(
    "/{framework_id}/competencies/{competency_id}/topics",
    response_model=CompetencyTopicResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_topic(
    framework_id: int,
    competency_id: int,
    data: CompetencyTopicCreate,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    _draft_framework(db, context.company_id, framework_id)
    _competency(db, context.company_id, framework_id, competency_id)
    entry_key = data.source_entry_key or hashlib.sha256(
        (
            f"{competency_id}|{data.source_sheet or ''}|"
            f"{data.source_row or ''}|{data.topic_name.strip()}"
        ).encode("utf-8")
    ).hexdigest()
    topic = CompetencyTopic(
        competency_id=competency_id,
        source_entry_key=entry_key,
        **data.model_dump(exclude={"source_entry_key"}),
    )
    db.add(topic)
    _conflict_on_commit(db, "This source topic entry is already present.")
    db.refresh(topic)
    return topic


@router.post(
    "/{framework_id}/career-tracks",
    status_code=status.HTTP_201_CREATED,
)
def create_career_track(
    framework_id: int,
    data: CareerTrackCreate,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    _draft_framework(db, context.company_id, framework_id)
    track = CareerTrack(
        framework_version_id=framework_id,
        company_id=context.company_id,
        **data.model_dump(),
    )
    db.add(track)
    _conflict_on_commit(db, "This career track already exists in this version.")
    db.refresh(track)
    return {
        "id": track.id,
        "track_name": track.track_name,
        "rule_status": track.rule_status,
        "core_rule_enabled": track.core_rule_enabled,
        "experience_overlap_rule_enabled": track.experience_overlap_rule_enabled,
    }


@router.post(
    "/{framework_id}/career-tracks/{track_id}/requirements",
    response_model=CareerTrackRequirementResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_career_track_requirement(
    framework_id: int,
    track_id: int,
    data: CareerTrackRequirementCreate,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    framework = _draft_framework(db, context.company_id, framework_id)
    track = db.query(CareerTrack).filter(
        CareerTrack.id == track_id,
        CareerTrack.framework_version_id == framework.id,
        CareerTrack.company_id == context.company_id,
    ).first()
    if track is None:
        raise HTTPException(404, "Career track not found.")
    competency = _competency(
        db, context.company_id, framework_id, data.competency_id
    )
    level = db.query(CompetencyLevel).join(
        CompetencyScale, CompetencyLevel.scale_id == CompetencyScale.id
    ).filter(
        CompetencyLevel.id == data.minimum_level_id,
        CompetencyScale.id == competency.scale_id,
        CompetencyScale.framework_version_id == framework_id,
    ).first()
    if level is None:
        raise HTTPException(422, "Requirement level must belong to this competency's scale.")
    definition = db.query(CompetencyLevelDefinition).filter(
        CompetencyLevelDefinition.competency_id == competency.id,
        CompetencyLevelDefinition.level_id == level.id,
    ).first()
    complete = (
        definition.definition_complete
        if definition is not None
        else level.definition_complete
    )
    requirement = CareerTrackRequirement(
        company_id=context.company_id,
        track_id=track_id,
        is_enabled=data.is_enabled and complete,
        **data.model_dump(exclude={"is_enabled"}),
    )
    db.add(requirement)
    _conflict_on_commit(db, "This competency is already required by this track.")
    db.refresh(requirement)
    return requirement


@router.post(
    "/{framework_id}/profiles",
    status_code=status.HTTP_201_CREATED,
)
def create_competency_profile(
    framework_id: int,
    data: CompetencyProfileCreate,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    _draft_framework(db, context.company_id, framework_id)
    competencies = db.query(FrameworkCompetency).filter(
        FrameworkCompetency.framework_version_id == framework_id,
        FrameworkCompetency.company_id == context.company_id,
        FrameworkCompetency.id.in_(set(data.competency_ids)),
    ).all()
    if len(competencies) != len(set(data.competency_ids)):
        raise HTTPException(422, "All profile competencies must be in this version.")
    profile = CompetencyProfile(
        framework_version_id=framework_id,
        company_id=context.company_id,
        profile_name=data.profile_name,
    )
    db.add(profile)
    db.flush()
    db.add_all([
        CompetencyProfileCompetency(
            company_id=context.company_id,
            profile_id=profile.id,
            competency_id=competency_id,
        )
        for competency_id in sorted(set(data.competency_ids))
    ])
    _conflict_on_commit(db, "This profile or one of its competency links already exists.")
    db.refresh(profile)
    return {
        "id": profile.id,
        "profile_name": profile.profile_name,
        "competency_ids": sorted(set(data.competency_ids)),
    }


@router.post(
    "/{framework_id}/assessor-authorizations",
    status_code=status.HTTP_201_CREATED,
)
def create_assessor_authorization(
    framework_id: int,
    data: AssessorAuthorizationCreate,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    _draft_framework(db, context.company_id, framework_id)
    competency = None
    if data.competency_id is not None:
        competency = _competency(
            db, context.company_id, framework_id, data.competency_id
        )
    profile = None
    if data.profile_id is not None:
        profile = db.query(CompetencyProfile).filter(
            CompetencyProfile.id == data.profile_id,
            CompetencyProfile.company_id == context.company_id,
            CompetencyProfile.framework_version_id == framework_id,
        ).first()
        if profile is None:
            raise HTTPException(404, "Assessor profile not found.")
    if data.assessor_user_id is not None:
        user = db.query(User).join(
            UserCompanyRole, UserCompanyRole.user_id == User.user_id
        ).filter(
            User.user_id == data.assessor_user_id,
            User.is_active.is_(True),
            UserCompanyRole.company_id == context.company_id,
            UserCompanyRole.is_active.is_(True),
        ).first()
        if user is None:
            raise HTTPException(422, "Assessor must have an active membership in this company.")
    maximum_level = None
    if data.maximum_level_id is not None:
        maximum_level = db.query(CompetencyLevel).join(
            CompetencyScale, CompetencyLevel.scale_id == CompetencyScale.id
        ).filter(
            CompetencyLevel.id == data.maximum_level_id,
            CompetencyScale.framework_version_id == framework_id,
        ).first()
        if maximum_level is None:
            raise HTTPException(422, "Maximum level must belong to this framework version.")
        if competency is not None and maximum_level.scale_id != competency.scale_id:
            raise HTTPException(422, "Maximum level must use the authorized competency's scale.")
        if profile is not None:
            profile_scales = {
                row[0]
                for row in db.query(FrameworkCompetency.scale_id).join(
                    CompetencyProfileCompetency,
                    CompetencyProfileCompetency.competency_id
                    == FrameworkCompetency.id,
                ).filter(
                    CompetencyProfileCompetency.profile_id == profile.id
                ).all()
            }
            if profile_scales and profile_scales != {maximum_level.scale_id}:
                raise HTTPException(
                    422,
                    "A profile authorization requires one shared proficiency scale.",
                )
    authorization = AssessorAuthorization(
        company_id=context.company_id,
        framework_version_id=framework_id,
        assessor_user_id=data.assessor_user_id,
        competency_id=data.competency_id,
        profile_id=data.profile_id,
        profile_name=profile.profile_name if profile else None,
        maximum_level_id=data.maximum_level_id,
        assessor_name_source=data.assessor_name_source,
        source_sheet=data.source_sheet,
        source_row=data.source_row,
        authorization_status="Pending Review",
        is_active=False,
    )
    db.add(authorization)
    _conflict_on_commit(db, "Unable to create assessor authorization.")
    db.refresh(authorization)
    return {
        "id": authorization.id,
        "assessor_user_id": authorization.assessor_user_id,
        "assessor_name_source": authorization.assessor_name_source,
        "competency_id": authorization.competency_id,
        "profile_id": authorization.profile_id,
        "maximum_level_id": authorization.maximum_level_id,
        "authorization_status": authorization.authorization_status,
        "is_active": authorization.is_active,
    }


@router.get("/{framework_id}/assessor-authorizations")
def list_assessor_authorizations(
    framework_id: int,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    _framework(db, context.company_id, framework_id)
    rows = db.query(AssessorAuthorization).filter(
        AssessorAuthorization.company_id == context.company_id,
        AssessorAuthorization.framework_version_id == framework_id,
    ).order_by(AssessorAuthorization.id).all()
    return [
        {
            "id": row.id,
            "assessor_user_id": row.assessor_user_id,
            "assessor_name_source": row.assessor_name_source,
            "competency_id": row.competency_id,
            "profile_id": row.profile_id,
            "profile_name": row.profile_name,
            "maximum_level_id": row.maximum_level_id,
            "authorization_status": row.authorization_status,
            "is_active": row.is_active,
            "effective_from": row.effective_from,
            "effective_to": row.effective_to,
        }
        for row in rows
    ]


@router.patch(
    "/{framework_id}/assessor-authorizations/{authorization_id}/reconcile"
)
def reconcile_assessor_authorization(
    framework_id: int,
    authorization_id: int,
    data: AssessorAuthorizationReconciliation,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    _draft_framework(db, context.company_id, framework_id)
    row = db.query(AssessorAuthorization).filter(
        AssessorAuthorization.id == authorization_id,
        AssessorAuthorization.company_id == context.company_id,
        AssessorAuthorization.framework_version_id == framework_id,
    ).first()
    if row is None:
        raise HTTPException(404, "Assessor authorization not found.")
    if row.authorization_status != "Pending Review":
        raise HTTPException(409, "Only pending assessor authorizations can be reconciled.")
    user = db.query(User).join(
        UserCompanyRole, UserCompanyRole.user_id == User.user_id
    ).filter(
        User.user_id == data.assessor_user_id,
        User.is_active.is_(True),
        UserCompanyRole.company_id == context.company_id,
        UserCompanyRole.is_active.is_(True),
    ).first()
    if user is None:
        raise HTTPException(
            422,
            "The linked assessor must have an active membership in this company.",
        )
    row.assessor_user_id = user.user_id
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "assessor_user_id": row.assessor_user_id,
        "authorization_status": row.authorization_status,
        "is_active": row.is_active,
    }


@router.put(
    "/{framework_id}/assessor-authorizations/{authorization_id}/review"
)
def review_assessor_authorization(
    framework_id: int,
    authorization_id: int,
    data: AssessorAuthorizationReview,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    _framework(db, context.company_id, framework_id)
    row = db.query(AssessorAuthorization).filter(
        AssessorAuthorization.id == authorization_id,
        AssessorAuthorization.company_id == context.company_id,
        AssessorAuthorization.framework_version_id == framework_id,
    ).first()
    if row is None:
        raise HTTPException(404, "Assessor authorization not found.")
    if row.authorization_status != "Pending Review":
        raise HTTPException(409, "Only pending assessor authorizations can be reviewed.")
    if data.authorization_status == "Approved":
        if row.assessor_user_id is None or row.maximum_level_id is None:
            raise HTTPException(
                422,
                "Authorization requires a linked assessor and a maximum level before approval.",
            )
        if row.competency_id is None:
            member_count = db.query(CompetencyProfileCompetency.id).filter(
                CompetencyProfileCompetency.profile_id == row.profile_id,
                CompetencyProfileCompetency.company_id == context.company_id,
            ).count()
            if member_count == 0:
                raise HTTPException(
                    422,
                    "A profile must contain reviewed competency links before approval.",
                )
    row.authorization_status = data.authorization_status
    row.is_active = data.authorization_status == "Approved"
    row.reviewed_by_user_id = context.user.user_id
    row.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "authorization_status": row.authorization_status,
        "is_active": row.is_active,
        "reviewed_by_user_id": row.reviewed_by_user_id,
    }


@router.post("/{framework_id}/publish", response_model=FrameworkVersionResponse)
def publish_framework_version(
    framework_id: int,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    framework = _draft_framework(db, context.company_id, framework_id)
    scales = db.query(CompetencyScale).filter(
        CompetencyScale.framework_version_id == framework_id
    ).all()
    if not scales:
        raise HTTPException(422, "Add at least one proficiency scale before publishing.")
    competencies = db.query(FrameworkCompetency).filter(
        FrameworkCompetency.framework_version_id == framework_id,
        FrameworkCompetency.company_id == context.company_id,
    ).all()
    if not competencies:
        raise HTTPException(422, "Add at least one competency before publishing.")
    for competency in competencies:
        scale = next((item for item in scales if item.id == competency.scale_id), None)
        if scale is None or scale.scale_kind != competency.competency_kind:
            raise HTTPException(422, "Every competency must use a matching framework scale.")
        level_count = db.query(CompetencyLevel.id).filter(
            CompetencyLevel.scale_id == scale.id
        ).count()
        if level_count == 0:
            raise HTTPException(422, "Every competency scale must contain levels.")
    framework.status = "Published"
    framework.published_by_user_id = context.user.user_id
    framework.published_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(framework)
    return framework


@router.post("/assignments", status_code=status.HTTP_201_CREATED)
def assign_employee_career_track(
    data: CareerTrackAssignmentCreate,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    employee = ensure_employee_access(context, db, data.employee_id)
    track = db.query(CareerTrack).filter(
        CareerTrack.id == data.track_id,
        CareerTrack.company_id == context.company_id,
    ).first()
    if track is None:
        raise HTTPException(404, "Career track not found in this company.")
    framework = _framework(db, context.company_id, track.framework_version_id)
    if framework.status != "Published":
        raise HTTPException(409, "Only published framework tracks can be assigned.")
    assignment = EmployeeCareerTrack(
        company_id=context.company_id,
        employee_id=employee.id,
        track_id=track.id,
        effective_from=data.effective_from,
        effective_to=data.effective_to,
    )
    db.add(assignment)
    db.commit()
    db.refresh(assignment)
    return {
        "id": assignment.id,
        "company_id": assignment.company_id,
        "employee_id": assignment.employee_id,
        "track_id": assignment.track_id,
        "effective_from": assignment.effective_from,
        "effective_to": assignment.effective_to,
        "status": assignment.status,
    }
