"""Long-term memory: the traveller's profile and visit log, kept in the LangGraph store.

Session 5 (Agent_Memory): long-term memory = a `store` + a namespace per user. This module is
the ONLY place that knows how that is laid out, the same job profiles.py and visits.py do
today with JSON files. When this works, those two files (and data/*.json) are retired.

    open_store()          -> context manager yielding the store (Postgres, or in-memory fallback)
    get_profile / save_profile
    get_visits / add_visit / delete_visit
    visited_place_ids     -> ids to hide from recommendations (feeds search(exclude_ids=...))
    import_json_once      -> one-time copy of the old JSON data into the store

LAYOUT (namespaces are tuples; the user id is the first element, exactly as in Session 5):
    (user_id, PROFILE_KEY)  key PROFILE_KEY  value = the profile dict from onboarding   ("profile")
    (user_id, VISIT_KEY)    key = visit id   value = {id, place_id, place_name, rating, note, date}

DIFFERENCE FROM profiles.py / visits.py: every function takes the `store` as its first argument.
There must be ONE store object shared by the web API and the agent graph (build it once when
the server starts, keep it on `app.state.store`). Two stores = the graph never sees what the API
saved. main.py therefore changes only at its call sites: `memory.get_profile(app.state.store, uid)`.

SECURITY (Session 5 note: "never build store filter keys from untrusted user input"):
`user_id` always comes from the server-validated id (main._check_user), never from the model or
from chat text. The agent's own write tools (later) must receive user_id from the graph state,
not as a parameter the model can fill in.
"""
import json
import os
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from langgraph.store.base import BaseStore
from langgraph.store.memory import InMemoryStore
from uuid_utils import uuid4

PROFILE_KEY = "profile"
VISIT_KEY = "visits"


def profile_namespace(user_id: str) -> tuple[str, str]:
    """Namespace of one user's profile: (user_id, PROFILE_KEY)."""
    return (user_id, PROFILE_KEY)

def visits_namespace(user_id: str) -> tuple[str, str]:
    """Namespace of one user's visit log: (user_id, VISIT_KEY)."""
    return (user_id, VISIT_KEY)


@contextmanager
def open_store():
    """Yield the store the whole app shares; close its connection on exit."""
    url = os.environ.get("DATABASE_URL")
    if url:
        from langgraph.store.postgres import PostgresStore

        with PostgresStore.from_conn_string(url) as store:
            store.setup()
            yield store
    else:
        print(
            "[warning] DATABASE_URL is not set; using InMemoryStore. "
            "Memory will be lost on restart."
        )
        yield InMemoryStore()


@contextmanager
def open_checkpointer():
    """Yield the checkpointer: SHORT-TERM memory, the conversation of one thread."""
    url = os.environ.get("DATABASE_URL")
    if url:
        from langgraph.checkpoint.postgres import PostgresSaver

        with PostgresSaver.from_conn_string(url) as saver:
            saver.setup()
            yield saver
    else:
        from langgraph.checkpoint.memory import MemorySaver

        print(
            "[warning] DATABASE_URL is not set; using MemorySaver. "
            "Conversation threads will be lost on restart."
        )
        yield MemorySaver()


def get_profile(store: BaseStore, user_id: str) -> dict | None:
    """The saved profile dict, or None if this user has not done onboarding."""
    item = store.get(profile_namespace(user_id), PROFILE_KEY)
    if item is None:
        return None
    return item.value if isinstance(item.value, dict) else None


def save_profile(store: BaseStore, user_id: str, profile: dict) -> dict:
    """Create or overwrite the profile (store.put with the same key replaces it). Return it."""
    payload = dict(profile)
    store.put(profile_namespace(user_id), PROFILE_KEY, payload)
    return payload


def delete_profile(store: BaseStore, user_id: str) -> bool:
    """Delete the profile; True if it existed, False if not (main.py turns False into a 404).

    Only the profile goes: the visit log stays, as the "start over" button promises.
    """
    namespace = profile_namespace(user_id)
    if store.get(namespace, PROFILE_KEY) is None:
        return False
    store.delete(namespace, PROFILE_KEY)
    return True


