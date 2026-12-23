"""Generate extra eval questions from the guide with DeepEval's Synthesizer.

Two steps, with a human review in between (the review is what makes the data trustworthy):

    uv run python -m travel_app.synthesize generate    # writes data/synth_candidates.json
    ... open that file and set "keep" to true for every question you accept ...
    uv run python -m travel_app.synthesize merge       # appends the accepted ones to the seed set

Each candidate carries the guide chunk it came from, so the expected answer can be checked
against the source. Nothing here touches the agent.
"""

import argparse
import json
import random
import re
from collections import defaultdict
from pathlib import Path

from deepeval.synthesizer import Synthesizer
from deepeval.synthesizer.config import StylingConfig

from .chunking import MarkdownChunker
from .evaluate import JUDGE_MODEL

DATA = Path(__file__).resolve().parent.parent / "data"
SEED_SET = DATA / "seed_eval_set.json"
CANDIDATES = DATA / "synth_candidates.json"

STYLING = StylingConfig(
    scenario="A traveller who has a stated taste is in Istanbul and asks a guide assistant for a recommendation.",
    task="Recommend or describe something, using only the guide passage that is given.",
    input_format=(
        "A first-person chat message of one or two sentences. It says what the traveller likes or where they are, "
        "then asks for something to do, see or eat. Example: 'I love quiet old churches and I'm near Sultanahmet, "
        "anything worth seeing?'. Never ask about opening hours, prices or tickets."
    ),
    expected_output_format="One or two sentences that recommend the place from the passage and state only facts found in it.",
)

# Hours and prices change, so the agent may correctly check the web and differ from the guide.
# A question about them would test the web, not the guide, so drop them.
TIME_SENSITIVE = re.compile(
    r"\b(open|opens|hours|close|closed|monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"price|cost|fee|admission|ticket|tickets|reservation|reserve)\b|€",
    re.I,
)


def pick_chunks(n: int, seed: int) -> list:
    """Spread the chosen chunks across neighbourhoods so the questions cover the whole guide."""
    rng = random.Random(seed)
    by_area = defaultdict(list)
    for doc in MarkdownChunker().load_all():
        if len(doc.page_content) >= 200:  # very short chunks give thin questions
            by_area[doc.metadata.get("neighbourhood", "?")].append(doc)
    for docs in by_area.values():
        rng.shuffle(docs)
    chosen = []
    while len(chosen) < n and any(by_area.values()):
        for area in sorted(by_area):
            if by_area[area] and len(chosen) < n:
                chosen.append(by_area[area].pop())
    return chosen


def generate(n_chunks: int, per_chunk: int, seed: int) -> None:
    chunks = pick_chunks(n_chunks, seed)
    synth = Synthesizer(model=JUDGE_MODEL, styling_config=STYLING, async_mode=False)
    goldens = synth.generate_goldens_from_contexts(
        contexts=[[c.page_content] for c in chunks],
        include_expected_output=True,
        max_goldens_per_context=per_chunk,
    )
    by_text = {c.page_content: c for c in chunks}
    rows = []
    for g in goldens:
        if TIME_SENSITIVE.search(g.input or ""):
            continue
        src = by_text.get((g.context or [""])[0])
        rows.append(
            {
                "question": g.input,
                "expected_answer": g.expected_output,
                "source": f"{src.metadata.get('neighbourhood')} / {src.metadata.get('name')}" if src else "?",
                "source_text": (g.context or [""])[0][:600],
                "keep": None,  # set to true to keep, false to drop
            }
        )
    CANDIDATES.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(rows)} candidates from {len(chunks)} chunks written to {CANDIDATES}")
    print('Open the file, set "keep" to true for the good ones, then run: merge')


def merge() -> None:
    rows = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    kept = [r for r in rows if r.get("keep") is True]
    undecided = [r for r in rows if r.get("keep") is None]
    if undecided:
        raise SystemExit(f"{len(undecided)} candidates still have keep=null; decide every one first.")
    seed = json.loads(SEED_SET.read_text(encoding="utf-8"))
    next_id = max(x["id"] for x in seed) + 1
    for i, r in enumerate(kept):
        seed.append(
            {
                "id": next_id + i,
                "type": "normal",
                "profile": "any",
                "question": r["question"],
                "expected": f"Answers from the guide and matches it: {r['expected_answer']}",
                "origin": f"synthetic (DeepEval Synthesizer) from {r['source']}",
            }
        )
    SEED_SET.write_text(
        "[\n" + ",\n".join("  " + json.dumps(x, ensure_ascii=False) for x in seed) + "\n]\n",
        encoding="utf-8",
    )
    print(f"Added {len(kept)} candidates; seed set now has {len(seed)} examples.")
    print("EVALUATION.md should say: generated, removed as hours/price questions, reviewed, kept.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["generate", "merge"])
    ap.add_argument("--chunks", type=int, default=15, help="guide chunks to start from")
    ap.add_argument("--per-chunk", type=int, default=2, help="questions per chunk")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    if args.step == "generate":
        generate(args.chunks, args.per_chunk, args.seed)
    else:
        merge()


if __name__ == "__main__":
    main()
