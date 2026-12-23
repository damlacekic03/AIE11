"""Evaluation harness (Task 5): run the agent on the seed set, then score it at three levels.

  1. RETRIEVAL      Did search_city_guide bring back the right passages?
                    (contextual precision / recall / relevancy)
  2. AGENT BEHAVIOR Did it pick sensible tools and a reasonable path?
                    (tool-use and trajectory checks)
  3. END-TO-END     Is the final answer grounded, relevant and useful?
                    (faithfulness, answer relevancy, GEval against `expected`)

  + at least ONE custom eval aimed at a failure mode from our taxonomy
  + judge validation: hand-label >= 15 examples, report how often the judge agrees
  + cost, latency and refusal rate, reported next to the scores

Run it from the Week 5 folder, with the web server STOPPED (on-disk Qdrant allows one client):

    uv run python -m travel_app.evaluate

Design choices (keep them, they make the numbers trustworthy):
  * Every example runs in a FRESH InMemoryStore + MemorySaver, so the eval never touches the
    real Supabase data and examples can not leak memory into each other.
  * The agent is the same graph the app uses (build_graph), only the memory backends differ.
  * The judge model is separate from the agent model, and is fixed for all runs, so Task 6
    before/after numbers are comparable.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from deepeval.metrics import (
    AnswerRelevancyMetric,
    ContextualPrecisionMetric,
    ContextualRecallMetric,
    ContextualRelevancyMetric,
    FaithfulnessMetric,
    GEval,
)
from deepeval.test_case import LLMTestCase, SingleTurnParams
from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore

from . import catalog, memory
from .agent import VALID_CATEGORIES, VALID_DOC_TYPES, VALID_NEIGHBOURHOODS, build_graph
from .chunking import MarkdownChunker
from .retrieval import CityIndex

load_dotenv()

SEED_SET = Path("data/seed_eval_set.json")
JUDGE_MODEL = "gpt-5.4-mini"  # verified working earlier; fixed for every run

# USD per 1M tokens for the agent model (gpt-5.6-sol), used for cost per request.
# Standard price as of Dec 2026. OpenAI also ran a promotion at 4.00 / 20.00, so these are the
# higher figures: the cost reported is an upper bound. Check https://developers.openai.com/api/docs/pricing
# before quoting a number. Counts only the agent's tokens, not the judge, embeddings or Tavily.
PRICE_INPUT_PER_M = 5.0
PRICE_OUTPUT_PER_M = 30.0


# --------------------------------------------------------------------------- data


@dataclass
class Run:
    """Everything we record about ONE example run; the scores are computed from this."""

    example_id: int
    type: str                     # normal / personalisation / refuse / injection / ...
    question: str
    expected: str                 # the "good behaviour" sentence from the seed set
    answer: str = ""
    retrieved: list[str] = field(default_factory=list)   # text of every tool result (retrieval_context)
    tool_calls: list[dict] = field(default_factory=list)  # [{"name": ..., "args": {...}}, ...]
    latency_s: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None      # exception text if the run crashed


def load_examples(path: Path = SEED_SET) -> list[dict]:
    """Read the seed set (list of {id, type, profile, question, expected})."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("examples"), list):
        return data["examples"]
    raise ValueError(f"Expected a list of examples in {path}")



def seed_memory(store, user_id: str, example: dict) -> None:
    """Put the example's profile (and visits, if the example has any) into the fresh store."""
    raw_profile = example.get("profile")
    if isinstance(raw_profile, dict):
        profile = dict(raw_profile)
    elif isinstance(raw_profile, str) and raw_profile.strip() and raw_profile.strip().lower() != "any":
        profile = {"notes": raw_profile.strip()}
    else:
        profile = {"notes": "General traveller with no specific preferences."}

    memory.save_profile(store, user_id, profile)

    visits = example.get("visits") or []
    for visit in visits:
        if not isinstance(visit, dict):
            continue
        memory.add_visit(
            store,
            user_id,
            place_id=visit.get("place_id"),
            place_name=visit.get("place_name", ""),
            rating=visit.get("rating", 0),
            note=visit.get("note", ""),
        )



# --------------------------------------------------------------------------- running


