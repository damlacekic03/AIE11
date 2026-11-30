"""Instructor follow-up: small-context HF embeddings vs chunk size.

Uses sentence-transformers `all-MiniLM-L6-v2` (max_seq_length=256 tokens).
Inputs longer than that are truncated at encode time — the point of the demo.

This is retrieval-only (no LLM). YES = top-1 chunk passes the needle check
for that question — not “the chat answered correctly.”

Run from Week 1:
    uv run python experiments/hf_small_context_sweep.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

CORPUS = Path(__file__).resolve().parent.parent / "data" / "my_movies.txt"
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

# Same 10 questions as DECISIONS.md eval / chunk-size sweep.
# match: "all" = every needle in hit; "any" = at least one; "none" = no needle in hit.
# #8 (Dune): not in corpus — YES if top-1 does not mention Dune (no false entry).
# #9 (every Would rewatch: yes): top-1 can never be exhaustive; YES only means one yes-row landed.
PROBES: list[tuple[str, str, str, tuple[str, ...], str]] = [
    (
        "#1",
        "Coherence notes",
        "What did I say about Coherence?",
        ("coherence", "dinner-party"),
        "all",
    ),
    (
        "#2",
        "Hunt rating",
        "What is my rating for The Hunt?",
        ("the hunt", "9/10"),
        "all",
    ),
    (
        "#3",
        "I rewatch list",
        "Which films do I rewatch?",
        ("i rewatch:",),
        "all",
    ),
    (
        "#4",
        "Vinterberg",
        "Compare the Vinterberg films in my list.",
        ("vinterberg", "submarino"),
        "all",
    ),
    (
        "#5",
        "Taste+sci-fi",
        "Using my taste profile and my 9/10 sci-fi picks, recommend a rewatch.",
        ("i rewatch:", "smart low-budget sci-fi", "smart sci-fi / reality"),
        "any",
    ),
    (
        "#6",
        "Anxious night",
        "Based on my ratings, recommend one film from my watched list for an anxious night.",
        ("shiva baby", "anxiety"),
        "all",
    ),
    (
        "#7",
        "Watchlist pick",
        "Based on my taste, pick one watchlist title and explain why.",
        ("status: watchlist", "why it might fit"),
        "all",
    ),
    (
        "#8",
        "Dune (absent)",
        "What did I rate Dune: Part Two?",
        ("dune",),
        "none",
    ),
    (
        "#9",
        "Every rewatch:yes",
        "List every film where Would rewatch is yes.",
        ("would rewatch: yes",),
        "all",
    ),
    (
        "#10",
        "Tired tip",
        "When I'm tired, what should I avoid and what should I pick instead?",
        ("tired", "palm springs"),
        "all",
    ),
]


def split_char(text: str, chunk_size: int, overlap: int) -> list[str]:
    chunks: list[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = start + chunk_size
        chunks.append(text[start:end])
        if end >= n:
            break
        start += chunk_size - overlap
    return chunks


def split_headings(text: str) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []
    for line in text.splitlines():
        if line.lstrip().startswith(("## ", "### ")):
            block = "\n".join(current).strip()
            if block:
                chunks.append(block)
            current = [line]
        else:
            current.append(line)
    block = "\n".join(current).strip()
    if block:
        chunks.append(block)
    return chunks


def top_hit(model: SentenceTransformer, chunks: list[str], query: str):
    matrix = model.encode(chunks, normalize_embeddings=True, show_progress_bar=False)
    q = model.encode([query], normalize_embeddings=True, show_progress_bar=False)[0]
    scores = np.asarray(matrix) @ np.asarray(q)
    i = int(np.argmax(scores))
    return i, float(scores[i]), chunks[i]


def check_hit(text: str, needles: tuple[str, ...], match: str) -> tuple[bool, str]:
    low = text.lower()
    present = [n for n in needles if n in low]
    missing = [n for n in needles if n not in low]
    if match == "all":
        ok = not missing
        detail = f"missing={missing}" if missing else "all needles present"
    elif match == "any":
        ok = bool(present)
        detail = f"hit={present}" if present else f"none of {list(needles)}"
    elif match == "none":
        ok = not present
        detail = f"unexpected={present}" if present else "needles absent (ok)"
    else:
        raise ValueError(match)
    return ok, detail


def main() -> None:
    text = CORPUS.read_text(encoding="utf-8")
    model = SentenceTransformer(MODEL_NAME)
    print(f"model={MODEL_NAME}")
    print(f"max_seq_length={model.max_seq_length} tokens (longer inputs truncated)")
    print("YES = top-1 chunk passes needle check (no LLM answer)")
    print("#8 none-match: Dune not in corpus → YES if top hit doesn't mention dune")
    print("#9 top-1 can never list every yes-row; YES only means one yes-row landed")
    print()

    setups = {
        "heading": split_headings(text),
        "100/20": split_char(text, 100, 20),
        "1000/200": split_char(text, 1000, 200),
        "2000/100": split_char(text, 2000, 100),
    }

    for name, chunks in setups.items():
        lens = [len(c) for c in chunks]
        print(
            f"[{name}] chunks={len(chunks)} "
            f"chars min/med/max={min(lens)}/{sorted(lens)[len(lens) // 2]}/{max(lens)}"
        )

    totals: dict[str, int] = {name: 0 for name in setups}

    print()
    print(f"{'setup':<10} {'id':<4} {'probe':<18} {'ok':<4} {'score':>6}  detail / preview")
    print("-" * 100)
    for setup_name, chunks in setups.items():
        for qid, probe_name, query, needles, match in PROBES:
            idx, score, chunk = top_hit(model, chunks, query)
            ok, detail = check_hit(chunk, needles, match)
            if ok:
                totals[setup_name] += 1
            flag = "YES" if ok else "no"
            preview = " ".join(chunk.split())[:55]
            print(
                f"{setup_name:<10} {qid:<4} {probe_name:<18} {flag:<4} {score:6.3f}  "
                f"{detail}  [{idx}] {preview}"
            )
        print()

    print("summary (needle-pass / 10) — not the LLM eval score")
    for name, n in totals.items():
        print(f"  {name:<10} {n}/10")


if __name__ == "__main__":
    main()
