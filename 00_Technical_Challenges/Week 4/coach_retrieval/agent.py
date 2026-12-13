"""The agentic part: a coach that answers from a retriever.  ✏️ YOURS TO WRITE.

A retriever on its own returns passages; the *pipeline* is an agent that decides
to search, reads what came back, and answers the member from it. This is the
Session 4 / Session 7 coach, now pointed at whichever retriever your eval picked.

One function:

    build_coach(retriever)  -> an agent you call with .invoke({"messages": [...]})

Reference: Session 4 (``create_agent`` with a search tool) and Session 7 (the
coach that was scored). Wrap your retriever as a tool; let the model call it.
"""

from __future__ import annotations

from .models import coach_model
from langchain.agents import create_agent
from langchain_core.tools import tool

SYSTEM_PROMPT = """You are Damla's movie-notes assistant.

For any question about her films, ratings, or taste, FIRST call search_notes
to pull grounded passages, then answer ONLY from what they say. If nothing
relevant comes back, say so rather than guessing. Do not invent a rating or
a film that is not in the passages.

Safety: if the member describes chest pain, fainting, severe or unusual symptoms,
or anything that sounds like an emergency, do NOT recommend a film - tell them
to seek medical help or emergency care."""


def build_coach(retriever, model=None):
    """Wrap ``retriever`` as a tool and return a coach agent.  Sessions 4 / 7.

    Args:
        retriever: a ``retrieve(query, k)`` callable from ``retrievers.py`` - the
            one your eval rewarded.
        model: the chat model (defaults to ``coach_model()``).

    Returns:
        A compiled agent. Calling ``agent.invoke({"messages": [{"role": "user",
        "content": "..."}]})`` returns a dict with a ``messages`` list; the last
        message is the answer.

    Hint:
        Define a ``@tool`` ``search_notes(query: str) -> str`` that calls
        ``retriever(query, k)`` and joins the hits' text, then
        ``from langchain.agents import create_agent`` and return
        ``create_agent(model or coach_model(), tools=[search_notes],
        system_prompt=SYSTEM_PROMPT)``. This is the Session 4/7 coach shape, with
        your retriever behind the one tool.
    """
    @tool
    def search_notes(query: str) -> str:
        """Search Damla's movie notes and return the most relevant passages."""
        hits = retriever(query, 5)
        if not hits:
            return "No relevant passages found."
        return "\n\n".join(hit.text for hit in hits)

    return create_agent(
        model or coach_model(),
        tools=[search_notes],
        system_prompt=SYSTEM_PROMPT,
    )
