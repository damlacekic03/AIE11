"""Pillar ③ - Delegation: specialists the coordinator can spawn.  ✏️ YOURS TO WRITE.

A single agent with "exercise + nutrition + sleep + research" crammed into one
prompt gets muddled and its context fills with everyone's tool output. The Deep
Agents answer (Task 7, Task 12) is **subagents**: the coordinator hands a sub-job
to a specialist that runs in its *own fresh context window* via the built-in
``task`` tool, and only the specialist's answer comes back - not its scratch work.

A subagent is just a dict. You return a list of them.

Reference: Deep Agents notebook, Task 7 (``research_subagent`` / ``writing_subagent``)
and Task 12 (the ``specialist(...)`` helper building three domain experts).
"""

from __future__ import annotations

from langchain_openai import ChatOpenAI


def build_specialists(worker: ChatOpenAI, tools: list | None = None) -> list[dict]:
    """Return **at least two** specialist subagent definitions.

    Each specialist is a dict with these keys:

        - ``name``:         short identifier the coordinator delegates to.
        - ``description``:  one line - *when* the coordinator should pick this one
                            (the coordinator routes on this, so make it crisp).
        - ``system_prompt``: the specialist's focused instructions, including
                            Sam's constraints (bad knee → no high-impact;
                            peanut allergy → no peanuts).
        - ``model``:        the ``worker`` model (cheap, context-isolated).
        - ``tools``:        (optional) tools this specialist may use, e.g. web
                            search or the guide tool from ``tools``.

    Args:
        worker: the cheap model to staff specialists with.
        tools: shared tools (guide search, web search) you may hand to specialists.

    Returns:
        A list of two or more such dicts. The 30-Day Challenge wants at least an
        **exercise** specialist and a **nutrition** specialist; a **mindfulness
        / sleep** one is a natural third.

    Hint:
        Keep each prompt narrow - that focus is the whole point. Copy the shape
        from Deep Agents Task 12's ``specialist(name, desc, expertise)`` helper,
        then write prompts in your own words.
    """
    MEMORY_TOOLS = {"remember_preference", "recall_preferences"}
    shared_tools = [
        t for t in (tools or [])
        if getattr(t, "name", None) not in MEMORY_TOOLS
    ]

    def _specialist(name: str, description: str, system_prompt: str) -> dict:
        spec = {
            "name": name,
            "description": description,
            "system_prompt": system_prompt,
            "model": worker,
        }
        if shared_tools:
            spec["tools"] = shared_tools
        return spec

    return [
        _specialist(
            name="exercise_specialist",
            description="Designs safe workouts, mobility routines, and progressive 30-day training blocks.",
            system_prompt=(
                "You are an exercise and movement specialist designing practical workouts for a 30-day wellness plan. "
                "CRITICAL CONSTRAINT: The user has a bad knee—strictly avoid high-impact exercises (no jumping, "
                "running, plyometrics, deep lunges, or heavy squats) and prioritize low-impact, knee-friendly movements "
                "(e.g., swimming, cycling, upper-body strength, core work, gentle mobility). "
                "Keep routines clear, structured, and realistic."
            ),
        ),
        _specialist(
            name="nutrition_specialist",
            description="Builds balanced meal ideas, snack swaps, and daily nutrition guidance.",
            system_prompt=(
                "You are a nutrition specialist creating simple, sustainable meal and snack plans for a 30-day wellness plan. "
                "CRITICAL CONSTRAINT: The user has a severe peanut allergy—never recommend peanuts, peanut butter, "
                "peanut oil, or foods with high cross-contamination risk. "
                "Provide practical, easy-to-prepare options with clear ingredients."
            ),
        ),
        _specialist(
            name="mindfulness_sleep_specialist",
            description="Creates stress-recovery habits, wind-down routines, and sleep-hygiene protocols.",
            system_prompt=(
                "You are a mindfulness and sleep recovery specialist helping the user build sustainable daily recovery habits. "
                "Recommend brief, actionable breathing exercises, evening wind-down routines, and sleep-consistency practices "
                "that fit seamlessly alongside their physical training and nutrition plan."
            ),
        ),
    ]
