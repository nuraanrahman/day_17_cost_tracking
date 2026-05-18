import logging

from openai import OpenAI

from app.core.retry import retry_llm
from app.providers.base import LLMProvider

logger = logging.getLogger(__name__)


class OpenAIProvider(LLMProvider):
    def __init__(self, api_key: str, model: str) -> None:
        self._client = OpenAI(api_key=api_key)
        self._model = model

    @retry_llm
    def generate(self, system_prompt: str, user_message: str) -> tuple[str, int, int, int]:
        """
        Single-turn call with retry logic.
        Returns (reply, input_tokens, output_tokens, cached_tokens).

        input_tokens  = prompt_tokens (full prompt including any cached portion)
        output_tokens = completion_tokens
        cached_tokens = prompt tokens served from OpenAI's automatic prompt cache (50% cheaper)
        """
        response = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
        )

        usage = response.usage
        input_tokens  = usage.prompt_tokens if usage else 0
        output_tokens = usage.completion_tokens if usage else 0

        # OpenAI automatically caches prompts — cached_tokens is the portion that was cached
        cached_tokens = 0
        if usage and hasattr(usage, "prompt_tokens_details") and usage.prompt_tokens_details:
            cached_tokens = usage.prompt_tokens_details.cached_tokens or 0

        logger.info("cache_metrics", extra={
            "cached_tokens": cached_tokens,
            "total": input_tokens + output_tokens,
        })

        reply = response.choices[0].message.content or ""
        return reply, input_tokens, output_tokens, cached_tokens