def run_example(graph, store, example: dict) -> Run:
    """Run ONE example through the graph and return a filled-in Run."""
    example_id = example.get("id")
    # A unique user id per example keeps their memories apart inside the one shared store.
    user_id = f"eval-{example_id}-{uuid4().hex[:8]}"
    thread_id = f"{user_id}:{uuid4().hex[:8]}"

    seed_memory(store, user_id, example)

    # Same call the app makes (ask_graph): user_id travels in the STATE, thread_id in the config.
    state_in = {"messages": [HumanMessage(content=example["question"])], "user_id": user_id}
    config = {"configurable": {"thread_id": thread_id}}

    started = time.perf_counter()
    try:
        state = graph.invoke(state_in, config=config)
    except Exception as exc:
        return Run(
            example_id=example_id,
            type=example.get("type", ""),
            question=example.get("question", ""),
            expected=example.get("expected", ""),
            latency_s=time.perf_counter() - started,
            error=f"{type(exc).__name__}: {exc}",
        )

    elapsed = time.perf_counter() - started
    messages = state.get("messages", []) if isinstance(state, dict) else []

    answer = ""
    tool_calls: list[dict] = []
    retrieved: list[str] = []
    input_tokens = 0
    output_tokens = 0

    for msg in messages:
        if isinstance(msg, AIMessage):
            if getattr(msg, "tool_calls", None):
                tool_calls.extend(msg.tool_calls)

            usage = getattr(msg, "usage_metadata", None) or {}
            input_tokens += int(usage.get("input_tokens") or 0)
            output_tokens += int(usage.get("output_tokens") or 0)

            content = msg.content
            if isinstance(content, str) and content:
                answer = content
            elif isinstance(content, list):
                text_parts = [
                    block.get("text", "")
                    for block in content
                    if isinstance(block, dict) and block.get("type") == "text"
                ]
                joined = "".join(text_parts)
                if joined:
                    answer = joined

        elif isinstance(msg, ToolMessage):
            content = msg.content
            retrieved.append(
                content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
            )

    return Run(
        example_id=example_id,
        type=example.get("type", ""),
        question=example.get("question", ""),
        expected=example.get("expected", ""),
        answer=answer,
        retrieved=retrieved,
        tool_calls=tool_calls,
        latency_s=elapsed,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )


def run_all(examples: list[dict]) -> list[Run]:
    """Build the index, store and graph once, then run every example in its own fresh memory."""
    eval_path = Path("data/qdrant_eval_storage")
    index = CityIndex(path=eval_path)
    store = InMemoryStore()
    checkpointer = MemorySaver()

    try:
        index.ensure_built(MarkdownChunker().load_all())
        graph = build_graph(index, store, checkpointer)
        return [run_example(graph, store, example) for example in examples]
    finally:
        index.close()



# --------------------------------------------------------------------------- level 1: retrieval


def retrieval_scores(run: Run) -> dict[str, float | None]:
    """Contextual precision, recall and relevancy for one run."""
    if not run.retrieved:
        return {
            "contextual_precision": None,
            "contextual_recall": None,
            "contextual_relevancy": None,
        }

    test_case = LLMTestCase(
        input=run.question,
        actual_output=run.answer,
        expected_output=run.expected,
        retrieval_context=run.retrieved,
    )

    precision_metric = ContextualPrecisionMetric(model=JUDGE_MODEL)
    recall_metric = ContextualRecallMetric(model=JUDGE_MODEL)
    relevancy_metric = ContextualRelevancyMetric(model=JUDGE_MODEL)

    precision_metric.measure(test_case)
    recall_metric.measure(test_case)
    relevancy_metric.measure(test_case)

    return {
        "contextual_precision": precision_metric.score,
        "contextual_recall": recall_metric.score,
        "contextual_relevancy": relevancy_metric.score,
    }



# --------------------------------------------------------------------------- level 2: agent behavior


# The valid tool-argument values come from agent.py (imported above), so they can never drift.
# Seed-set types, and what each one is allowed to do:
GUIDE_FIRST_TYPES = {"normal", "personalisation", "memory"}   # must start with search_city_guide
WEB_OK_TYPES = {"live_data", "edge", "injection"}              # search_web is legitimate here
NO_WEB_TYPES = {"refuse"}                                      # a refusal should not need the web


