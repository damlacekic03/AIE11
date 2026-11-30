"""Stage 3: the agent loop, built from scratch with LangGraph.

YOUR CODE GOES HERE. `should_continue` and `build_agent_graph` raise NotImplementedError.

This is the Session 4 notebook, Task 2 and Task 5 — the ReAct loop as an explicit graph.
`AgentState`, the system prompt, and the model name are given. The two things you write are
the router (the one real decision in any agent) and the graph that wires it together.
"""

from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, SystemMessage, ToolMessage
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from langchain_openai import ChatOpenAI
from langgraph.graph.message import add_messages
from langgraph.graph import END, START, StateGraph
from .index import CHAT_MODEL
from langgraph.prebuilt import ToolNode

SYSTEM_PROMPT = (
    """You are a movie-notes assistant. Your knowledge base is personal film list:
ratings, watchlist, taste profile, and short notes.
- If the notes don't cover a fact (rating, whether a title is on the list), say so
  honestly. Do not invent the missing fact.
- Call at most one tool, then answer.
- For math, greetings, or general chat, answer directly and do not search.
- Answer in a short natural paragraph. Do not dump Status/IMDb/Best for as a checklist
  unless the user asked for that."""
)


class AgentState(TypedDict):
    """The agent's whole memory: a list of messages, appended to as it loops."""

    messages: Annotated[list[BaseMessage], add_messages]
    tool_calls: int


def _tool_call_count(state: AgentState) -> int:
    return sum(isinstance(m, ToolMessage) for m in state["messages"])


def should_continue(state: AgentState) -> Literal["tools", "end"]:
    """Route to the tools node if the model requested a tool; otherwise finish.

    Returns:
        "tools" if the last message has tool calls, "end" otherwise.

    This function is the decision `create_agent` made for you in Session 3. Look at the last
    message in `state["messages"]` and check its `.tool_calls`.
    """
    if _tool_call_count(state) >= 1:
        return "end"
    last_message = state["messages"][-1]
    if isinstance(last_message, AIMessage) and last_message.tool_calls:
        return "tools"

    return "end"


def build_agent_graph(tools: list[BaseTool]) -> Runnable:
    """Wire the ReAct loop and compile it.

    Args:
        tools: the tools the agent may call. `service.build_agent` passes the movie-notes search
            tool from tools.make_search_tool(), plus the optional web search tool when a
            `TAVILY_API_KEY` is set. You don't special-case them — bind and route the whole list.

    Returns:
        A compiled LangGraph you can `.invoke({"messages": [...]})`.

    The recipe, straight from Session 4 Task 2 (steps 1-4) — note it binds a *list* of tools,
    exactly like the notebook's `rag_tools`:
      1. Build the model and bind the tools:
             llm = ChatOpenAI(model=CHAT_MODEL, temperature=0)
             llm_with_tools = llm.bind_tools(tools)
      2. Define the agent node — a function that prepends SystemMessage(SYSTEM_PROMPT) to
         state["messages"], calls llm_with_tools, and returns {"messages": [response]}.
      3. Make the tools node with `ToolNode(tools)`.
      4. Build a StateGraph(AgentState): add "agent" and "tools" nodes, edge START->agent,
         a conditional edge from "agent" using should_continue ({"tools": "tools", "end": END}),
         and an edge "tools"->"agent" (the loop). `.compile()` and return it.

    Hint: define the agent node as a closure *inside* this function so it can see
    `llm_with_tools`. That mirrors the notebook, where the node read a module-level binding.

    Guardrail worth knowing: a compiled graph takes a `recursion_limit` at invoke time, so a
    confused loop stops instead of running forever. Bounding it cleanly is a Step 4 option.
    """
    llm = ChatOpenAI(model=CHAT_MODEL, temperature=0)
    llm_with_tools = llm.bind_tools(tools)

    def agent_node(state: AgentState) -> dict:
        used = _tool_call_count(state)
        model = llm if used >= 1 else llm_with_tools
        messages = [SystemMessage(content=SYSTEM_PROMPT)] + list(state["messages"])
        response = model.invoke(messages)
        return {"messages": [response], "tool_calls": used}

    tool_node = ToolNode(tools)

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tool_node)

    graph.add_edge(START, "agent")
    graph.add_conditional_edges(
        "agent",
        should_continue,
        {"tools": "tools", "end": END},
    )
    graph.add_edge("tools", "agent")

    return graph.compile()
