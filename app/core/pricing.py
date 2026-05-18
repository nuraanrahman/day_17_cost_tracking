# LLM pricing table and cost calculator.
#
# Prices are in USD per token (not per 1K or 1M — just per single token).
# We multiply by 1,000,000 at the end to get micro-USD as an integer.
#
# Source: public pricing pages as of 2025.
# Update this dict when providers change their prices.

PRICING: dict[str, dict[str, float]] = {
    # OpenAI
    "gpt-4o-mini": {
        "input":  0.15 / 1_000_000,   # $0.15  per 1M input tokens
        "output": 0.60 / 1_000_000,   # $0.60  per 1M output tokens
        "cached": 0.075 / 1_000_000,  # $0.075 per 1M cached tokens (50% discount)
    },
    "gpt-4o": {
        "input":  2.50 / 1_000_000,
        "output": 10.00 / 1_000_000,
        "cached": 1.25 / 1_000_000,
    },
    # Anthropic
    "claude-haiku-4-5-20251001": {
        "input":  0.80 / 1_000_000,   # $0.80  per 1M input tokens
        "output": 4.00 / 1_000_000,   # $4.00  per 1M output tokens
        "cached": 0.08 / 1_000_000,   # $0.08  per 1M cached reads (10% of input price)
    },
    "claude-sonnet-4-6": {
        "input":  3.00 / 1_000_000,
        "output": 15.00 / 1_000_000,
        "cached": 0.30 / 1_000_000,
    },
    "claude-opus-4-7": {
        "input":  15.00 / 1_000_000,
        "output": 75.00 / 1_000_000,
        "cached": 1.50 / 1_000_000,
    },
}

# Fallback prices used when the model isn't in the dict above.
# We use gpt-4o-mini rates — cheap but not free, so the cost still shows up.
_DEFAULT_PRICES = PRICING["gpt-4o-mini"]


def calculate_cost_micro_usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
    cached_tokens: int,
) -> int:
    """
    Calculate the cost of one LLM call in micro-USD (integer).

    How it works:
      - cached_tokens were served from cache at a discounted price
      - regular input = input_tokens - cached_tokens (full price)
      - output_tokens always charged at output price

    Returns an int so we can safely SUM millions of rows without float drift.
    """
    prices = PRICING.get(model, _DEFAULT_PRICES)

    # Tokens that were NOT served from cache — charged at full input price
    regular_input = max(0, input_tokens - cached_tokens)

    cost_usd = (
        regular_input  * prices["input"]  +
        cached_tokens  * prices["cached"] +
        output_tokens  * prices["output"]
    )

    # Convert to micro-USD and round to nearest integer
    return round(cost_usd * 1_000_000)
