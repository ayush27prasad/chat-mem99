# Memory Chat

A chat service that answers with an LLM, follows the conversation inside a session, and
remembers useful facts about the user across sessions.

Python 3.12, FastAPI, SQLite (FTS5), Claude Haiku 5.5.

## Run

```bash
uv sync
cp .env.example .env        # set ANTHROPIC_API_KEY
uv run uvicorn app.main:app --reload
```

Interactive docs are served at http://localhost:8000/docs.

To run the API together with the chat page described under
[Web UI and deployment](#web-ui-and-deployment):

```bash
uv run uvicorn web.main:app --reload
```

The page is then at http://localhost:8000/.

```bash
uv run pytest
```

The tests use a fake LLM, so they need no API key and make no network calls.

Without uv: `python -m venv .venv && source .venv/bin/activate && pip install -e . --group dev`
(pip 25.1+), then drop the `uv run` prefix.

The schema is created on startup. Delete `chat.db` to start from an empty store.

## API

### `POST /chat`

Request

| Field | Type | Notes |
|---|---|---|
| `user_id` | string | Owner of the long-term memory |
| `session_id` | string | One conversation; history is kept per session |
| `message` | string | 1 to 4000 characters |

Response

| Field | Type | Notes |
|---|---|---|
| `user_id`, `session_id` | string | Echoed from the request |
| `response` | string | The assistant's reply |
| `context_used` | string[] | Keys of the memories that were put in the prompt for this reply |
| `memories_saved` | string[] | Keys of new memories extracted from this message |
| `memories_updated` | string[] | Keys of existing memories this message corrected |
| `fallback` | boolean | `true` when the LLM was unavailable and `response` is the fallback reply |

An invalid body returns `422`.

## Sample requests and responses

Real output from `claude-haiku-5-5`. Replies are shortened with `…`.

**1. A message that states facts.** Nothing is known yet, so no context is used. Two memories
are saved.

```bash
curl -s localhost:8000/chat -H 'content-type: application/json' -d '{
  "user_id": "user-123",
  "session_id": "session-456",
  "message": "I am planning to switch jobs next year, and I prefer advice in Hindi."
}'
```

```json
{
  "user_id": "user-123",
  "session_id": "session-456",
  "response": "नौकरी बदलने का फैसला सोच-समझकर लेना अच्छा है, और अगले साल के लिए योजना बनाना समझदारी है। …",
  "context_used": [],
  "memories_saved": ["career_goal", "language_preference"],
  "memories_updated": [],
  "fallback": false
}
```

**2. A related question in the same session.** The career goal is retrieved, the language
preference is applied, and the reply is in Hindi.

```bash
curl -s localhost:8000/chat -H 'content-type: application/json' -d '{
  "user_id": "user-123",
  "session_id": "session-456",
  "message": "What should I focus on for my career?"
}'
```

```json
{
  "user_id": "user-123",
  "session_id": "session-456",
  "response": "आपके करियर के लिए अभी सबसे ज़रूरी है कि आप अगले साल के बदलाव से पहले अपनी मौजूदा ताकत और कौशल को साफ़ तौर पर पहचानें। …",
  "context_used": ["language_preference", "career_goal"],
  "memories_saved": [],
  "memories_updated": [],
  "fallback": false
}
```

**3. A follow-up that only makes sense with history.**

```bash
curl -s localhost:8000/chat -H 'content-type: application/json' -d '{
  "user_id": "user-123",
  "session_id": "session-456",
  "message": "Why do you say that?"
}'
```

```json
{
  "user_id": "user-123",
  "session_id": "session-456",
  "response": "मैंने ऐसा इसलिए कहा क्योंकि ज्योतिष में दशम भाव को आमतौर पर करियर, पेशे और सार्वजनिक पहचान से जोड़ा जाता है … इसी वजह से मैंने तैयारी पर ज़ोर दिया। …",
  "context_used": ["language_preference", "career_goal"],
  "memories_saved": [],
  "memories_updated": [],
  "fallback": false
}
```

**4. A new session.** No history is carried over. The career goal comes from long-term memory.

```bash
curl -s localhost:8000/chat -H 'content-type: application/json' -d '{
  "user_id": "user-123",
  "session_id": "session-789",
  "message": "What do you remember about my career plans?"
}'
```

```json
{
  "user_id": "user-123",
  "session_id": "session-789",
  "response": "आपने पहले बताया था कि आप 2027 में नौकरी बदलने की योजना बना रहे हैं। इसके अलावा मेरे पास आपके करियर के बारे में और कुछ सेव नहीं है। …",
  "context_used": ["language_preference", "career_goal"],
  "memories_saved": [],
  "memories_updated": [],
  "fallback": false
}
```

**5. A correction.** The stored goal is updated in place instead of a second one being added.

```bash
curl -s localhost:8000/chat -H 'content-type: application/json' -d '{
  "user_id": "user-123",
  "session_id": "session-789",
  "message": "Actually, I have decided to make the switch by March 2027."
}'
```

```json
{
  "user_id": "user-123",
  "session_id": "session-789",
  "response": "बहुत अच्छा निर्णय है, और यह साफ़ समय-सीमा होना अच्छी बात है। …",
  "context_used": ["language_preference", "career_goal"],
  "memories_saved": [],
  "memories_updated": ["career_goal"],
  "fallback": false
}
```

The `memories` table after these five requests:

| key | category | importance | expires_on | content | keywords |
|---|---|---|---|---|---|
| `career_goal` | goal | 5 | 2027-03-31 | Has decided to switch jobs by March 2027. | career job work profession employment job switch career change |
| `language_preference` | preference | 5 | | Prefers astrology advice to be given in Hindi. | language hindi advice answer language bhasha hindi mein translation |

**6. The LLM is unavailable.** Same question as request 4, with the server started on an
invalid API key. Retrieval does not depend on the LLM, so the fallback reply still carries the
relevant memory.

```json
{
  "user_id": "user-123",
  "session_id": "session-900",
  "response": "I can't reach my guidance right now, so I can't give you a proper answer. Please try again in a moment.\n\nHere is what I have saved that relates to your message:\n- Has decided to switch jobs by March 2027.",
  "context_used": ["language_preference", "career_goal"],
  "memories_saved": [],
  "memories_updated": [],
  "fallback": true
}
```

## How a request is handled

```
POST /chat
  1. delete this user's expired memories
  2. load the session: its summary and the turns after it   short-term memory
  3. select the memories relevant to this message           long-term memory
  4. concurrently
       LLM reply        system prompt + selected memories + summary + recent turns + message
       LLM extraction   which durable facts does this message state or correct?
       LLM summary      only when enough older turns have built up: fold them into the summary
  5. save new and corrected memories and the summary, append the turn, respond
```

The calls run concurrently, so a request takes as long as its slowest call, not their sum.
All of them finish before the response is returned, so the next request always sees what was
just saved.
Any of them can fail without failing the request.

## Layout

```
app/
  main.py                 app factory and startup
  api.py                  POST /chat and per-request wiring
  chat_service.py         orchestrates one turn
  conversation.py         ConversationStore: message log and running summary per session
  summariser.py           LLM call that folds older turns into the summary
  memory/
    models.py             Memory, MemoryCandidate, categories
    extractor.py          LLM call that proposes memories
    store.py              SQLite + FTS5 persistence, search, expiry
    retriever.py          decides which memories go into the prompt
  llm/
    base.py               LLMClient protocol, Message, LLMError
    anthropic_client.py   Claude implementation
  prompts.py              system prompts, context rendering, fallback reply
  database.py             schema and connections
  config.py               settings
web/
  main.py                 the app above plus the page, the extra endpoints and rate limits
  routes.py               chat page, memory list and delete, health
  rate_limit.py           request limits for POST /chat
  user_data.py            queries behind the list and delete endpoints
  settings.py             rate-limit settings
  static/index.html       the chat page
tests/
  fakes.py                FakeLLM that records what it was sent
  web/                    tests for the web package
```

`LLMClient` is a two-method protocol (`generate`, `generate_structured`). Nothing outside
`app/llm/anthropic_client.py` imports the Anthropic SDK, so another provider or a fake is a
drop-in replacement.

## Memory design

### Short-term: conversation history

Every turn is appended to `messages` under `(user_id, session_id)`. The LLM is sent a running
summary of the session's older turns, followed by the turns after it word for word.

- The last `HISTORY_TURNS` turns (default 6) are always sent as they were written, so
  follow-ups such as "Why do you say that?" resolve against them.
- Once `SUMMARY_BATCH_TURNS` turns (default 4) have built up beyond that window, one LLM call
  folds them into the session's row in `session_summaries`, which also records the last
  message the summary covers. The call is given the previous summary and the turns being
  dropped, so the summary is extended, not rebuilt.
- The summary goes into the system prompt. A question about something said twenty turns
  ago, including what the assistant itself advised, is answered from it.

The summary call runs alongside the reply. That reply still sees the turns in full, and the
summary is in place for the next request. Working in batches costs one extra call every four
turns instead of one per message. The prompt holds at most 10 turns plus a short summary
however long the session runs. A new session starts with no history and no summary.

### Long-term: what is stored

One row per fact in `memories`:

- `key`: a snake_case label such as `career_goal`, unique per user
- `category`: `goal`, `preference`, `interest` or `personal_fact`
- `content`: one self-contained sentence, with relative dates made absolute ("next year"
  becomes "2027")
- `keywords`: search terms and synonyms chosen when the memory is written, in English and in
  the language the user writes or wants to be answered in
- `importance`: 1 to 5, assigned by the extractor
- `expires_on`: the last day a time-bound fact is useful, or null

### Long-term: deciding what to remember

The extractor is an LLM call with a JSON-schema output. It reads the latest user message, plus
the two previous turns to resolve references, and returns zero or more facts. Its prompt states
that most messages contain nothing worth saving, so questions, greetings and small talk produce
an empty list. Messages are never stored as memories; only facts the user stated about
themselves are.

### Long-term: retrieval

Rule and keyword based, with no embeddings.

1. **Preferences always apply.** The user's `preference` memories, up to the `MEMORY_TOP_K`
   most important, are included with every message, because how the user wants to be answered
   is relevant to every reply.
2. **Keyword match.** The message is split into words on Unicode letters and marks, so words
   in Devanagari stay whole. It is reduced to its content words and matched against `key`,
   `category`, `content` and `keywords` with SQLite FTS5 (Porter stemming, BM25). "career"
   finds `career_goal`; "professions" finds it through the stored synonym "profession"; a
   cricket interest does not match a career question.
3. **Bare follow-ups.** A message with no content words of its own reuses the terms of the
   most recent question that had some, so "Why do you say that?" and an "And then?" after it
   stay grounded in the same facts.
4. **Open recall questions.** "What do you know about me?", "What do you remember?" and
   their Hindi forms return the most important memories.

A memory that matches none of these stays out of the prompt. `context_used` reports exactly
what went in.

Storing synonyms as keywords at write time is what lets a plain keyword index connect "job"
to "career" without an embedding model.

### Corrections

The extractor is shown the stored memories that relate to the message. When the user corrects
one, it returns the fact under the same key and the row is overwritten, which is reported in
`memories_updated`. A fact that comes back with the same content and expiry is not written
again. The unique
`(user_id, key)` constraint is the backstop: a correction the extractor was not shown still
replaces the old value if it lands on the same key.

### Importance

Keyword matches are ordered by `bm25 * (1 + importance / 5)`, so importance decides between
memories that match about equally and a much stronger keyword match still wins. Only the top
`MEMORY_TOP_K` are used. Preferences and the "what do you know about me" listing are ordered by
importance, then recency.

### Expiry

Facts tied to a date ("I have an interview next Friday") are saved with `expires_on`. Each
request first deletes the user's memories whose date has passed, so stale events never reach
retrieval. Lasting facts have no expiry.

### When the LLM is unavailable

The SDK retries transient errors twice, and `LLM_TIMEOUT_SECONDS` applies to each attempt.
After that:

- If the reply fails, the request still returns `200` with `fallback: true` and a fixed reply
  that lists the retrieved facts. The turn is not added to history, so a retry starts clean.
- If extraction fails, the reply is returned as usual and nothing is saved for that message.
- If the summary fails, the reply is returned as usual and the next message tries again. Until
  it succeeds the prompt is still capped at `HISTORY_TURNS + SUMMARY_BATCH_TURNS` turns.
- If only the reply fails, memories extracted from the message are still saved.
- A missing or rejected API key is handled the same way. The server log names the cause.

### Why it is built this way

- **A recent-turn window plus separate long-term facts** is the common split:
  [LangGraph](https://docs.langchain.com/oss/python/concepts/memory) calls it thread-scoped
  versus cross-thread memory, and ChatGPT pairs a session window with saved memories
  ([unofficial analysis](https://llmrefs.com/blog/reverse-engineering-chatgpt-memory)).
- **A running summary plus the latest turns word for word** is the standard way to keep a long
  conversation inside a bounded prompt. LangChain's
  [summarisation middleware](https://docs.langchain.com/oss/python/langchain/short-term-memory)
  works the same way: summarise once a threshold is passed, keep the latest messages as they
  are, and extend the previous summary. The threshold here counts turns instead of tokens,
  which is enough because a message is capped at 4,000 characters.
- **No orchestration framework.** A request is a fixed sequence with at most three concurrent
  LLM calls and no tool loop or branching, so the control flow is one function in
  `chat_service.py`. The parts a framework would supply are each small here: the provider seam
  is the two-method `LLMClient` protocol, structured output comes from the provider SDK,
  trimming and summarising live in `conversation.py` and `summariser.py`, and persistence is
  SQLite.
- **A collection of small facts instead of one profile document.** Individual facts are easier
  to add, replace and retrieve selectively. LangGraph documents this trade-off, and
  [Mem0](https://arxiv.org/abs/2504.19413) stores memory the same way.
- **LLM extraction that reconciles against existing memories** follows Mem0's extract and
  update phases (add, update, or leave unchanged), done here in one call instead of two.
- **Always-on preferences plus retrieved facts** matches how ChatGPT injects its saved
  memories on every message while everything else is selected.
- **Importance in the ranking** comes from
  [Generative Agents](https://arxiv.org/abs/2304.03442), which scores memories on relevance,
  importance and recency.
- **Writing on the request path.** LangGraph describes the choice between hot-path and
  background writing. Running extraction concurrently with the reply keeps the wait close to
  that of background writing, with the consistency of hot-path writing.
- **Keywords instead of vectors.** The brief allows it, it keeps the service to one SQLite
  file, and a user has tens of memories, not millions. A vector index can be added behind
  `MemoryStore.search` without changing its callers.
- **Only relevant context in the prompt** follows Anthropic's guidance on
  [context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents):
  the smallest set of high-signal tokens.

## Web UI and deployment

`web/` wraps the chat service with a browser front end and what a public deployment needs.
`web.main:app` is the same application as `app.main:app` with these additions.

### Chat page

`GET /` serves a single HTML file with no build step. It calls the API on the same origin.

- **Identity without login.** On first visit the page generates a random UUID, keeps it in the
  browser's local storage and sends it as `user_id`. A refresh keeps the same user. Another
  browser, or a private window, is a different user.
- **Sessions.** `session_id` is a second random id. "New conversation" replaces it, so the next
  message is sent without the earlier turns and only long-term memory carries over.
- **What each reply used.** Under every reply the page shows `context_used`, `memories_saved`,
  `memories_updated` and whether the reply was a fallback.
- **Access code.** When `ACCESS_CODE` is set (four to eight digits), the page asks for it once and
  keeps it in local storage. Every endpoint except the page itself and `/health` then needs it
  in the `X-Access-Code` header, and an address that sends too many wrong codes is blocked for
  a minute. It keeps a shared demo to invited people and is not authentication.
- **Memory events.** When a reply saves or corrects a memory, a toast names the key and the
  sentence that was stored. Another toast appears when older turns are folded into the
  conversation summary.
- **My memory.** A side panel that collapses to a "View memory" tab. It lists everything saved
  for this browser's id and the summary of the current conversation, with "Delete my memory"
  and "Start as a new user", which generates a new id.

### Extra endpoints

| Endpoint | Purpose |
|---|---|
| `GET /users/{user_id}/memories` | The user's saved memories, most important first, without expired ones |
| `GET /access` | `204` when the request carries the access code, or none is set |
| `GET /users/{user_id}/sessions/{session_id}/summary` | The running summary of one conversation, or null before there is one |
| `DELETE /users/{user_id}` | Deletes the user's memories, conversation history and summaries. Returns `204` |
| `GET /health` | Liveness check used by the deploy healthcheck |

A `user_id` is the only credential. The page's ids are random UUIDs, so they cannot be guessed,
but anyone who knows an id can read and delete that user's data.

### Rate limits

`POST /chat` is the only endpoint that costs money, so it is the only one limited. A request
over a limit gets `429` with a `Retry-After` header and never reaches the LLM.

| Limit | Default | Key |
|---|---|---|
| Per client IP | 60 per minute | `X-Real-IP`, or the socket address when the header is absent |
| Per user | 12 per minute | `user_id` |
| Whole service | 2000 per day | none |

The IP is used only for limiting and never as identity, because an office or a mobile carrier
puts many people behind one address. That is also why the per-IP limit is the generous one.
Railway's proxy sets `X-Real-IP` to the client address. Counters are kept in memory, which fits
a single instance and resets on restart.

### Deploy on Railway

The repo has a `Dockerfile` and a `railway.json` that selects it and sets the healthcheck.

1. Create a service from this repo.
2. Add a volume mounted at `/data`. SQLite lives there, so memory survives restarts and
   redeploys. The image sets `DATABASE_PATH=/data/chat.db`.
3. Set the service variable `ANTHROPIC_API_KEY`.
4. Under Networking, add a public domain. For a custom domain, create the CNAME and TXT records
   Railway shows.

The container listens on `$PORT`, which Railway injects. A volume allows one instance only,
which is also what the in-memory rate limits assume.

To try the image locally:

```bash
docker build -t memory-chat .
docker run --rm --env-file .env -p 8000:8000 -v memory-chat-data:/data memory-chat
```

## Configuration

Environment variables, or a `.env` file in the project root.

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Claude API key |
| `LLM_MODEL` | `claude-haiku-5-5` | Model for replies, extraction and summaries |
| `LLM_EFFORT` | `low` | Claude effort level |
| `LLM_MAX_TOKENS` | `4096` | Output cap per LLM call |
| `LLM_TIMEOUT_SECONDS` | `30` | Request timeout |
| `DATABASE_PATH` | `chat.db` | SQLite file |
| `HISTORY_TURNS` | `6` | Latest turns always sent word for word |
| `SUMMARY_BATCH_TURNS` | `4` | Older turns that build up before they are folded into the summary |
| `MEMORY_TOP_K` | `5` | Keyword-matched memories per reply |
| `CLIENT_IP_HEADER` | `x-real-ip` | Header carrying the client IP behind a proxy |
| `IP_REQUESTS_PER_MINUTE` | `60` | Chat requests per client IP |
| `USER_REQUESTS_PER_MINUTE` | `12` | Chat requests per `user_id` |
| `DAILY_REQUEST_CAP` | `2000` | Chat requests per day for the whole service |
| `ACCESS_CODE` | none | Numeric code required by the page and API; unset leaves them open |
| `ACCESS_ATTEMPTS_PER_MINUTE` | `10` | Wrong access codes allowed per client IP |

## Tests

`tests/test_chat.py`
- a message gets a reply in the documented response shape
- a follow-up is sent with the earlier turns of its session
- history is not shared across sessions
- a short conversation is sent in full, without a summary
- older turns are replaced by a summary, which is extended as the conversation goes on
- a summary is not shared across sessions
- a failed summary does not fail the chat and is retried on the next message
- a blank message and one over the length limit are rejected
- an LLM outage returns the fallback reply with the relevant memories
- a missing API key returns the fallback reply
- a fallback turn is not added to history
- memories are still saved when the reply fails
- an extraction failure does not fail the chat

`tests/test_memory.py`
- a memory saved in one session is recalled in a later one
- irrelevant memories are kept out of the prompt
- preferences apply to every question
- a bare follow-up keeps the memories of the previous question
- "what do you know about me", "what do you remember" and a Hindi form return the saved
  memories
- a second bare follow-up still keeps the memories
- a message without durable facts saves nothing
- memories are not shared between users
- retrieval matches word variants
- a correction updates the stored memory and the extractor is shown the old value
- an unchanged fact is not saved again
- a question in Hindi finds a memory by its Hindi keywords, and a Hindi follow-up keeps the
  memories of the previous question
- Hindi words that only share consonants do not match, and an index built with another
  tokenizer is rebuilt
- a much stronger keyword match beats importance
- a correction replaces the search keywords, and a new expiry on an unchanged fact is saved
- a key returned twice in one extraction is saved once
- the extractor is given the previous turn and today's date
- the more important memory wins when matches exceed the limit
- an expired memory is dropped, and one is kept through its expiry date

`tests/web/`
- the chat page and health check are served
- a user's memories are listed, per user, without expired ones
- a conversation's summary is returned once older turns are folded in
- delete removes memories, history and summaries, and only that user's
- with an access code set, everything but the page and the health check needs it, and
  repeated wrong codes are blocked
- each of the three limits blocks with 429, and a blocked request never reaches the LLM
- an invalid body does not use up the allowance, and only chat is limited
- a window frees up as time passes

## Limitations

- A correction overwrites the old value. No history of previous values is kept.
- Importance is the extractor's judgement and is not adjusted afterwards.
- The session summary is lossy, and its length is set by its prompt, not enforced in code. The
  full log stays in `messages`.
- The fallback reply is in English whatever the user's language preference.
- Keyword retrieval misses a paraphrase that shares no word with the stored keywords.
- Stopwords cover English, Hindi and romanised Hindi. Other languages rely on the stored
  keywords alone.
- Dates are the server's local date, so a user in another time zone can be a day off around
  midnight.
- Deleting a user while one of their chat requests is in flight can leave that turn behind.
- No authentication. `user_id` is trusted, and knowing one is enough to read or delete its data.
- Rate-limit counters are in memory, so they are per process and reset on restart.
