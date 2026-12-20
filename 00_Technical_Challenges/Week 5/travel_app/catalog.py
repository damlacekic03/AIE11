"""Read-only lookup over data/places.md, used by the "My places" search box.

places.md is the single source of truth for places: one `### Name` block per place with
`Key: value` lines. This module parses it and does plain text matching on names so the
user can pick a place. It is not the RAG retrieval (no embeddings) and does not involve
the agent.
"""
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "data" / "places.md"
FIELDS = {"Neighbourhood": "neighbourhood", "Category": "category", "Address": "address",
          "Hours": "hours", "Price": "price", "Description": "description"}


def place_id(neighbourhood: str, name: str) -> str:
    """Stable id derived from the place, so it never has to be stored in the markdown."""
    return re.sub(r"[^a-z0-9]+", "-", f"{neighbourhood}-{name}".lower()).strip("-")


def _fold(text: str) -> str:
    """Lowercase and strip accents so 'cagaloglu' matches 'Cağaloğlu'."""
    text = text.replace("ı", "i").replace("İ", "i")
    return "".join(
        c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c)
    )


def parse_places(text: str) -> list[dict]:
    """Parse places.md into one dict per `###` block."""
    places = []
    for block in re.split(r"^### ", text, flags=re.M)[1:]:
        head, *body = block.splitlines()
        place = {"name": head.strip()}
        for line in body:
            key, sep, value = line.partition(": ")
            if sep and key in FIELDS and FIELDS[key] not in place:
                place[FIELDS[key]] = value.strip()
        place.setdefault("neighbourhood", "")
        place["id"] = place_id(place["neighbourhood"], place["name"])
        places.append(place)
    return places


@lru_cache(maxsize=1)
def _places() -> list[dict]:
    if not PATH.exists():
        return []
    rows = parse_places(PATH.read_text(encoding="utf-8"))
    for r in rows:
        r["_key"] = _fold(r["name"])
    return rows


def search_places(query: str, limit: int = 8) -> list[dict]:
    q = _fold(query.strip())
    if len(q) < 2:
        return []
    starts, contains = [], []
    for p in _places():
        if p["_key"].startswith(q):
            starts.append(p)
        elif q in p["_key"]:
            contains.append(p)
    return [
        {"id": p["id"], "name": p["name"], "neighbourhood": p["neighbourhood"], "category": p.get("category", "")}
        for p in (starts + contains)[:limit]
    ]