def profile_summary(profile: dict) -> str:
    """Short text version of a profile, meant to be put into the agent's prompt."""
    parts = []
    if profile.get("interests"):
        parts.append("likes: " + ", ".join(profile["interests"]))
    for key, label in (("pace", "pace"), ("budget", "budget"), ("crowds", "crowds")):
        if profile.get(key):
            parts.append(f"{label}: {profile[key]}")
    if profile.get("dislikes"):
        parts.append("avoids: " + ", ".join(profile["dislikes"]))
    if profile.get("notes"):
        parts.append("notes: " + profile["notes"])
    return "; ".join(parts)


def get_visits(store: BaseStore, user_id: str) -> list[dict]:
    """All visits of one user, newest first (same order the API returned before)."""
    items = store.search(visits_namespace(user_id), limit=1000)
    visits = [
        item.value
        for item in items
        if isinstance(item.value, dict)
    ]
    visits.sort(key=lambda v: v.get("date") or "", reverse=True)
    return visits



def add_visit(
    store: BaseStore,
    user_id: str,
    place_id: str | None,
    place_name: str,
    rating: int,
    note: str,
) -> dict:
    """Save one visit and return it."""
    visit_id = str(uuid4())
    visit = {
        "id": visit_id,
        "place_id": place_id,
        "place_name": place_name,
        "rating": rating,
        "note": note,
        "date": date.today().isoformat(),
    }
    store.put(visits_namespace(user_id), visit_id, visit)
    return visit



def delete_visit(store: BaseStore, user_id: str, visit_id: str) -> bool:
    """Delete one visit; True if it existed, False if not (main.py turns False into a 404)."""
    namespace = visits_namespace(user_id)
    if store.get(namespace, visit_id) is None:
        return False
    store.delete(namespace, visit_id)
    return True


def visited_place_ids(store: BaseStore, user_id: str) -> list[str]:
    """place_id of every visit that has one (free-text places have place_id None: skip them)."""
    visits = get_visits(store, user_id)
    place_ids: list[str] = []
    seen: set[str] = set()
    for visit in visits:
        place_id = visit.get("place_id")
        if isinstance(place_id, str) and place_id and place_id not in seen:
            seen.add(place_id)
            place_ids.append(place_id)
    return place_ids



def import_json_once(store: BaseStore) -> dict:
    """Copy the old data/profiles.json and data/visits.json into the store; return counts."""
    counts = {"profiles_imported": 0, "visits_imported": 0}

    profiles_path = Path("data/profiles.json")
    if profiles_path.exists():
        raw_profiles = json.loads(profiles_path.read_text(encoding="utf-8"))
        if isinstance(raw_profiles, dict):
            for user_id, profile in raw_profiles.items():
                if not isinstance(profile, dict):
                    continue
                if get_profile(store, user_id) is None:
                    save_profile(store, user_id, profile)
                    counts["profiles_imported"] += 1

    visits_path = Path("data/visits.json")
    if visits_path.exists():
        raw_visits = json.loads(visits_path.read_text(encoding="utf-8"))
        if isinstance(raw_visits, dict):
            for user_id, visits in raw_visits.items():
                if not isinstance(visits, list):
                    continue
                namespace = visits_namespace(user_id)
                for visit in visits:
                    if not isinstance(visit, dict):
                        continue
                    visit_id = visit.get("id") or str(uuid4())
                    if store.get(namespace, visit_id) is None:
                        record = {
                            "id": visit_id,
                            "place_id": visit.get("place_id"),
                            "place_name": visit.get("place_name", ""),
                            "rating": visit.get("rating"),
                            "note": visit.get("note", ""),
                            "date": visit.get("date") or date.today().isoformat(),
                        }
                        store.put(namespace, visit_id, record)
                        counts["visits_imported"] += 1

    return counts



if __name__ == "__main__":
    # Manual check. Run with:  uv run python -m travel_app.memory
    # It should: save a profile, read it back, add a visit, list it, delete it, and clean up.
    # Use a throw-away user id such as "memory-selftest" and delete everything you create.
    from dotenv import load_dotenv

    load_dotenv()
    with open_store() as store:
        print("store:", type(store).__name__)
        raise NotImplementedError
