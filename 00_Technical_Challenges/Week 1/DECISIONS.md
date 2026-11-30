# Decisions

One row one decision. This week is the first one. By Week 5 this file will explain what decisions you made during this bootcamp.

## Retrieval, week 1

**What I changed**

> Replaced character-window splitting (1000/200) with heading-based splits on `##` / `###`, so each section or film entry becomes one chunk.

**Why**

> Character splits cut films mid-entry and mixed titles in one window; lookup and multi-part questions often ranked the wrong evidence. On the same 10 questions: **before 5/10 → after 9/10**. Heading splits keep entries intact (e.g. Coherence / Hunt / Submarino as whole chunks) and retrieve the taste-profile section as a unit. They do not fix exhaustive list questions when `k=3`.

**What would change my mind**

> Heading splits create about one chunk per film, so every question re-embeds the whole catalog and cost grows with N. If the list got much larger, I wouldn't keep doing that blindly — I'd need a different approach to indexing/retrieval at that scale, not just bigger character windows.

### Eval table (same 10 questions)

Corpus: `data/my_movies.txt`. Before = character split (1000/200). After = heading split on `##` / `###`.

| # | Question | Before | After | What changed |
|---|----------|--------|-------|--------------|
| 1 | What did I say about Coherence? | ✅ | ✅ | Clean single-entry chunk |
| 2 | What is my rating for The Hunt? | ✅ | ✅ | Clean Hunt-only chunk |
| 3 | Which films do I rewatch? | ❌ | ✅ | Taste-profile `I rewatch:` list retrieved |
| 4 | Compare the Vinterberg films in my list. | ❌ | ✅ | No mislabel; Submarino own chunk |
| 5 | Using my taste profile and my 9/10 sci-fi picks, recommend a rewatch. | ❌ | ✅ | Grounded pick from taste + 9/10 sci-fi |
| 6 | Based on my ratings, recommend one film from my watched list for an anxious night. | ✅ | ✅ | — |
| 7 | Based on my taste, pick one watchlist title and explain why. | ✅ | ✅ | — |
| 8 | What did I rate Dune: Part Two? | ✅ | ✅ | Decline |
| 9 | List every film where Would rewatch is yes. | ❌ | ❌ | **retrieval — `k=3`**: only 3 of many yes-rows (e.g. BTTF, Palm Springs, Ready or Not). Heading split keeps entries intact but cannot return the full set. |
| 10 | When I’m tired, what should I avoid and what should I pick instead? | ❌ | ✅ | Palm Springs / Last Holiday from taste |

**Score: before 5/10 → after 9/10**

### Failures with character chunking (before)

