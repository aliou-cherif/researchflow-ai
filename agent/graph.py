from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from .llm import GroqProvider
from .nodes import Nodes
from .state import ResearchState
from .tools import Corpus


def build_graph(saver: SqliteSaver, corpus: Corpus, provider: GroqProvider | None = None,
                setup_issue: str = ""):
    nodes = Nodes(corpus, provider, setup_issue)
    graph = StateGraph(ResearchState)
    graph.add_node("planner", nodes.planner)
    graph.add_node("researcher", nodes.researcher)
    graph.add_node("evaluator", nodes.evaluator)
    graph.add_node("responder", nodes.responder)
    graph.add_edge(START, "planner")
    graph.add_edge("planner", "researcher")
    graph.add_edge("researcher", "evaluator")
    graph.add_conditional_edges("evaluator", lambda state: state["route"],
                                {"researcher": "researcher", "responder": "responder"})
    graph.add_edge("responder", END)
    return graph.compile(checkpointer=saver)
