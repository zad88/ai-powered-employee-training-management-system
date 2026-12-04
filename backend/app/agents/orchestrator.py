from langgraph.graph import END, START, StateGraph

from backend.app.agents.course_recommendations import (
    CourseRecommendationState,
    recommend_courses,
)
from backend.app.agents.tna.graph import tna_graph
from backend.app.agents.tna.state import TNAAgentState
from backend.app.agents.training_planning import (
    TrainingPlanningState,
    prepare_draft_courses,
)


def build_training_orchestrator():
    workflow = StateGraph(TNAAgentState)
    workflow.add_node("training_needs", tna_graph)
    workflow.add_edge(START, "training_needs")
    workflow.add_edge("training_needs", END)
    return workflow.compile()


training_orchestrator = build_training_orchestrator()


def build_recommendation_orchestrator():
    workflow = StateGraph(CourseRecommendationState)
    workflow.add_node("course_recommendations", recommend_courses)
    workflow.add_edge(START, "course_recommendations")
    workflow.add_edge("course_recommendations", END)
    return workflow.compile()


recommendation_orchestrator = build_recommendation_orchestrator()


def build_planning_orchestrator():
    workflow = StateGraph(TrainingPlanningState)
    workflow.add_node("prepare_draft", prepare_draft_courses)
    workflow.add_edge(START, "prepare_draft")
    workflow.add_edge("prepare_draft", END)
    return workflow.compile()


planning_orchestrator = build_planning_orchestrator()
