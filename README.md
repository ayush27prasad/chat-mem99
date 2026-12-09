# MyNaksh Memory Chat

A chat service for a personalised astrology assistant. It answers with an LLM, follows the
conversation inside a session, and remembers useful facts about the user across sessions.

Python 3.12, FastAPI, SQLite (FTS5), Claude Haiku 5.5.

## Run

```bash
uv sync
cp .env.example .env        # set ANTHROPIC_API_KEY
uv run uvicorn app.main:app --reload
```

Interactive docs are served at http://localhost:8000/docs.

```bash
uv run pytest
```

The tests use a fake LLM, so they need no API key and make no network calls.

Without uv: `python -m venv .venv && source .venv/bin/activate && pip install -e . --group dev`
(pip 25.1+), then drop the `uv run` prefix.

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
| `memories_saved` | string[] | Keys of the memories extracted from this message |

Errors: `422` for an invalid body, `503` when the LLM call fails.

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
  "response": "Job switching is a big decision, and it's good that you're planning ahead. Aapne Hindi mein jawab maangi hai, toh main aage Hindi mein hi baat karunga. …",
  "context_used": [],
  "memories_saved": ["career_goal", "language_preference"]
}
```

Stored rows:

| key | category | content | keywords |
|---|---|---|---|
| `career_goal` | goal | The user plans to switch jobs in 2027. | career job switch jobs work profession employment naukri |
| `language_preference` | preference | The user prefers to receive advice in Hindi. | language hindi advice respond bhasha hindi mein answer language |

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
  "response": "… सामान्य रूप से, जब कोई 2027 में नौकरी बदलने की सोच रहा हो, तो … अभी से नए कौशल सीखना, अपने काम का रिकॉर्ड और उपलब्धियाँ संभालकर रखना, और बाज़ार में अपने क्षेत्र की मांग देखते रहना। …",
  "context_used": ["language_preference", "career_goal"],
  "memories_saved": []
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
  "response": "… जो दो बातें मैंने बताई, वे जयोतिष में सामान्य रूप से करियर के सवालों में देखी जाती हैं: आज की नौकरी में आगे बढ़ने की गुंजाइश, और नई भूमिका आपके स्वभाव और लक्ष्यों से कितनी मेल खाती है। …",
  "context_used": ["language_preference", "career_goal"],
  "memories_saved": []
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
  "response": "आपने पहले बताया था कि आप 2027 में नौकरी बदलने की योजना बना रहे हैं। इसके अलावा मेरे पास आपके करियर के बारे में और कोई जानकारी सेव नहीं है। …",
  "context_used": ["language_preference", "career_goal"],
  "memories_saved": []
}
```

## How a request is handled

```
POST /chat
  1. load the last N turns of this session          short-term memory  (messages table)
  2. select the memories relevant to this message   long-term memory   (memories table + FTS5)
  3. concurrently
       LLM reply        system prompt + selected memories + recent turns + message
       LLM extraction   which durable facts does this message state?
  4. upsert the extracted memories, append the turn, respond
```

The reply and the extraction run concurrently, so writing memory adds no latency. Both finish
before the response is returned, so the next request always sees what was just saved.

## Layout

```
app/
  main.py                 app factory, startup, error handler
  api.py                  POST /chat and per-request wiring
  chat_service.py         orchestrates one turn
  conversation.py         ConversationStore: message log per session
  memory/
    models.py             Memory, MemoryCandidate, categories
    extractor.py          LLM call that proposes memories
    store.py              SQLite + FTS5 persistence and search
    retriever.py          decides which memories go into the prompt
  llm/
    base.py               LLMClient protocol, Message, LLMError
    anthropic_client.py   Claude implementation
  prompts.py              system prompts and context rendering
  database.py             schema and connections
  config.py               settings
tests/
  fakes.py                FakeLLM that records what it was sent
```

`LLMClient` is a two-method protocol (`generate`, `generate_structured`). Nothing outside
`app/llm/anthropic_client.py` imports the Anthropic SDK, so another provider or a fake is a
drop-in replacement.

## Memory design

### Short-term: conversation history

Every turn is appended to `messages` under `(user_id, session_id)`. A request loads only the
last `HISTORY_TURNS` turns (default 6) and sends them as prior messages. Follow-ups such as
"Why do you say that?" resolve against them, and the prompt stays bounded however long the
session runs. A new session starts with no history.

### Long-term: what is stored

One row per fact in `memories`:

- `key`: a snake_case label such as `career_goal`, unique per user
- `category`: `goal`, `preference`, `interest` or `personal_fact`
- `content`: one self-contained sentence, with relative dates made absolute ("next year"
  becomes "2027")
- `keywords`: search terms and synonyms chosen when the memory is written

A fact restated under the same key replaces the previous row, so there is one current value
per key.

### Long-term: deciding what to remember

The extractor is an LLM call with a JSON-schema output. It reads the latest user message, plus
the two previous turns to resolve references, and returns zero or more facts. Its prompt states
that most messages contain nothing worth saving, so questions, greetings and small talk produce
an empty list. Messages are never stored as memories; only facts the user stated about
themselves are.

### Long-term: retrieval

Rule and keyword based, with no embeddings.

1. **Preferences always apply.** Every `preference` memory is included, because how the user
   wants to be answered is relevant to every reply.
2. **Keyword match.** The message is reduced to its content words and matched against `key`,
   `category`, `content` and `keywords` with SQLite FTS5 (Porter stemming, BM25 ranking). The
   top `MEMORY_TOP_K` matches are used. "career" finds `career_goal`; "professions" finds it
   through the stored synonym "profession"; a cricket interest does not match a career question.
3. **Bare follow-ups.** A message with no content words of its own reuses the terms of the
   previous question, so "Why do you say that?" stays grounded in the same facts.
4. **"What do you know about me?"** returns the most recent memories.

A memory that matches none of these stays out of the prompt. `context_used` reports exactly
what went in.

Storing synonyms as keywords at write time is what lets a plain keyword index connect "job"
to "career" without an embedding model.

### Why it is built this way

- **A recent-turn window plus separate long-term facts** is the common split:
  [LangGraph](https://docs.langchain.com/oss/python/concepts/memory) calls it thread-scoped
  versus cross-thread memory, and ChatGPT pairs a session window with saved memories
  ([unofficial analysis](https://llmrefs.com/blog/reverse-engineering-chatgpt-memory)).
- **A collection of small facts instead of one profile document.** Individual facts are easier
  to add, replace and retrieve selectively. LangGraph documents this trade-off, and
  [Mem0](https://arxiv.org/abs/2504.19413) stores memory the same way.
- **LLM extraction with recent turns as context** follows Mem0's extraction phase.
- **Always-on preferences plus retrieved facts** matches how ChatGPT injects its saved
  memories on every message while everything else is selected.
- **Writing on the request path.** LangGraph describes the choice between hot-path and
  background writing. Running extraction concurrently with the reply keeps the latency of
  background writing and the consistency of hot-path writing.
- **Keywords instead of vectors.** The brief allows it, it keeps the service to one SQLite
  file, and a user has tens of memories, not millions. A vector index can be added behind
  `MemoryStore.search` without changing its callers.
- **Only relevant context in the prompt** follows Anthropic's guidance on
  [context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents):
  the smallest set of high-signal tokens.

## Configuration

Environment variables, or a `.env` file in the project root.

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Claude API key |
| `LLM_MODEL` | `claude-haiku-5-5` | Model for replies and extraction |
| `LLM_EFFORT` | `low` | Claude effort level |
| `LLM_MAX_TOKENS` | `4096` | Output cap per LLM call |
| `LLM_TIMEOUT_SECONDS` | `30` | Request timeout |
| `DATABASE_PATH` | `chat.db` | SQLite file |
| `HISTORY_TURNS` | `6` | Recent turns sent to the LLM |
| `MEMORY_TOP_K` | `5` | Keyword-matched memories per reply |

## Tests

`tests/test_chat.py`
- a message gets a reply in the documented response shape
- a follow-up is sent with the earlier turns of its session
- history is not shared across sessions
- only the most recent turns are sent
- a blank message is rejected, an LLM failure returns 503

`tests/test_memory.py`
- a memory saved in one session is recalled in a later one
- irrelevant memories are kept out of the prompt
- preferences apply to every question
- a bare follow-up keeps the memories of the previous question
- "what do you know about me" returns the saved memories
- a message without durable facts saves nothing
- memories are not shared between users
- a restated fact replaces the stored one
- retrieval matches word variants

## Limitations

- A corrected fact replaces the old one only when the extractor reuses the same key.
- Memories have no importance score, confidence or expiry.
- An LLM failure fails the request.
- Keyword retrieval misses a paraphrase that shares no word with the stored keywords.
- The stopword list is English. Messages in other languages rely on the stored keywords.
- No authentication. `user_id` is trusted.
