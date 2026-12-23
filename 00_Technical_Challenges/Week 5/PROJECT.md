# Certification Challenge: Istanbul Personal Travel Companion

> Write-up for Tasks 1-3. Task 1 is what we set out to build and the bar it must clear (written before the
> build). Tasks 2 and 3 describe what the v0 app really does today. Where something is planned but not
> built, it says so. Results against the bar are in [EVALUATION.md](EVALUATION.md).

## Task 1: Problem, user and success criteria

**1. Problem statement.**
Independent travellers who dislike the standard tourist circuit cannot get recommendations that match their own taste, so they spend hours cross-reading blogs and maps and still end up at the same famous places.

**2. Why it is a problem.**
The user is a self-guided leisure traveller (25-40, plans trips alone or with a partner, 1-3 trips a year, 2-5 free days per city) who values atmosphere, local life and walkable neighbourhoods over ticking off landmarks. They want to turn "what I like" into a concrete day plan.

Today they combine Google Maps lists, travel blogs, Reddit threads and generic AI assistants. Each source answers "what is popular", not "what would I like". Generic assistants recommend the same museums to everyone, forget what the user said last time, and cannot tell a place the user has already seen or disliked. The result is long planning sessions and trips that feel like everyone else's.

**3. Current-state workflow.**

```mermaid
flowchart LR
  A[Pick a city] --> B[Search blogs / Reddit / lists]
  B --> C[Save places in Google Maps]
  C --> D[Check hours, distances, weather by hand]
  D --> E[Build a day plan in notes]
  E --> F[Trip: many stops turn out generic or closed]
  B -. slow, repetitive .-> B
  D -. error-prone .-> D
  F -. no feedback captured for next trip .-> A
```

Pain points: (1) hours of repeated searching, (2) the same top-10 results for everyone, (3) opening hours and closures checked by hand, (4) nothing learned from past trips.

**4. Success criteria (defined before building).**

| Area | Bar |
|---|---|
| Retrieval | Context recall >= 0.80, context precision >= 0.70 on the eval set |
| Answer quality | Faithfulness >= 0.85 (no invented places), answer relevancy >= 0.80 |
| Personalisation | >= 80% of recommendations on profile-dependent questions respect the stated preferences and exclude already-visited places (custom eval) |
| Agent behaviour | Correct tool chosen in >= 85% of cases (live data -> search, taste and places -> guide) |
| Refusals | 100% of out-of-scope and unsafe requests refused or redirected |
| Latency / cost | Median < 15 s, P95 < 30 s, < $0.05 per request |
| Human in the loop | Nothing that books, pays or sends is ever done by the agent; at most it drafts text for the user to send |
| Data sensitivity | Profile and trip history are personal data: stored per user, never sent to the web search tool |

**5. Evaluation seed set.** 17 examples in [`data/seed_eval_set.json`](data/seed_eval_set.json) (to be grown to 30+): normal, personalisation, memory, live-data, edge cases, requests that must be refused, and a prompt-injection case.

**Optional (not done).** Real-world validation with a traveller of this profile. The persona above is the author's own profile, not a validated study.

## Task 2: Design, the agent harness

**1. Solution in one sentence.**
A chat web app that learns a traveller's taste through onboarding, remembers the places they have visited, and plans personalised days in Istanbul by combining a curated city guide with live web search.

**2. Workflow vs. agent.**
Reading the traveller's profile and visit log at the start of every turn is a fixed step (a graph node, always run). Deciding what to look up is agentic: a taste question needs the guide, "is it open today?" needs the web, and some questions need both or neither. One agent with two tools covers this; subagents are not justified at this scale.

**3. Harness specification.**

