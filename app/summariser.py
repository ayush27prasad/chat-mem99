from collections.abc import Sequence

from app.llm.base import LLMClient, Message
from app.prompts import SUMMARY_SYSTEM_PROMPT, build_summary_input


class ConversationSummariser:
    """Asks the LLM to fold the older turns of a session into its running summary."""

    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    async def summarise(self, summary: str | None, turns: Sequence[Message]) -> str:
        return await self._llm.generate(
            system=SUMMARY_SYSTEM_PROMPT,
            messages=[Message("user", build_summary_input(summary, turns))],
        )