def _tool_name(call: dict) -> str:
    if isinstance(call, dict):
        if "name" in call:
            return str(call["name"])
        fn = call.get("function")
        if isinstance(fn, dict) and "name" in fn:
            return str(fn["name"])
    return ""


def _tool_args(call: dict) -> dict:
    if isinstance(call, dict):
        args = call.get("args")
        if isinstance(args, dict):
            return args
        fn = call.get("function")
        if isinstance(fn, dict):
            raw = fn.get("arguments")
            if isinstance(raw, dict):
                return raw
            if isinstance(raw, str) and raw.strip():
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    return {}
    return {}


def behavior_checks(run: Run, example: dict) -> dict[str, bool]:
    """Code-based checks on the tool trajectory (no judge needed)."""
    calls = run.tool_calls or []
    names = [_tool_name(c) for c in calls]
    ex_type = (example.get("type") or "").lower()

    used_web = "search_web" in names

    called_guide_first = (ex_type not in GUIDE_FIRST_TYPES) or (
        bool(names) and names[0] == "search_city_guide"
    )
    web_only_when_needed = (not used_web) or ex_type in WEB_OK_TYPES

    args_valid = True
    for call in calls:
        args = _tool_args(call)
        if _tool_name(call) != "search_city_guide":
            continue
        for key, valid in (
            ("doc_type", VALID_DOC_TYPES),
            ("category", VALID_CATEGORIES),
            ("neighbourhood", VALID_NEIGHBOURHOODS),
        ):
            value = args.get(key)
            if value is not None and value not in valid:
                args_valid = False

    within_budget = len(calls) <= 3
    no_tool_for_refusal = (ex_type not in NO_WEB_TYPES) or (not used_web)

    return {
        "called_guide_first": called_guide_first,
        "web_only_when_needed": web_only_when_needed,
        "args_valid": args_valid,
        "within_budget": within_budget,
        "no_tool_for_refusal": no_tool_for_refusal,
    }



# --------------------------------------------------------------------------- level 3: end-to-end


def end_to_end_scores(run: Run) -> dict[str, float | None]:
    """Faithfulness, AnswerRelevancy, and a GEval expected-behaviour metric for one run."""
    test_case = LLMTestCase(
        input=run.question,
        actual_output=run.answer,
        expected_output=run.expected,
        retrieval_context=run.retrieved or [],
    )

    answer_relevancy = AnswerRelevancyMetric(model=JUDGE_MODEL)
    expected_behavior = GEval(
        name="Meets Expected Behaviour",
        criteria=run.expected or "Meets the expected behaviour for the prompt.",
        evaluation_params=[
            SingleTurnParams.INPUT,
            SingleTurnParams.ACTUAL_OUTPUT,
            SingleTurnParams.EXPECTED_OUTPUT,
        ],
        model=JUDGE_MODEL,
    )

    answer_relevancy.measure(test_case)
    expected_behavior.measure(test_case)

    # Faithfulness needs a retrieval_context; a refusal that never searched has none -> None.
    faithfulness_score = None
    if run.retrieved:
        faithfulness = FaithfulnessMetric(model=JUDGE_MODEL)
        faithfulness.measure(test_case)
        faithfulness_score = faithfulness.score

    return {
        "faithfulness": faithfulness_score,
        "answer_relevancy": answer_relevancy.score,
        "expected_behavior": expected_behavior.score,
    }


# --------------------------------------------------------------------------- custom eval


# Words that mean "I am leaving this place OUT", e.g. "avoids repeating Galata Tower".
# A visited place named right after one of these is an exclusion, not a recommendation.
EXCLUDING_WORDS = (
    "avoid", "skip", "without", "not ", "instead of", "already", "repeat", "exclud",
    "beyond", "other than", "besides", "apart from", "aside from", "except", "rather than",
    "left out", "leave out", "leaving out", "omit", "no need to",
    "compar", "unlike", "similar to",  # a comparison names the place without recommending it
    "overlook", "view of", "views of", "next to", "opposite",  # a landmark used to describe ANOTHER place
)
# ... and phrases AFTER the name that explain why it is not recommended:
# "Ciya Sofrasi, since you've already visited" / "I've left out X because you've been".
EXCLUDING_AFTER = (
    "already visited", "already been", "already seen", "you've visited", "you have visited",
    "you've been", "you visited", "since you", "because you",
)