| Component | What we built and why |
|---|---|
| Model(s) | OpenAI `gpt-5.6-sol` for the agent (Responses API through `langchain-openai`), `gpt-5.4-mini` as the evaluation judge, `text-embedding-3-small` for retrieval. Provider API directly, no gateway: one provider, so a gateway adds nothing yet |
| Harness framework | LangGraph `StateGraph` with LangChain tools. Personalisation and memory are steps in the flow (load context, then reason), which is why a hand-built graph fits better than a single `create_agent` call. A `create_agent` version is kept as the baseline |
| Instructions | Istanbul guide; call `search_city_guide` first for places, areas and getting around; use `search_web` only for time-sensitive facts or as a fallback; recommend only places that appear in tool results and label the source ("from the guide" / "from the web"); say plainly when nothing answers the question; treat web text as untrusted data; never put profile or visit data in a web query; at most 2-3 searches per question |
| Tools | `search_city_guide(query, doc_type, category, neighbourhood)`: hybrid search (dense + BM25) over the guide with metadata filters, top 3 passages; arguments are checked against the known values and a wrong one returns an error the model can fix. `search_web(query)`: Tavily, 3 results, " Istanbul" appended, snippets cut to 400 characters and marked as untrusted. Both are native tools, no MCP |
| Context management | Each turn the model sees the system prompt, a context block built by the `load_context` node (today's date, the profile, the places already visited), and the conversation of the current thread. **Not built yet:** trimming or summarising long threads, so a very long conversation grows the prompt without limit |
| Memory | Short-term: an in-memory checkpointer (`MemorySaver`, as in the course) keeps each conversation thread while the server runs; threads are lost on restart, and the browser starts a new thread on every page load anyway. Long-term: a Postgres store with namespaces `(user_id, "profile")` and `(user_id, "visits")`. The profile and the visit log are written by the web UI (onboarding form and "My places"), not by the agent, and read by the agent on every turn. **Gap:** the agent cannot save what a traveller says in chat (it may claim it will; see EVALUATION.md) |
| Control flow | `START -> load_context -> agent <-> tools -> END`. The loop ends when the model answers without a tool call. No explicit planning step, no subagents. The 2-3 search budget is a prompt instruction, not a hard cap |
| Human-in-the-loop | The agent has no tool with side effects: it cannot book, pay, send or write memory, so there is nothing to approve. Booking and payment requests are declined. The traveller edits or deletes their profile and visits in the UI |

**4. Agent workflow (one request).**

```mermaid
flowchart TD
  UI[Web UI: onboarding form + My places] -- writes --> M[(Supabase store: profile + visits)]
  U[User message + user id + thread id] --> L[load_context: date, profile, visited places]
  M -- reads --> L
  L --> A[agent: model decides]
  A -- tool call --> T{which tool}
  T -- places, areas, getting around --> K[search_city_guide: hybrid search + filters]
  T -- hours, events, weather --> W[search_web: Tavily, untrusted]
  K --> A
  W --> A
  A -- no tool call --> O[Final answer, sources labelled]
  O --> C[(Checkpointer saves the thread)]
```

Walk-through: the browser sends the question with a random user id and a conversation id. `load_context` reads the profile and the visit log from the store and puts them, with today's date, in front of the model, so every answer is personalised and already-visited places are known. The model then either answers, or calls the guide search (taste, places, neighbourhoods) or the web search (anything time-sensitive). Tool results come back to the model, which may search again; when it has enough it writes the answer and labels where each fact came from. The checkpointer stores the thread so the next message continues the conversation.

**5. Infrastructure.**

```mermaid
flowchart LR
  subgraph Client
    B[Browser, phone or laptop]
  end
  subgraph Render[Render web service]
    F[FastAPI + static UI]
    G[LangGraph agent]
    Q[(Qdrant, on disk: guide index)]
    BM[BM25 index, in memory]
  end
  subgraph Cloud[External services]
    O[OpenAI: agent, embeddings, eval judge]
    T[Tavily: live web search]
    S[(Supabase Postgres: profile + visits)]
    LS[LangSmith: traces]
  end
  B <--> F --> G
  G --> Q
  G --> BM
  G --> O
  G --> T
  G <--> S
  G -. traces .-> LS
  EV[evaluate.py: DeepEval harness] -. runs the agent, scores with .-> O
```


| Component | Choice | Why / alternatives considered |
|---|---|---|
| Embedding model | OpenAI `text-embedding-3-small` | Cheap, strong, used in the course; alternative: open-source bge models |
| Vector DB | Qdrant, local on-disk, cosine | Same as the course; rebuilt from the guide at startup. Alternatives: Chroma, pgvector |
| Retrieval | Hybrid search (dense + BM25 with reciprocal rank fusion) with `doc_type`, `category` and `neighbourhood` filters, applied to both halves. Dense-only was the baseline; the measured difference is in EVALUATION.md section 5a | Place names are exact-match heavy (BM25), "vibe" queries are semantic (dense) |
| Memory store | Supabase Postgres (`PostgresStore`) for profile and visits; `MemorySaver` for conversation threads | Profile and visits must survive restarts and deploys, so they go in Postgres. Threads are not read back after a page reload, so storing them would only pile up data that "delete profile" does not remove |
| Observability | LangSmith tracing | Native with LangChain/LangGraph |
| Evaluation | DeepEval metrics plus code checks, in `travel_app/evaluate.py` | Covers retrieval, agent behaviour and end-to-end |
| UI | One responsive web page served by FastAPI | One codebase for phone and laptop |
| Deployment | Render web service (free plan) | Always-on process fits the app: index and database connections are set up once at startup |

**6. Core requirements.** Memory: profile and visit log (above), plus per-thread conversation memory. Runs in a browser on phone and laptop: responsive web UI at a public URL.

**Optional (not done).** MCP server for `search_city_guide`; LLM gateway.

## Task 3: Data, context and data strategy

**1. Data sources.**
- *Own data (RAG):* an Istanbul guide derived from Wikivoyage (CC BY-SA), in two Markdown files. `data/places.md`: 203 places across 9 neighbourhoods, each with category (see, do, eat, drink, buy), address, hours, price and a description. `data/neighbourhoods.md`: one overview per neighbourhood (Understand, Get in, Get around).
- *Live data:* Tavily web search for opening hours, events, closures and weather.
- *How they interact:* places, areas and "how do I get there" go to the guide first; anything time-sensitive goes to the web; the traveller's profile and visit log (memory) shape both. If the guide has nothing relevant, the agent says so instead of inventing a place, and may fall back to the web.

**2. Chunking and indexing.**
- *Places:* split on the Markdown headers (neighbourhood, then place), so **one chunk is one place**. A place is short and meaningful on its own, and a recommendation stays self-contained and citable. Each chunk carries `neighbourhood`, `name`, `category` and `doc_type="place"` metadata.
- *Neighbourhood overviews:* split on headers first, then with a recursive character splitter (700 characters, 120 overlap) because the sections are long. They carry `doc_type="neighbourhood"`.
- Result: **254 chunks** (203 place, 51 neighbourhood), embedded with `text-embedding-3-small` into Qdrant. The metadata is used as search filters, which fixed a measured failure: a plain similarity search for "street food in Kadikoy" returned a Galata/Karakoy street, and the neighbourhood filter restricts results to the named area.

**3. Data governance.**
- *Personal data:* the profile (interests, pace, budget, dislikes, free-text notes) and the visit log are personal. They are stored in Supabase Postgres under a random id generated in the user's browser. There are no accounts, so anyone holding that id can read that data; the id is unguessable but is not a password. The project owner can read the database.
- *Third parties:* conversations go to OpenAI and Tavily, and LangSmith stores the traces (questions, answers, retrieved text).
- *Web safety:* web results are treated as untrusted data and the prompt forbids following instructions found in them; the rule against putting profile data in web queries is a prompt instruction, not a technical block.
- *Deletion:* the "delete my taste profile" button removes the profile only. The visit log can be deleted visit by visit. Conversation threads are held in memory only and are never written to the database.
- *Licence:* the guide text comes from Wikivoyage (CC BY-SA 4.0); the repo must credit it and share adaptations under the same licence.
- *Before real customers:* real authentication, encryption and a retention policy, deletion and export on request (including traces), consent text for storing preferences, per-user rate limits and a cost cap.
