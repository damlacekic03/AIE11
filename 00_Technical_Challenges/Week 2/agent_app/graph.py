"""Stage 3: the agent loop, built from scratch with LangGraph.

YOUR CODE GOES HERE. `should_continue` and `build_agent_graph` raise NotImplementedError.

This is the Session 4 notebook, Task 2 and Task 5 — the ReAct loop as an explicit graph.
`AgentState`, the system prompt, and the model name are given. The two things you write are
the router (the one real decision in any agent) and the graph that wires it together.
"""

from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from langchain_openai import ChatOpenAI
from langgraph import graph
from langgraph.graph.message import add_messages
from langgraph.graph import END, START, StateGraph
from langchain_core.messages import SystemMessage
from .index import CHAT_MODEL
from langgraph.prebuilt import ToolNode

SYSTEM_PROMPT = (
    """You are a movie-notes assistant. Your knowledge base is Damla's personal film list:
ratings, watchlist, taste profile, and short notes.
Tool choice:
- Call search_movie_notes for Damla's personal list: ratings, watchlist, taste,
  "what did I say about X", films in my notes, recommendations based on my notes.
- Call tavily_search for general / public facts that are not in the personal notes
  (e.g. Oscar winners, current news, critics, titles not on my list). Do NOT call
  search_movie_notes first for those — go straight to tavily_search when available.
- If the user wants a film that is NOT already in the notes, use tavily_search for a
  fresh title. Never invent titles from memory when tavily_search is available.
- If notes don't cover a personal fact, say so honestly.
- For math, greetings, or general chat, answer directly and do not search.
Answer in a short natural paragraph. Do not dump Status/IMDb/Best for as a checklist
unless the user asked for that."""
)

MOVIE_TOOL = "search_movie_notes"
WEB_TOOL = "tavily_search"


class AgentState(TypedDict):
    """The agent's whole memory: a list of messages, appended to as it loops."""

    messages: Annotated[list[BaseMessage], add_messages]
    notes_searches: int
    web_searches: int

def count_tools(state: AgentState) -> dict:
    notes = web = 0
    for msg in state["messages"]:
        if isinstance(msg, ToolMessage):
            if msg.name == MOVIE_TOOL:
                notes += 1
            elif msg.name == WEB_TOOL:
                web += 1
    return {"notes_searches": notes, "web_searches": web}

def should_continue(state: AgentState) -> Literal["tools", "end"]:
    """Route to the tools node if the model requested a tool; otherwise finish.

    Returns:
        "tools" if the last message has tool calls, "end" otherwise.

    This function is the decision `create_agent` made for you in Session 3. Look at the last
    message in `state["messages"]` and check its `.tool_calls`.
    """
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
    notes_tool = next(t for t in tools if t.name == MOVIE_TOOL)
    web_tool = next((t for t in tools if t.name == WEB_TOOL), None)

    def agent_node(state: AgentState) -> dict:
        notes_n = state.get("notes_searches", 0)
        web_n = state.get("web_searches", 0)
        if notes_n == 0:
            allowed = [notes_tool, web_tool] if web_tool else [notes_tool]
        elif web_tool is not None and web_n == 0:
            allowed = [notes_tool, web_tool]
        else:
            allowed = [notes_tool]
        llm_now = llm.bind_tools(allowed)
        messages = [SystemMessage(content=SYSTEM_PROMPT)] + list(state["messages"])
        return {"messages": [llm_now.invoke(messages)]}

    tool_node = ToolNode(tools)

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tool_node)
    graph.add_node("count_tools", count_tools)


    graph.add_edge(START, "agent")
    graph.add_conditional_edges(
        "agent",
        should_continue,
        {"tools": "tools", "end": END},
    )
    graph.add_edge("tools", "count_tools")
    graph.add_edge("count_tools", "agent")

    return graph.compile()
