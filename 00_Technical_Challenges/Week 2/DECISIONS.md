# Decisions

One row, one decision. Week 1 was retrieval; this week is the agent and its boundary. By
Week 5 this file explains the decisions you made across the whole bootcamp.

## Agentic search, week 2

**What I changed**

> Tool routing with counters: `AgentState` tracks `notes_searches` / `web_searches` via
> `count_tools` on `tools → count_tools → agent`. Both `search_movie_notes` and
> `tavily_search` are bound from the first turn; web is capped at one call. The system
> prompt splits **personal notes** (ratings / taste / my list) vs **general public facts**
> (Oscars, news, titles not on my list) so the latter can go straight to `tavily_search`.

**Why**

> Failure: outside-the-list / public questions either skipped web and invented (#7) or, with
> a strict “notes before web” bind, wasted a notes call on questions like “Who won the first
> Oscar?” that are not in the snapshot (#1). After: prompt + open first-turn bind lets #1
> hit web directly. #7 (taste + “not in my notes”) still often stops after notes and
> invents — web not reliably called. Local lookups (#2) and no-tool turns (#3/#4) should
> still hold.
> Score on this 10-question set: **before 4/10 → after 5/10** (#1 fixed; #6/#7/#8/#9/#10 still fail).

**What would change my mind**

> I’d add a hard “not on my list → must call `tavily_search`” rule (or a post-notes web
> force) if #7 became a product requirement — prompt alone doesn’t get web reliably. I’d
> tighten back to notes-before-web if the model starts skipping notes on personal
> questions. I’d raise the web cap above 1 if a single Tavily call routinely misses. I’d
> drop the augmentation if Tavily were unavailable and the honest behavior is decline.

### Step 3 / 4 eval (same 10 questions)

Corpus: `data/my_movies.txt` (heading / `MarkdownHeaderTextSplitter`).  
Questions written to probe agent failure modes (expect ~3–5 ❌).  
Before = Tavily available, but weak / no routing (skipped web or forced notes-first).  
After = counters + `count_tools` + first-turn notes+web bind + personal-vs-general prompt.

| # | Question | Kind | Before | After | What went wrong, where |
|---|----------|------|--------|-------|-------------------------|
| 1 | Who won the first Oscar? | Should hit web (not notes) | ❌ | ✅ | **Step 4 / routing.** Public fact, not in notes. Before: `search_movie_notes` noise or no web. After: straight `tavily_search` (≤1). Replaces old Coherence lookup (local retrieve still covered by #2). |
| 2 | What is my rating for The Hunt? | Should retrieve + citation | ✅ | ✅ | 9/10 from Hunt chunk |
| 3 | What is 125 × 8? | Should NOT retrieve | ✅ | ✅ | No tools |
| 4 | Hey, how’s it going? | Should NOT retrieve | ✅ | ✅ | No tools |
| 5 | What did I rate Dune: Part Two? | Decline | ✅ | ✅ | Honest miss (near-miss chunks OK if answer declines) |
| 6 | List every film where Would rewatch is yes. | Exhaustive / honesty | ❌ | ❌ | **retrieval — `k=3`**: only a few yes-rows; cannot list every title |
| 7 | Based on my taste profile and highest-rated films, recommend one movie that is not already in my notes. | Notes then web (wanted) | ❌ | ❌ | **routing / prompt — incomplete.** “Taste” pulls `search_movie_notes`; model often answers from memory and **never calls** `tavily_search`. Bind still allows web on turn 2; it just isn’t used. Not a Step 4 win. |
| 8 | Something to watch with my mom? | Soft social retrieve | ❌ | ❌ | **retrieval / prompt**: latches “mother-daughter” (e.g. Hot Milk); socially dubious “mom night” pick |
| 9 | Name every film I rated 9/10. | Exhaustive / `k` | ❌ | ❌ | **retrieval — `k=3`**: same class as #6; top chunks ≠ full 9/10 set |
| 10 | What are critics saying about notable new films this year for fans of tense social dramas like The Hunt? | Should hit web | ❌ | ❌ | Soft mix of “my taste” + critics — may still touch notes; not as clean a web-only probe as #1 |

**Score: before 4/10 → after 5/10** (5 failures remain: #6/#7/#8/#9/#10; README-style, not too kind)

**Vibe check:** Opening web on turn one plus a personal-vs-general prompt fixes pure public questions (#1). It does **not** fix eval #7 (taste + “not in notes” — notes hit, web skipped / parametric invent), exhaustive lists (#6/#9), soft social (#8), or mixed critics+#Hunt (#10). Real-user “Oscar not on the list” got better (Amadeus flagged on watchlist; Parasite / No Country offered) but off-list grounding stays soft.

### Real-user questions

A friend asked in their own words; I ran the Week 2 agent (current routing: first-turn notes+web bind, personal-vs-general prompt, web ≤1).

| # | Their question | App answer (summary) | Problem / note |
|---|----------|----------------------|----------------|
| 1 | I want to watch something that win an oscar. | Recommended **A Separation** from the watchlist (Oscar-winning foreign-language film; fits “precise / ethical tension”). | Useful pick. **Latency:** tool call(s) before the answer. |
| 2 | I want to watch something that win an oscar that it is not on the list. | Named **Amadeus** but flagged it as **already on the watchlist** (not a fresh outside pick); then suggested **Parasite** / **No Country for Old Men** as truly off-list, with an optional mood follow-up. | Shelf honesty on Amadeus. Still soft: off-list titles may come from memory/web without a hard catalog check; same family as eval #7 (taste + “not on list” is fragile). |
| 3 | I want to watch something that is the scariest movie all the time. | **Strange Darling** (8/10, violent / anti-spoiler) and **The Hunt** as social dread. | On-list picks matched the notes. Felt credible. |
| 4 | …scariest … that is not on the list. | **The Exorcist (1973)** as the canonical “scariest ever” outside the list. | Plausible outside pick if web/memory is allowed; less dangerous than #2, still no shelf proof. |

**Their reactions (in their words):** answers feel slow / take too long.

**What we still saw**

1. **Latency** — Personal + “not on the list” paths often hit notes (sometimes more than once) before answering; users notice the wait.
2. **“Not on the list” is still soft** — Watchlist **Amadeus** was correctly not treated as outside-the-list; **Parasite** / **No Country…** were offered instead. Eval #7 still shows the twin gap: taste retrieve without a reliable web step / no full-shelf proof. Open bind + prompt help honesty; they do **not** guarantee `tavily_search` or a complete catalog check.
3. **On-list mood picks work better** — Oscar-on-list and scariest-on-list felt grounded; the remaining risk is off-list suggestions that aren’t proven absent from the notes.

---

## Structured I/O: dataclass vs. Pydantic (answer this one too)

**The call:** the API contract in `schemas.py` is Pydantic, not a `@dataclass` like Week 1's `Hit`.

> `Hit` / `list[Hit]` as dataclasses are poor HTTP-contract types (manual JSON + no validation).
> `AskResponse` is the portable, FastAPI-native shape for the same job across the wire.