1. **Mixed / cut entries** — Windows glued several films together and cut mid-title. Facts sometimes still appeared, but Sources were noisy (Coherence, Hunt).
2. **“Rewatch” ambiguity (#3)** — Corpus has both `I rewatch: …` (taste profile) and many `Would rewatch: yes` fields. Character retrieval ranked the latter; the model listed the wrong films and invented a title.
3. **Vinterberg misattribution (#4)** — A cut window made Submarino notes look like Celebration; the model mixed identities.
4. **Multi-part questions (#5, #10)** — Taste + 9/10 sci-fi and the tired tip under-used the taste profile; substitutes came from the wrong chunks.
5. **Low absolute cosine scores** — Normal for prose; ranking mattered more than the raw number, but messy windows made near-ties noisier.

### What heading splits fixed (after)

- One `##` / `###` ≈ one intact chunk → clean Coherence, Hunt, Submarino Sources.
- Taste profile retrieved as a unit → correct rewatch list and tired tip (Palm Springs / Last Holiday).
- Vinterberg: cluster chunk + correct Submarino entry (no mislabel).

### Limitation (accepted this week)

1. **Watchlist vs watched** can still mix in Sources on soft questions (`mom` / `taste`). `Status:` helps as a signal but is not a hard filter. I did not add a keyword filter in `search` (too corpus-specific); would revisit with real metadata later.
2. **Exhaustive lists (#9)** — “every `Would rewatch: yes`” needs far more than `k=3` hits. After heading splits the top chunks are clean single films, but the answer is still incomplete (only three titles). Fix would be higher `k`, aggregation, or “I can’t list them all from top-k” in the prompt — not different chunk boundaries.

### Real-user questions

A friend asked three questions in their own words; I ran the CLI with heading splits (`--show-chunks`).

| # | Their question | App answer (summary) | Top Sources | Problem / note |
|---|----------|----------------------|-------------|----------------|
| 1 | Something to watch with my mom? | Recommended **Hot Milk** (mother-daughter, quiet, 7/10); also floated After Yang (watchlist) and My Old Ass (low rating / skip). | [73] Hot Milk `watched`; [4] After Yang `watchlist`; [65] My Old Ass `watched` | **Mom → “mother-daughter” keyword**, not comfort. Mixed **watched + watchlist**. Stressful drama may be a bad “with mom” pick even if retrieval is on-topic. |
| 2 | I’m happy tonight, what fits? | **Game Night** for friends / rewatch; also **When Harry Met Sally…** on watchlist as comfort romcom. | [18] WHMS `watchlist`; [1] taste profile; [66] Game Night `watched` | **Mood underspecified** — scores ~0.31 flat. “Happy” isn’t in the corpus; app leaned on “friends” / “comfort” tags. Shelf mixed again. |
| 3 | Any Vinterberg I haven’t seen? | Named Hunt / Celebration / Submarino as seen; recommended **The Commune** on watchlist. | [2] Vinterberg cluster; [44] Submarino; [15] The Commune `watchlist` | Worked well — director + “haven’t seen” matched cluster + Status. Best of the three. |

**Their reactions (in their words):** _(fill in after you show them the answers)_

#### Problems we still saw (not “everything works”)

1. **Mom ≠ good shared watch** — Retrieval latched onto “mother-daughter” in Hot Milk. Lexically on-topic; socially questionable for a casual mom night.
2. **Shelf still fuzzy** — Mom and happy questions mixed **watched** and **watchlist** in Sources; model narrates both.
3. **Happy / mood questions are under-specified** — Almost no corpus vocabulary for “happy”; flat scores; easy to drift.
4. **Vinterberg worked better** — Explicit director + watchlist hook. Casual social/mood prompts do not have that.

So the real-user pass is useful: heading splits help structured lookups, but casual prompts still expose retrieval and prompt gaps — not a clean 3/3 “user loved it” story.

---

## Feedback

Instructor note: heading chunks were ~175 chars (“non-specific”); try size 50–2000 + overlaps on the same questions for a feel. Also optional: a small Hugging Face embedding model trained on a short context window (bad if chunks exceed that window).

### Chunk size sweep

Corpus: `data/my_movies.txt`. Same 10 questions as the main eval table. #9 = exhaustive `Would rewatch: yes`.

| # | Question | 100/20 | 1000/200 | 2000/100 | Heading | What changed across sizes |
|---|----------|--------|----------|----------|---------|---------------------------|
| 1 | What did I say about Coherence? | ❌ | ✅ | ✅ | ✅ | Tiny windows hit After Yang / tag fragments, not the Coherence entry. Larger windows and heading keep the real notes. |
| 2 | What is my rating for The Hunt? | ❌ | ✅ | ✅ | ✅ | 100/20 cuts title from `My rating:`; model says unknown. Heading = Hunt-only chunk. |
| 3 | Which films do I rewatch? | ❌ | ❌ | ❌ | ✅ | Character sizes rank `Would rewatch: yes` rows or half the taste line. Only heading retrieves the full `I rewatch:` list. |
| 4 | Compare the Vinterberg films in my list. | ❌ | ❌ | ❌ | ✅ | Tiny: nameless “chunk N” films. 1000/200: mislabel/cuts. 2000: cluster+Hunt ok, Submarino thin. Heading: clean entries. |
| 5 | Using my taste profile and my 9/10 sci-fi picks, recommend a rewatch. | ❌ | ❌ | ✅ | ✅ | 100/20: untitled picks. Mid sizes miss taste+sci-fi together. 2000/heading: grounded rewatch. |
| 6 | Based on my ratings, recommend one film from my watched list for an anxious night. | ❌ | ✅ | ✅ | ✅ | 100/20 likely Shiva Baby but name stripped from the chunk. |
| 7 | Based on my taste, pick one watchlist title and explain why. | ❌ | ✅ | ✅ | ✅ | 100/20 picked watched Uncut Gems as if watchlist. |
| 8 | What did I rate Dune: Part Two? | ❌ | ✅ | ✅ | ✅ | 100/20 invents 8/10 from unrelated scraps. Others correctly decline. |
| 9 | List every film where Would rewatch is yes. | ❌ | ❌ | ❌ | ❌ | **retrieval — `k=3`** every time. Bigger windows stuff more yes-rows into 3 hits; still not “every.” |
| 10 | When I’m tired, what should I avoid and what should I pick instead? | ✅ | ❌ | ❌ | ✅ | 100/20 and heading hit the taste tip (Palm Springs / Last Holiday). Mid/large character windows miss it. |

**Scores: 100/20 ≈ 1–2/10 · 1000/200 = 5/10 · 2000/100 ≈ 7/10 · Heading = 9/10**

**Takeaway:** Growing the character window recovers some lookups but does not create film boundaries — Sources stay mixed and #3/#10 stay fragile. ~100-char windows break field-level facts (rating next to title). Heading splits win on this corpus; #9 needs higher `k` or aggregation, not a different chunk size. Short heading chunks can look “non-specific,” but on these questions structural boundaries beat larger nonspecific windows.

### Small-context HF embeddings (`all-MiniLM-L6-v2`)

Script: `experiments/hf_small_context_sweep.py`. Model `max_seq_length=256` tokens — longer chunks are truncated at encode time. Same **10 DECISIONS questions**; **top-1 cosine only (no LLM)**. YES = hit passes a needle check (not the OpenAI chat score).

- `#8` Dune: not in corpus → YES if top hit does **not** mention dune.
- `#9` every `Would rewatch: yes`: top-1 can never exhaust the list; YES only means one yes-row landed.

| # | probe | 100/20 | 1000/200 | 2000/100 | heading |
|---|-------|--------|----------|----------|---------|
| 1 | Coherence notes | no | YES | YES | YES |
| 2 | Hunt rating | no | no | no | YES |
| 3 | I rewatch list | no | no | no | no |
| 4 | Vinterberg | YES | no | YES | YES |
| 5 | Taste+sci-fi | no | no | no | no |
| 6 | Anxious night | no | no | no | no |
| 7 | Watchlist pick | no | no | no | no |
| 8 | Dune (absent) | YES | YES | YES | YES |
| 9 | Every rewatch:yes (partial) | YES | YES | YES | YES |
| 10 | Tired tip | no | no | no | YES |

**Needle-pass / 10:** 100/20 = 3 · 1000/200 = 3 · 2000/100 = 4 · **heading = 6**

**What “needle” means here:** A short string that must appear in the top-1 chunk for that probe to count as YES (e.g. Hunt → `"the hunt"` + `"9/10"`). It is a cheap automatic check that the *right evidence* was retrieved — not that a chat model answered. Failures print which needles were missing.

**Cost / hardware note:** Unlike OpenAI `text-embedding-3-small` (API, pay-per-call), `all-MiniLM-L6-v2` runs **locally** via `sentence-transformers`. On this machine the sweep hammered the **CPU** (full corpus re-encoded per setup × per query; first run also downloads weights). Fine for a one-off instructor demo; not a free lunch — you trade API $ for local compute / time / heat.

**Takeaway:** With a short-context HF embedder, oversized character windows are a bad fit — the model never sees the full chunk (Hunt fails on 1000/2000; Tired tip only survives on heading). Tiny 100-char windows score high on scraps that miss needles. Heading wins this retrieval-only pass but still fails soft multi-hop probes (#3/#5/#6/#7) at **k=1** — those needed the OpenAI chat + `k=3` path in the main eval. Matches the instructor’s “bad if chunks exceed that window” point.
