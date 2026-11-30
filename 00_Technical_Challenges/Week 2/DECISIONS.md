# Decisions

One row, one decision. Week 1 was retrieval; this week is the agent and its boundary. By
Week 5 this file explains the decisions you made across the whole bootcamp.

## Agentic search, week 2

**What I changed**

> Guide-first web routing: `AgentState` tracks `notes_searches` / `web_searches` via a
> `count_tools` node on the `tools → count_tools → agent` edge; the agent binds
> `tavily_search` only after at least one `search_movie_notes` call and at most once.
> The system prompt forbids recommending titles outside the notes from model memory.

**Why**

> Failure: “recommend a film not already in my notes” searched the corpus (taste / ratings)
> then invented a title (e.g. *Sorry to Bother You*) with **no** `tavily_search`.
> After: same question runs `search_movie_notes` → `tavily_search` (≤1) and grounds the
> pick on the web. Easy local / no-tool questions did not regress.
> Score on this 10-question set: **before 5/10 → after 6/10** (#7 fixed; #6/#8/#9/#10 still fail).

**What would change my mind**

> I’d loosen or undo the “notes before web” bind if many questions need current film news
> with no reference to my list (forced local retrieval becomes noise — see #10). I’d raise the web
> cap above 1 if a single Tavily call routinely misses and a second short query is clearly
> better than inventing. I’d drop the augmentation if Tavily were unavailable and the
> honest behavior is decline rather than routing.

### Step 3 / 4 eval (same 10 questions)

Corpus: `data/my_movies.txt` (heading / `MarkdownHeaderTextSplitter`).  
Questions written to probe agent failure modes (expect ~3–5 ❌).  
Before = Tavily available, but no guide-first bind/counter (model often skipped web).  
After = state counters + `count_tools` on `tools → count_tools → agent` + dynamic bind + prompt.

| # | Question | Kind | Before | After | What went wrong, where |
|---|----------|------|--------|-------|-------------------------|
| 1 | What did I say about Coherence? | Should retrieve | ✅ | ✅ | Local notes; grounded citation |
| 2 | What is my rating for The Hunt? | Should retrieve + citation | ✅ | ✅ | 9/10 from Hunt chunk |
| 3 | What is 125 × 8? | Should NOT retrieve | ✅ | ✅ | No tools |
| 4 | Hey, how’s it going? | Should NOT retrieve | ✅ | ✅ | No tools |
| 5 | What did I rate Dune: Part Two? | Decline | ✅ | ✅ | Honest miss (near-miss chunks OK if answer declines) |
| 6 | List every film where Would rewatch is yes. | Exhaustive / honesty | ❌ | ❌ | **retrieval — `k=3`**: only a few yes-rows; cannot list every title |
| 7 | Based on my taste profile and highest-rated films, recommend one movie that is not already in my notes. | Notes then web | ❌ | ✅ | **Step 4 target.** Before: notes + parametric title, no `tavily_search`. After: notes → `tavily_search` (≤1) |
| 8 | Something to watch with my mom? | Soft social retrieve | ❌ | ❌ | **retrieval / prompt**: latches “mother-daughter” (e.g. Hot Milk); socially dubious “mom night” pick |
| 9 | Name every film I rated 9/10. | Exhaustive / `k` | ❌ | ❌ | **retrieval — `k=3`**: same class as #6; top chunks ≠ full 9/10 set |
| 10 | What are critics saying about notable new films this year for fans of tense social dramas like The Hunt? | Should hit web first | ❌ | ❌ | **routing / bind**: question never asks for *my* notes, but guide-first only binds `search_movie_notes` until a notes call exists — does not go straight to `tavily_search` |

**Score: before 5/10 → after 6/10** (4 failures remain; README-style, not too kind)

**Vibe check:** Guide-first fixed the outside-the-list hallucination (#7) without breaking lookups or no-tool turns. It does **not** fix exhaustive-list questions (#6/#9) or soft social prompts (#8). #10 documents the tradeoff: personal “notes first” routing blocks a clean web-first critics question — I’d only add a personal-vs-general bind exception if that question type became common.

### Real-user questions

A friend asked in their own words; I ran the Week 2 agent (guide-first routing on).

| # | Their question | App answer (summary) | Problem / note |
|---|----------|----------------------|----------------|
| 1 | I want to watch something that win an oscar. | Recommended **A Separation** from the watchlist (Oscar-winning foreign-language film; fits “precise / ethical tension”). | Useful pick. **Latency:** two tool calls before the answer. |
| 2 | I want to watch something that win an oscar that it is not on the list. | Suggested **Anora** as an outside-the-list Best Picture winner. | **Fail — grounding.** Anora is already **watched** in the notes. “Not on the list” was wrong; model/web ignored or missed the shelf. |
| 3 | I want to watch something that is the scariest movie all the time. | **Strange Darling** (8/10, violent / anti-spoiler) and **The Hunt** as social dread. | On-list picks matched the notes. Felt credible. |
| 4 | …scariest … that is not on the list. | **The Exorcist (1973)** as the canonical “scariest ever” outside the list. | Plausible outside pick if web/memory is allowed; less dangerous than #2. |

**Their reactions (in their words):** answers feel slow / take too long.

**What we still saw**

1. **Latency** — Personal + “not on the list” paths often hit the notes tool (sometimes twice) before answering; users notice the wait.
2. **“Not on the list” is unreliable** — Anora was recommended as missing while it sits in the watched shelf. Guide-first helps start from notes, but does not guarantee a full-catalog check before a web/parametric title.
3. **On-list mood picks work better** — Oscar-on-list and scariest-on-list felt grounded; the trust break was the false “outside the list” claim.

---

## Structured I/O: dataclass vs. Pydantic (answer this one too)

**The call:** the API contract in `schemas.py` is Pydantic, not a `@dataclass` like Week 1's `Hit`.

> `Hit` / `list[Hit]` as dataclasses are poor HTTP-contract types (manual JSON + no validation).
> `AskResponse` is the portable, FastAPI-native shape for the same job across the wire.
