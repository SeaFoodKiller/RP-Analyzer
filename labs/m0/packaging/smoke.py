"""Run with -I from a temporary directory outside the checkout."""

import sys
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path
from typing import NotRequired, TypedDict

from google import genai
import rp_analyzer_agent


class State(TypedDict):
    expected: str
    actual: str
    difference: NotRequired[str]


def subtract(state):
    return {"difference": str(Decimal(state["expected"]) - Decimal(state["actual"]))}


def graph_smoke(expected, actual):
    from langchain_google_genai import ChatGoogleGenerativeAI
    from langgraph.graph import END, START, StateGraph

    builder = StateGraph(State)
    builder.add_node("subtract", subtract)
    builder.add_edge(START, "subtract")
    builder.add_edge("subtract", END)
    graph = builder.compile()
    for _ in range(2):
        result = graph.invoke({"expected": expected, "actual": actual})
        if result["difference"] != "50.00":
            raise SystemExit("Unexpected graph output")
    print("M0-04-GRAPH", version("langgraph"), ChatGoogleGenerativeAI.__name__,
          version("langchain-google-genai"), "2/2 difference=50.00")


for module in (rp_analyzer_agent, genai):
    if not Path(module.__file__).resolve().is_relative_to(sys.prefix):
        raise SystemExit("Import outside fresh environment")

if len(sys.argv) == 1:
    print("M0-04-BASE installed project and google-genai", version("google-genai"))
else:
    graph_smoke(*sys.argv[1:])
