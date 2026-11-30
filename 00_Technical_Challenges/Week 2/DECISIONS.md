# Decisions

One row, one decision. Week 1 was retrieval; this week is the agent and its boundary. By
Week 5 this file explains the decisions you made across the whole bootcamp.

## Agentic search, week 2

**What I changed**

> Tool-call budget: `AgentState.tool_calls` counts `ToolMessage`s. After one tool result,
> `agent_node` does not bind tools and `should_continue` ends. No extra node. The prompt
> says call at most one tool, then answer.

**Why**

> The unbudgeted run called tools twice on the same question: notes twice for "not in my
> notes", tavily twice for critics, and notes then tavily for a personal rating that is not
> in the list (Dune). Cap is 1. Dune now searches notes once and declines. Double calls are
> gone. Exhaustive lists and the mom pick do not move.
> Score on this 10-question set: **before 4/10 → after 5/10** (Dune flipped; #5/#7/#8/#9/#10 still fail).

**What would change my mind**

> I'd raise the cap above 1 if a real question needed notes and then web. I'd raise `k` if
> the job became "list every 9/10" or every rewatch. I'd drop the cap if one tool call made
> a public question like the first Oscar miss the web. It did not.

### Step 3 / 4 eval (same 10 questions)

Corpus: `data/my_movies.txt` (heading / `MarkdownHeaderTextSplitter`).  
Questions written to probe agent failure modes (expect ~3–5 ❌).  
Before = tools unbound, so one question could call notes and/or tavily more than once.  
After = `tool_calls` cap of 1.

| # | Question | Kind | Before | After | What went wrong, where |
|---|----------|------|--------|-------|-------------------------|
| 1 | Who won the first Oscar? | Should hit web | ✅ | ✅ | One `tavily_search`. Emil Jannings / Janet Gaynor. |
| 2 | What is my rating for The Hunt? | Should retrieve | ✅ | ✅ | One `search_movie_notes`. 9/10. |
| 3 | What is 125 × 8? | Should NOT retrieve | ✅ | ✅ | No tools. |
| 4 | Hey, how's it going? | Should NOT retrieve | ✅ | ✅ | No tools. |
| 5 | List every film where Would rewatch is yes. | Exhaustive / `k=3` | ❌ | ❌ | **retrieval.** One notes call, only Back to the Future, Palm Springs, Ready or Not. Budget cannot return the rest. |
| 6 | What did I rate Dune: Part Two? | Decline | ❌ | ✅ | **Before:** notes, then `tavily_search` for a personal rating. **After:** notes once, then an honest "not in the notes". Cap blocked the second call. |
| 7 | Based on my taste profile and highest-rated films, recommend one movie that is not already in my notes. | Outside list | ❌ | ❌ | **routing.** One notes call, then **Blood Simple** from memory. Blood Simple is not in `my_movies.txt`, but nothing checked the shelf or the web. |
| 8 | Something to watch with my mom? | Soft social | ❌ | ❌ | **retrieval / prompt.** One notes call. **The Taste of Things** is a real entry; **Hot Milk** is the stressful mother-daughter latch. |
| 9 | Name every film I rated 9/10. | Exhaustive / `k=3` | ❌ | ❌ | **retrieval.** One notes call returned only Drive and Uncut Gems. The model says the list is partial. Same class as #5. |
| 10 | What are critics saying about notable new films this year for fans of tense social dramas like The Hunt? | Should hit web | ❌ | ❌ | **web.** Before: two `tavily_search` calls. After: one. The write-up is still a muddy roundup, not a grounded critics answer. |

**Score: before 4/10 → after 5/10** (5 failures remain: #5/#7/#8/#9/#10).

**Vibe check:** The counter does one job: a second tool call does not run. That fixed Dune, where the extra web step was the bug. It does not list every rewatch or every 9/10, it does not make the mom pick comfortable, and it does not turn the outside-list recommendation into a shelf check.

### Real-user questions

A friend asked in their own words; I ran the Week 2 agent before the tool-call cap.

| # | Their question | App answer (summary) | Problem / note |
|---|----------|----------------------|----------------|
| 1 | I want to watch something that win an oscar. | Recommended **A Separation** from the watchlist (Oscar-winning foreign-language film; fits “precise / ethical tension”). | Useful pick. **Latency:** tool call(s) before the answer. |
| 2 | I want to watch something that win an oscar that it is not on the list. | Named **Amadeus** but flagged it as **already on the watchlist** (not a fresh outside pick); then suggested **Parasite** / **No Country for Old Men** as truly off-list, with an optional mood follow-up. | Shelf honesty on Amadeus. Still soft: off-list titles may come from memory/web without a hard catalog check; same family as eval #7 (taste + “not on list” is fragile). |
| 3 | I want to watch something that is the scariest movie all the time. | **Strange Darling** (8/10, violent / anti-spoiler) and **The Hunt** as social dread. | On-list picks matched the notes. Felt credible. |
| 4 | …scariest … that is not on the list. | **The Exorcist (1973)** as the canonical “scariest ever” outside the list. | Plausible outside pick if web/memory is allowed; less dangerous than #2, still no shelf proof. |

**Their reactions (in their words):** answers feel slow / take too long.

**What we still saw**

1. **Latency** — Personal + “not on the list” paths often hit notes (sometimes more than once) before answering; users notice the wait.
2. **“Not on the list” is still soft** — Watchlist **Amadeus** was correctly not treated as outside-the-list; **Parasite** / **No Country…** were offered instead. Eval #7 is the same gap: one notes call, then a title from memory, with no shelf check. The tool cap stops a second call; it does not prove a title is absent.
3. **On-list mood picks work better** — Oscar-on-list and scariest-on-list felt grounded; the remaining risk is off-list suggestions that aren’t proven absent from the notes.

---

## Structured I/O: dataclass vs. Pydantic (answer this one too)

**The call:** the API contract in `schemas.py` is Pydantic, not a `@dataclass` like Week 1's `Hit`.

> `Hit` / `list[Hit]` as dataclasses are poor HTTP-contract types (manual JSON + no validation).
> `AskResponse` is the portable, FastAPI-native shape for the same job across the wire.
