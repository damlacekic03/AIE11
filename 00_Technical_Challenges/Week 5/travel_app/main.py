"""FastAPI app: serves the web UI and the JSON API behind it.

Run from the Week 5 folder:  uv run uvicorn travel_app.main:app --reload
"""
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import catalog, memory
from .agent import ask_graph, build_graph
from .chunking import MarkdownChunker
from .retrieval import CityIndex

load_dotenv()
STATIC = Path(__file__).resolve().parent / "static"



@asynccontextmanager
async def lifespan(app: FastAPI):
    """Open the long-term memory store once, for the life of the server (Week 2 pattern)."""
    with memory.open_store() as store:
        app.state.store = store
        index = CityIndex()
        index.ensure_built(MarkdownChunker().load_all())
        try:
            with memory.open_checkpointer() as checkpointer:
                app.state.graph = build_graph(index, store, checkpointer)
                yield
        finally:
            index.close()



app = FastAPI(title="Istanbul Travel Companion", lifespan=lifespan)


def _store():
    return app.state.store


class Profile(BaseModel):
    interests: list[str] = Field(default_factory=list, max_length=20)
    pace: str = Field(default="", max_length=40)
    budget: str = Field(default="", max_length=40)
    crowds: str = Field(default="", max_length=40)
    dislikes: list[str] = Field(default_factory=list, max_length=20)
    notes: str = Field(default="", max_length=500)


class VisitIn(BaseModel):
    place_id: str | None = Field(default=None, max_length=200)
    place_name: str = Field(min_length=1, max_length=120)
    rating: int = Field(ge=1, le=5)
    note: str = Field(default="", max_length=500)


class ChatRequest(BaseModel):
    user_id: str = Field(min_length=8, max_length=64)
    thread_id: str = Field(min_length=8, max_length=64)  # one per conversation, made by the browser
    message: str = Field(min_length=1, max_length=2000)


def _check_user(user_id: str) -> str:
    if not user_id.replace("-", "").isalnum() or not 8 <= len(user_id) <= 64:
        raise HTTPException(400, "invalid user id")
    return user_id


@app.get("/api/profile/{user_id}")
def read_profile(user_id: str):
    profile = memory.get_profile(_store(), _check_user(user_id))
    if profile is None:
        raise HTTPException(404, "no profile yet")
    return profile


@app.put("/api/profile/{user_id}")
def write_profile(user_id: str, profile: Profile):
    return memory.save_profile(_store(), _check_user(user_id), profile.model_dump())


@app.delete("/api/profile/{user_id}")
def remove_profile(user_id: str):
    """Forget the user's taste profile (visits are kept); the UI then restarts onboarding."""
    if not memory.delete_profile(_store(), _check_user(user_id)):
        raise HTTPException(404, "no profile")
    return {"deleted": True}


@app.get("/api/places")
def find_places(q: str = ""):
    return catalog.search_places(q[:80])


@app.get("/api/visits/{user_id}")
def list_visits(user_id: str):
    return memory.get_visits(_store(), _check_user(user_id))


@app.post("/api/visits/{user_id}")
def create_visit(user_id: str, visit: VisitIn):
    return memory.add_visit(
        _store(), _check_user(user_id), visit.place_id, visit.place_name.strip(), visit.rating, visit.note.strip()
    )


@app.delete("/api/visits/{user_id}/{visit_id}")
def remove_visit(user_id: str, visit_id: str):
    if not memory.delete_visit(_store(), _check_user(user_id), visit_id):
        raise HTTPException(404, "visit not found")
    return {"deleted": visit_id}


@app.post("/api/chat")
def chat(req: ChatRequest):
    """Send a traveller message through the LangGraph agent and return the reply."""
    user_id = _check_user(req.user_id)
    store = _store()

    profile = memory.get_profile(store, user_id)
    if profile is None:
        raise HTTPException(409, "complete onboarding first")

    thread_key = f"{user_id}:{req.thread_id}"
    graph = app.state.graph

    try:
        reply = ask_graph(graph, req.message, user_id, thread_key)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Agent response unavailable; please try again shortly.",
        ) from exc

    return {"reply": reply}



@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
