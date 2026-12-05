import json
from types import SimpleNamespace

import pytest

from backend.app.agents.tna.context import prepare_safe_tna_context
from backend.app.agents.tna.nodes import generate_tna_insights
from backend.app.agents.orchestrator import training_orchestrator
from backend.app.agents.course_recommendations import explain_recommendations


def _context():
    return prepare_safe_tna_context({
        "analysis_date": "2026-01-01",
        "summary": {
            "active_employees": 2,
            "confirmed_skill_gaps": 1,
            "assessments_needed": 1,
            "positions_without_approved_requirements": 1,
            "employees_without_approved_requirements": 1,
            "analysis_status": "incomplete",
        },
        "employee_analysis": [{"employee_name": "Private Name"}],
    })


def test_tna_agent_returns_only_selected_backend_grounded_findings(monkeypatch):
    context = _context()
    prompts = []

    def invoke(prompt):
        prompts.append(prompt)
        return SimpleNamespace(content=json.dumps({
            "finding_ids": ["confirmed_gaps", "requirement_coverage"],
            "action_ids": ["review_requirements", "review_gaps"],
        }))

    monkeypatch.setattr(
        "backend.app.agents.tna.nodes.get_llm",
        lambda: SimpleNamespace(invoke=invoke),
    )
    result = generate_tna_insights({"safe_context": context})
    assert result["status"] == "insights_generated"
    insights = result["ai_insights"]
    assert "1 confirmed skill gaps" in insights["key_findings"][0]["evidence"]
    assert "Positions without approved requirements: 1." in insights["key_findings"][1]["evidence"]
    assert "Employees without approved position requirements: 1." in insights["key_findings"][1]["evidence"]
    assert insights["suggested_skills_for_review"] == []
    assert "Private Name" not in prompts[0]
    assert "Private Name" not in json.dumps(insights)


@pytest.mark.parametrize("selection", [
    {"finding_ids": ["Employee Alice is incompetent"], "action_ids": []},
    {"finding_ids": ["confirmed_gaps"], "action_ids": [], "overall_summary": "Alice failed."},
    {"finding_ids": [{"finding": "Alice failed"}], "action_ids": []},
    {"finding_ids": [], "action_ids": ["invented_action"]},
    {"finding_ids": ["confirmed_gaps", "confirmed_gaps"], "action_ids": []},
])
def test_tna_agent_rejects_unsupported_or_malformed_claims(monkeypatch, selection):
    monkeypatch.setattr(
        "backend.app.agents.tna.nodes.get_llm",
        lambda: SimpleNamespace(
            invoke=lambda prompt: SimpleNamespace(content=json.dumps(selection))
        ),
    )
    result = generate_tna_insights({"safe_context": _context()})
    assert result["status"] == "failed"
    assert "ai_insights" not in result
    assert "Alice" not in result["error"]


def test_tna_agent_rejects_action_without_supporting_aggregate(monkeypatch):
    context = _context()
    context["summary"]["confirmed_skill_gaps"] = 0
    monkeypatch.setattr(
        "backend.app.agents.tna.nodes.get_llm",
        lambda: SimpleNamespace(invoke=lambda prompt: SimpleNamespace(
            content='{"finding_ids":[],"action_ids":["review_gaps"]}'
        )),
    )
    result = generate_tna_insights({"safe_context": context})
    assert result["status"] == "failed"
    assert "ai_insights" not in result


def test_orchestrator_explains_incomplete_framework_definitions(monkeypatch):
    prompts = []

    def invoke(prompt):
        prompts.append(prompt)
        return SimpleNamespace(content=json.dumps({
            "finding_ids": ["incomplete_definitions"],
            "action_ids": ["review_definitions"],
        }))

    monkeypatch.setattr(
        "backend.app.agents.tna.nodes.get_llm",
        lambda: SimpleNamespace(invoke=invoke),
    )
    result = training_orchestrator.invoke({
        "company_id": 1,
        "tna_analysis": {
            "summary": {
                "active_employees": 1,
                "analysis_status": "incomplete",
                "incomplete_requirements": 2,
            },
            "employee_analysis": [{"employee_name": "Private Name"}],
        },
        "safe_context": {},
        "ai_insights": {},
        "status": "started",
        "error": None,
    })

    assert result["status"] == "insights_generated"
    insights = result["ai_insights"]
    assert "2 employee-skill comparison(s)" in insights["key_findings"][0]["evidence"]
    assert insights["recommended_actions"][0]["priority"] == "High"
    assert any("zero confirmed gaps" in item for item in insights["data_limitations"])
    assert any("incomplete required or assessed" in item for item in insights["data_limitations"])
    assert "Private Name" not in prompts[0]


def test_orchestrator_preserves_agent_failure(monkeypatch):
    monkeypatch.setattr(
        "backend.app.agents.tna.nodes.get_llm",
        lambda: SimpleNamespace(invoke=lambda prompt: SimpleNamespace(content="invalid JSON")),
    )
    result = training_orchestrator.invoke({
        "company_id": 1,
        "tna_analysis": {"summary": {"analysis_status": "no_data"}},
        "safe_context": {},
        "ai_insights": {},
        "status": "started",
        "error": None,
    })

    assert result["status"] == "failed"
    assert result["error"]
    assert result["ai_insights"] == {}
    assert any("No active employees" in item for item in result["safe_context"]["data_limitations"])


def test_recommendation_guidance_sends_only_selected_course_and_skill_data(monkeypatch):
    prompts = []
    def invoke(prompt):
        prompts.append(prompt)
        return SimpleNamespace(content=json.dumps([
            {"reference": "2", "explanation": "Review this match first."},
            {"reference": "1", "explanation": "Review this match next."},
        ]))
    monkeypatch.setattr(
        "backend.app.agents.course_recommendations.get_llm",
        lambda: SimpleNamespace(invoke=invoke),
    )
    recommendations = [{
        "employee_id": 55, "employee_code": "PRIVATE-ID",
        "employee_name": "Private Name", "skill_name": "Example skill",
        "courses": [
            {"id": 101, "title": "Course A", "provider": "Private Provider", "duration_hours": 2},
            {"id": 102, "title": "Course B", "provider": None, "duration_hours": 3},
        ],
    }]
    result = explain_recommendations(recommendations, 55, [101, 102])
    assert [item["course_id"] for item in result] == [102, 101]
    assert "Example skill" in prompts[0] and "Course A" in prompts[0]
    assert all(value not in prompts[0] for value in ("Private Name", "PRIVATE-ID", "Private Provider", "101", "102"))
    assert result[0]["explanation"] == "Review this match first."


@pytest.mark.parametrize("response", [
    "not json",
    '[{"reference":"1","explanation":"ok"},{"reference":"1","explanation":"duplicate"}]',
    '[{"reference":"1","explanation":"ok"},{"reference":"3","explanation":"unknown"}]',
    '[{"reference":"1","explanation":"ok"}]',
    '[{"reference":"1","explanation":"ok"},{"reference":"2","explanation":""}]',
])
def test_recommendation_guidance_rejects_invalid_ai_output(monkeypatch, response):
    monkeypatch.setattr(
        "backend.app.agents.course_recommendations.get_llm",
        lambda: SimpleNamespace(invoke=lambda prompt: SimpleNamespace(content=response)),
    )
    recommendations = [{
        "employee_id": 1, "skill_name": "Skill",
        "courses": [
            {"id": 1, "title": "A", "duration_hours": 1},
            {"id": 2, "title": "B", "duration_hours": 1},
        ],
    }]
    with pytest.raises(ValueError):
        explain_recommendations(recommendations, 1, [1, 2])
