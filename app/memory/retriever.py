import re
import unicodedata
from collections.abc import Sequence

from app.llm.base import Message
from app.memory.models import Memory, MemoryCategory
from app.memory.store import MemoryStore

_MAX_TERMS = 12
_ASKS_FOR_EVERYTHING = re.compile(r"\b(remember|know|recall)\b.*\babout me\b", re.IGNORECASE)
_STOPWORDS = frozenset(
    """
    a about above after again all also am an and any are aren as at be because been before being
    best better but by can could did didn do does doesn doing don down for from get give good had
    has have having he help her here hers him his how i if in into is isn it its just know like
    ll make many me more most much my need no nor not now of off on once only or other our out
    over own please re really recall remember said same say she should so some such tell than
    that the their them then there these they thing things think this those through to too under
    until up ve very want was we were what when where which while who whom why will with would
    you your yours

    aap aapka aapke aapki aapne ab aisa aise aur baare batao bataiye bhi hai hain hi ho hoon hum
    ka kab kaha kahan kaisa kaise kaun ke ki ko kuch kya kyon kyu kyun liye mein mera mere meri
    mujhe nahi nahin se tha thi tum woh ya yeh

    अब आप आपका आपकी आपके आपने इस उस ऐसा ऐसे और कब कर करें कहा कहाँ कहां का कि की कुछ के कैसा
    कैसे को कौन क्या क्यों गई गया चाहिए जो तुम तो था थी थे नहीं पर बताइए बताओ बारे भी मुझे
    में मेरा मेरी मेरे मैं यह या ये रहा रही रहे लिए वह वो से हम हमारा ही हूं हूँ है हैं हो
    """.split()
)


def search_terms(text: str) -> list[str]:
    words = (word for word in _words(text.lower()) if len(word) > 1)
    terms = dict.fromkeys(word for word in words if word not in _STOPWORDS)
    return list(terms)[:_MAX_TERMS]


def _words(text: str) -> list[str]:
    letters = (char if unicodedata.category(char)[0] in "LNM" else " " for char in text)
    return "".join(letters).split()


class MemoryRetriever:
    """Selects the memories worth showing the LLM: all preferences, plus keyword matches."""

    def __init__(self, store: MemoryStore, *, top_k: int) -> None:
        self._store = store
        self._top_k = top_k

    async def retrieve(
        self, user_id: str, message: str, history: Sequence[Message]
    ) -> list[Memory]:
        preferences = await self._store.by_category(
            user_id, MemoryCategory.PREFERENCE, limit=self._top_k
        )
        asks_for_everything = bool(_ASKS_FOR_EVERYTHING.search(message))

        terms = search_terms(message)
        if not terms and not asks_for_everything:
            terms = _previous_question_terms(history)

        relevant = await self._store.search(user_id, terms, limit=self._top_k)
        if not relevant and asks_for_everything:
            relevant = await self._store.most_important(user_id, limit=self._top_k)

        unique = {memory.id: memory for memory in (*preferences, *relevant)}
        return list(unique.values())


def _previous_question_terms(history: Sequence[Message]) -> list[str]:
    previous = next((turn for turn in reversed(history) if turn.role == "user"), None)
    return search_terms(previous.content) if previous else []
