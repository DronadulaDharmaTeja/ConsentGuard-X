"""A bounded planning graph. No credentials, payloads, results or persistence in the graph."""
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from . import llama


class State(TypedDict, total=False):
    purpose: str
    options: list[str]
    action: str
    outcome: str


def propose(state: State):
    return {"action": llama.propose(state["purpose"], state["options"])}


def validate(state: State):
    choice = state["action"]
    if choice == "stop":
        return {"outcome": "stopped"}
    if type(choice) is not str or choice not in state["options"]:
        raise llama.InvalidProposal()
    return {"outcome": "needs_consent"}


builder = StateGraph(State)
builder.add_node("propose", propose)
builder.add_node("validate", validate)
builder.add_edge(START, "propose")
builder.add_edge("propose", "validate")
builder.add_edge("validate", END)
planner = builder.compile()


def plan(purpose, options):
    with tracing_context(enabled=False):
        return planner.invoke({"purpose": purpose, "options": options}, {"recursion_limit": 4})