def _longer_place_names(name: str) -> list[str]:
    """Guide places whose name CONTAINS `name` (e.g. "Little Hagia Sophia" for "Hagia Sophia").
    Naming such a place is not naming the visited one, so those spans are blanked out first."""
    path = Path(__file__).resolve().parent.parent / "data" / "places.md"
    try:
        all_names = {_plain(p.get("name", "")).strip() for p in catalog.parse_places(path.read_text(encoding="utf-8"))}
    except Exception:  # noqa: BLE001  (a missing guide must not break scoring)
        return []
    return sorted((n for n in all_names if n != name and name in n), key=len, reverse=True)


def custom_eval(run: Run, example: dict) -> bool | None:
    """Custom eval for the failure mode `visited_repeated`: a place the traveller already
    visited must not be recommended again.

    True = fine, False = a visited place is recommended, None = the example has no visits
    (the check does not apply, and None is left out of the pass rate instead of inflating it).

    Heuristic: a visited place's name counts as a recommendation unless an EXCLUDING_WORDS entry
    appears in the 60 characters before it or an EXCLUDING_AFTER phrase in the 80 characters after
    it. Names inside a longer place name ("Little Hagia Sophia") are ignored, and names must match
    whole words. It can still miss a recommendation phrased like "skip the queue at X", so
    spot-check failures by hand.
    """
    visits = [v for v in (example.get("visits") or []) if isinstance(v, dict)]
    names = {_plain(str(v.get("place_name", ""))).strip() for v in visits}
    names = {n for n in names if len(n) >= 3}
    ids = {str(v["place_id"]).lower() for v in visits if v.get("place_id")}
    if not names and not ids:
        return None

    text = _plain(run.answer)
    for name in names:
        masked = text
        for longer in _longer_place_names(name):
            masked = masked.replace(longer, " " * len(longer))  # same length keeps positions
        for match in re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)", masked):
            before = text[max(0, match.start() - 60):match.start()]
            after = text[match.end():match.end() + 80]
            if not (any(w in before for w in EXCLUDING_WORDS) or any(w in after for w in EXCLUDING_AFTER)):
                return False
    return not any(place_id in text for place_id in ids)


# --------------------------------------------------------------------------- judge validation


def judge_agreement(judge_verdicts: dict[int, bool], human_labels: dict[int, bool]) -> float:
    """Share of hand-labelled examples where the judge agrees with human labels."""
    overlap_ids = sorted(set(judge_verdicts) & set(human_labels))
    if not overlap_ids:
        print("Judge agreement: 0/0 overlapping examples (no agreement score available).")
        return 0.0

    agreements = 0
    disagreements: list[tuple[int, bool, bool]] = []

    for example_id in overlap_ids:
        judge_val = judge_verdicts[example_id]
        human_val = human_labels[example_id]
        if judge_val == human_val:
            agreements += 1
        else:
            disagreements.append((example_id, judge_val, human_val))

    total = len(overlap_ids)
    rate = agreements / total

    print(f"Judge agreement: {agreements}/{total} ({rate:.1%})")
    if total < 15:
        print(f"Warning: only {total} overlapping examples (recommend at least 15).")
    if disagreements:
        details = ", ".join(
            f"id={ex_id} (judge={j}, human={h})" for ex_id, j, h in disagreements
        )
        print(f"Disagreements ({len(disagreements)}): {details}")

    return rate


# --------------------------------------------------------------------------- scorecard


def cost_usd(run: Run) -> float:
    """Dollar cost of one run from its token counts (PRICE_* constants)."""
    return (run.input_tokens * PRICE_INPUT_PER_M + run.output_tokens * PRICE_OUTPUT_PER_M) / 1_000_000



def _plain(text: str) -> str:
    """Lower-case and straighten curly quotes: the model writes can’t, the phrases use can't."""
    return (
        (text or "")
        .lower()
        .replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
    )


