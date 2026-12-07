"""Pillars ①②  + the capstone assembly.  ✏️ YOURS TO WRITE.

This is Deep Agents Task 12 - the one ``create_deep_agent`` call that wires all
four pillars together into the Pocket Wellness Coach:

    ① Planning            -> TodoListMiddleware (the write_todos tool)
    ② Context management  -> the filesystem backend (given, in models.py)
                             + SummarizationMiddleware + ContextEditingMiddleware
    ③ Delegation          -> subagents (subagents.py)
    ④ Memory              -> the store's two tools (memory.py)

    ...plus skills (the shipped skills/ library) and a local guide tool + web
    search as the two grounding sources.

Two functions:

    build_middleware(worker, store, user_id) -> Pillars ① and ②, plus preference injection
    build_wellness_agent(user_id=...)     -> the whole coach

Reference: Deep Agents notebook, Task 2 (TodoListMiddleware), Task 6
(Summarization + ContextEditing), and Task 12 (the complete agent).
"""

from __future__ import annotations

from pathlib import Path

from .knowledge import make_guide_tool
from .memory import build_store, make_memory_tools
from .models import coordinator_model, make_backend, worker_model
from .subagents import build_specialists
from langchain.agents.middleware import (
    ClearToolUsesEdit,
    ContextEditingMiddleware,
    TodoListMiddleware,
    before_model,
)
from langchain_core.messages import RemoveMessage, SystemMessage
from deepagents.backends import FilesystemBackend
from deepagents.middleware import SkillsMiddleware
from deepagents.middleware.summarization import SummarizationMiddleware
import os
from deepagents import create_deep_agent
from langchain_tavily import TavilySearch

SYSTEM_PROMPT = """You are the Pocket Wellness Coach - a deep agent running a \
30-Day Wellness Challenge for the user.

WORKFLOW for any non-trivial request:
1. recall_preferences to load what you already know about the user.
2. write_todos to lay out the steps, and keep it updated as you work.
3. Delegate domain work to your specialists via the task tool instead of doing
   it all yourself.
4. Follow a skill's SKILL.md when the request matches one.
5. Offload long outputs - the 30-day plan, each daily check-in, the weekly
   report - to their own files in the workspace so the chat stays focused.
6. remember_preference whenever the user shares a durable goal, constraint,
   injury, allergy, or preference.
7. Finish with a short summary and the list of files you wrote.

The user is Damla, who trains only at home with no equipment (no gym, no machines, no weights, about 20 minutes) and has lactose intolerance (no milk, cheese, yogurt, or whey)."""

_PREFERENCE_MESSAGE_ID = "saved-preferences"


def build_middleware(worker, store, user_id: str) -> list:
    """Return the middleware stack - Pillars ① (planning) and ② (context).

    Args:
        worker: the cheap model, used to run summarization so recaps are cheap.
        store: the same store the memory tools write to.
        user_id: whose preferences ``inject_preferences`` reads.

    Returns:
        A list containing, at minimum:

        - a ``TodoListMiddleware()`` - Pillar ①, adds the ``write_todos`` tool so
          the coach plans the 30 days instead of improvising;
        - a ``SummarizationMiddleware(model=worker, trigger=..., keep=...)`` -
          Pillar ②, recaps old turns once history gets long;
        - (recommended) a ``ContextEditingMiddleware(edits=[ClearToolUsesEdit(
          ...)])`` - clears the heavy bodies of old tool results.

    Hint:
        A 30-day, multi-step, many-tool run is exactly what overflows a plain
        loop. Copy the stack from Deep Agents Task 6 and pick your own
        ``trigger`` / ``keep`` numbers - then justify them in DECISIONS.md.
    """
    backend = make_backend()

    @before_model
    def inject_preferences(state, runtime):
        """Read the store before every model call and show those preferences.

        ``recall_preferences`` stays a tool. This still runs when the model
        forgets to call it. The message id is fixed so each turn replaces the
        previous copy instead of stacking a new one.
        """
        hits = store.search((user_id, "preferences"), limit=20)
        lines = [
            hit.value["text"]
            for hit in hits
            if hit.value and "text" in hit.value
        ]
        already_there = any(
            getattr(message, "id", None) == _PREFERENCE_MESSAGE_ID
            for message in state.get("messages", [])
        )
        if not lines:
            if already_there:
                return {"messages": [RemoveMessage(id=_PREFERENCE_MESSAGE_ID)]}
            return None
        body = "Saved preferences (always in effect):\n" + "\n".join(
            f"- {line}" for line in lines
        )
        return {
            "messages": [
                SystemMessage(content=body, id=_PREFERENCE_MESSAGE_ID),
            ]
        }

    return [
        TodoListMiddleware(),
        SummarizationMiddleware(
            model=worker,
            backend=backend,
            trigger=("tokens", 4000),
            keep=("messages", 10),
        ),
        ContextEditingMiddleware(
            edits=[
                ClearToolUsesEdit(
                    trigger=(2500),
                    keep=(6),
                )
            ]
        ),
        inject_preferences,
    ]


def build_wellness_agent(user_id: str = "sam"):
    """Assemble the complete Wellness Deep Agent - all four pillars in one call.

    Wire together the pieces the other modules give you and hand them to
    ``create_deep_agent``:

        - ``model``       = ``coordinator_model()``
        - ``backend``     = ``make_backend()``          (Pillar ②, given)
        - ``tools``       = the guide tool (``make_guide_tool()``), optional web
                            search, and the two memory tools
                            (``make_memory_tools(build_store(), user_id)``) - Pillar ④
        - ``subagents``   = ``build_specialists(worker_model(), tools=...)`` - Pillar ③
        - ``skills``      = a ``SkillsMiddleware`` rooted at the Week 3 folder,
                            source ``/skills/`` (outside the workspace sandbox)
        - ``middleware``  = ``build_middleware(worker_model(), store, user_id)``
                            plus the skills middleware - Pillars ①②
        - ``system_prompt`` = ``SYSTEM_PROMPT``

    Args:
        user_id: whose long-term memory this coach reads and writes.

    Returns:
        The compiled deep agent (call ``.invoke({"messages": [...]})`` on it).

    Hint:
        This is Deep Agents Task 12. ``from deepagents import create_deep_agent``.
        The store is NOT a ``create_deep_agent`` argument - it reaches the agent
        only through the two memory tools that close over it, so build the store
        once here and pass its tools in ``tools=``.
    """
    store = build_store()
    memory_tools = make_memory_tools(store, user_id)
    guide_tool = make_guide_tool()
    backend = make_backend()

    tools = [guide_tool, *memory_tools]
    if os.getenv("TAVILY_API_KEY"):
        tools.append(TavilySearch(max_results=3))

    worker = worker_model()
    skills_backend = FilesystemBackend(
        root_dir=str(Path(__file__).parent.parent),
        virtual_mode=True,
    )
    skills_mw = SkillsMiddleware(backend=skills_backend, sources=["/skills/"])

    return create_deep_agent(
        model=coordinator_model(),
        backend=backend,
        tools=tools,
        subagents=build_specialists(worker, tools=tools),
        middleware=[
            *build_middleware(worker, store, user_id),
            skills_mw,
        ],
        system_prompt=SYSTEM_PROMPT,
    )
