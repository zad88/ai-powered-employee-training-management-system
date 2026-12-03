def test_esco_routes_and_models_are_not_active():
    from backend.app.db.base import Base
    from backend.app.main import app
    from backend.app.schemas.skill import SkillCreate, SkillResponse, SkillUpdate

    route_paths = set(app.openapi()["paths"])
    assert not any(
        path.startswith(("/esco-occupations", "/company-esco-mappings"))
        for path in route_paths
    )
    assert any(
        path.startswith("/competency-frameworks")
        for path in route_paths
    )

    table_names = set(Base.metadata.tables)
    assert "framework_competencies" in table_names
    assert not any(
        name.startswith(("esco_", "company_esco_"))
        for name in table_names
    )
    for schema in (SkillCreate, SkillUpdate, SkillResponse):
        assert "esco_concept_uri" not in schema.model_fields
        assert "alternative_labels" not in schema.model_fields
