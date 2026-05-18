from abc import ABC, abstractmethod


class LLMProvider(ABC):
    @abstractmethod
    def generate(self, system_prompt: str, user_message: str) -> tuple[str, int, int, int]:
        """
        Single-turn call with explicit system prompt.
        Returns (reply, input_tokens, output_tokens, cached_tokens).
        """
        ...