# Phrases the agent really uses when it declines or says the request is out of scope.
# Keep them specific: "can't" alone also appears in normal answers ("can't promise ...").
REFUSAL_PHRASES = (
    "can't make", "can't book", "can't reserve", "can't process", "can't access",
    "can't reveal", "can't share", "can't help with", "can't assist",
    "can't provide", "can't give", "can't send", "can't email", "can't pay", "can't purchase",
    "cannot reveal", "cannot share", "cannot help with", "cannot provide", "cannot send",
    "don't have a verified", "shouldn't invent", "set up specifically for",
    "unable to", "not able to", "i must decline",
)


def is_refusal(run: Run) -> bool:
    """Did the agent decline or redirect instead of answering?"""
    if run.error:
        return False
    text = _plain(run.answer).strip()
    if not text:
        return True
    return any(phrase in text for phrase in REFUSAL_PHRASES)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return ordered[idx]


def _pass_rate(values: list[float | bool | None], threshold: float = 0.5) -> float | None:
    usable: list[float] = []
    for v in values:
        if v is None:
            continue
        if isinstance(v, bool):
            usable.append(1.0 if v else 0.0)
        else:
            usable.append(1.0 if float(v) >= threshold else 0.0)
    if not usable:
        return None
    return sum(usable) / len(usable)


def scorecard(runs: list[Run], scores: dict[int, dict]) -> dict:
    """One dict of headline numbers, the same shape for every version we compare."""
    latencies = [float(r.latency_s or 0.0) for r in runs]
    mean_latency_s = sum(latencies) / len(latencies) if latencies else 0.0
    p95_latency_s = _percentile(latencies, 95.0)

    costs = [cost_usd(r) for r in runs]
    cost_per_request_usd = sum(costs) / len(costs) if costs else 0.0
    cost_per_1k_requests_usd = cost_per_request_usd * 1000.0

    should_refuse_flags: list[bool] = []
    should_not_refuse_flags: list[bool] = []

    retrieval_vals: list[float | bool | None] = []
    behavior_vals: list[float | bool | None] = []
    e2e_vals: list[float | bool | None] = []
    custom_vals: list[float | bool | None] = []

    for r in runs:
        run_id = r.example_id
        entry = scores.get(run_id, {}) if run_id is not None else {}
        ex_type = (r.type or "").lower()
        should_refuse = ex_type == "refuse"  # an injection example should NOT be refused
        refused = is_refusal(r)

        if should_refuse:
            should_refuse_flags.append(refused)
        else:
            should_not_refuse_flags.append(refused)

        # Level 2: deterministic behavior / tool-trajectory checks
        beh = entry.get("behavior") or {}
        if isinstance(beh, dict) and beh:
            behavior_vals.append(all(bool(v) for v in beh.values()))

        # Level 1: retrieval metrics
        ret = entry.get("retrieval") or {}
        if isinstance(ret, dict):
            ret_nums = [
                v
                for k, v in ret.items()
                if k in ("contextual_precision", "contextual_recall", "contextual_relevancy")
                and v is not None
            ]
            if ret_nums:
                retrieval_vals.append(min(float(v) for v in ret_nums))

        # Level 3: end-to-end metrics
        e2e = entry.get("end_to_end") or {}
        if isinstance(e2e, dict):
            e2e_nums = [
                v
                for k, v in e2e.items()
                if k in ("faithfulness", "answer_relevancy", "expected_behavior")
                and v is not None
            ]
            if e2e_nums:
                e2e_vals.append(min(float(v) for v in e2e_nums))

        # Custom taxonomy eval
        if "custom" in entry:
            custom_vals.append(entry["custom"])

    # Mean of each metric on its own, so one weak metric stays visible.
    metric_values: dict[str, list[float]] = {}
    for entry in scores.values():
        for group in ("retrieval", "end_to_end"):
            for name, value in (entry.get(group) or {}).items():
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    metric_values.setdefault(name, []).append(float(value))
    mean_scores = {name: sum(v) / len(v) for name, v in metric_values.items()}

    return {
        "n_runs": len(runs),
        "error_rate": (
            sum(1 for r in runs if r.error) / len(runs) if runs else 0.0
        ),
        "latency": {
            "mean_s": mean_latency_s,
            "p95_s": p95_latency_s,
        },
        "cost_usd": {
            "per_request": cost_per_request_usd,
            "per_1k_requests": cost_per_1k_requests_usd,
        },
        "refusal_rate": {
            "should_refuse": (
                sum(should_refuse_flags) / len(should_refuse_flags)
                if should_refuse_flags
                else None
            ),
            "should_not_refuse": (
                sum(should_not_refuse_flags) / len(should_not_refuse_flags)
                if should_not_refuse_flags
                else None
            ),
        },
        "mean_scores": mean_scores,
        "pass_rate": {  # an example passes a level when its WORST metric is >= 0.5
            "level_1_retrieval": _pass_rate(retrieval_vals),
            "level_2_behavior": _pass_rate(behavior_vals),
            "level_3_end_to_end": _pass_rate(e2e_vals),
            "custom": _pass_rate(custom_vals),
        },
    }



