import logging

import anthropic

from app.core.retry import retry_llm
from app.providers.base import LLMProvider

logger = logging.getLogger(__name__)


class AnthropicProvider(LLMProvider):
    def __init__(self, api_key: str, model: str) -> None:
        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model

    @retry_llm
    def generate(self, system_prompt: str, user_message: str) -> tuple[str, int, int, int]:
        """
        Single-turn call with prompt caching + retry logic.
        Returns (reply, input_tokens, output_tokens, cached_tokens).

        input_tokens  = total tokens in the prompt (including cached ones)
        output_tokens = tokens the model generated
        cached_tokens = how many input tokens were served from cache (cheaper)
        """
        messages = [{
            "role": "user",
            "content": [
                # cache_control tells Anthropic to cache this system prompt block
                {"type": "text", "text": system_prompt, "cache_control": {"type": "ephemeral"}},
                {"type": "text", "text": user_message},
            ],
        }]

        response = self._client.messages.create(
            model=self._model,
            max_tokens=1024,
            messages=messages,
        )

        usage = response.usage
        input_tokens  = usage.input_tokens
        output_tokens = usage.output_tokens
        # cache_read_input_tokens = tokens served from cache (discounted price)
        cached_tokens = getattr(usage, "cache_read_input_tokens", 0) or 0

        logger.info("cache_metrics", extra={
            "cache_creation_input_tokens": getattr(usage, "cache_creation_input_tokens", 0) or 0,
            "cache_read_input_tokens": cached_tokens,
            "total_input_tokens": input_tokens,
        })

        reply = response.content[0].text if response.content else ""
        return reply, input_tokens, output_tokens, cached_tokens