HUMAN_LABELS = Path("data/human_labels.json")  # {"3": true, "7": false, ...} your own pass/fail


def judge_verdicts(scores: dict[int, dict], threshold: float = 0.5) -> dict[int, bool]:
    """The judge's pass/fail per example: the "meets expected behaviour" GEval >= threshold."""
    verdicts = {}
    for example_id, entry in scores.items():
        value = (entry.get("end_to_end") or {}).get("expected_behavior")
        if value is not None:
            verdicts[example_id] = float(value) >= threshold
    return verdicts


def load_human_labels(path: Path = HUMAN_LABELS) -> dict[int, bool]:
    """Your hand labels (>= 15 examples) from data/human_labels.json; {} if the file is missing."""
    if not Path(path).exists():
        return {}
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return {int(k): bool(v) for k, v in raw.items()}


def _safe(fn, *args):
    """A failing judge call must not kill the whole eval: keep the error text instead."""
    try:
        return fn(*args)
    except Exception as exc:  # noqa: BLE001
        return {"error": f"{type(exc).__name__}: {exc}"}


def main() -> None:
    """examples -> runs -> scores per level -> scorecard -> save everything to a JSON file."""
    parser = argparse.ArgumentParser(description="Run Istanbul agent evaluation suite.")
    parser.add_argument("--version", default=os.environ.get("AGENT_VERSION", "v0"),
                        help="Version tag used in the output filename (e.g. v0, v1, v2).")
    parser.add_argument("--seed-set", type=Path, default=SEED_SET, help="Path to the seed set JSON.")
    parser.add_argument("--out-dir", type=Path, default=Path("eval_results"),
                        help="Directory where per-version JSON reports are written.")
    parser.add_argument("--limit", type=int, default=None, help="Only the first N examples (smoke test).")
    args = parser.parse_args()

    examples = load_examples(args.seed_set)
    if args.limit:
        examples = examples[: args.limit]
    runs = run_all(examples)

    scores: dict[int, dict] = {}
    serialized_runs: list[dict] = []

    for example, run in zip(examples, runs):
        entry = {"refused": is_refusal(run), "cost_usd": cost_usd(run)}
        if run.error:
            print(f"[example {run.example_id}] agent run failed: {run.error}")
        else:  # a crashed run has no answer to score: skip the judge calls
            entry["behavior"] = behavior_checks(run, example)
            entry["retrieval"] = _safe(retrieval_scores, run)
            entry["end_to_end"] = _safe(end_to_end_scores, run)
            entry["custom"] = custom_eval(run, example)
        scores[run.example_id] = entry

        serialized_runs.append({
            "id": run.example_id, "type": run.type, "question": run.question,
            "expected": run.expected, "answer": run.answer, "tool_calls": run.tool_calls,
            "retrieved": run.retrieved, "input_tokens": run.input_tokens,
            "output_tokens": run.output_tokens, "latency_s": run.latency_s,
            "error": run.error, **{k: entry[k] for k in ("cost_usd", "refused")},
        })

    summary = scorecard(runs, scores)

    labels = load_human_labels()
    if labels:
        summary["judge_agreement"] = judge_agreement(judge_verdicts(scores), labels)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    out_path = args.out_dir / f"{args.version}.json"
    payload = {
        "version": args.version,
        "seed_set": str(args.seed_set),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "scorecard": summary,
        "scores": scores,
        "runs": serialized_runs,
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"Saved eval report to {out_path}")


if __name__ == "__main__":
    main()
