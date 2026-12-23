"""Prices in dollars per million tokens. Check them when adding a model.

Source: https://platform.claude.com/docs/en/about-claude/pricing (2026-12-23).
Prompt caching is not used yet; it will add its own prices.
"""

import logging
from decimal import Decimal

logger = logging.getLogger(__name__)

MILLION = Decimal(1_000_000)

# (input, output). Decimal and not float: sums of money must not accumulate rounding errors.
PRICES: dict[str, tuple[Decimal, Decimal]] = {
    "claude-opus-5-6": (Decimal(4), Decimal(20)),
    "claude-sonnet-5-6": (Decimal(2), Decimal(10)),
    "claude-haiku-5-5": (Decimal("0.10"), Decimal("0.50")),
    # Not offered to the user, but they may answer after a refusal
    "claude-opus-5-5": (Decimal(4), Decimal(20)),
    "claude-opus-5": (Decimal(5), Decimal(25)),
    "claude-opus-4-8": (Decimal(5), Decimal(25)),
    "claude-sonnet-5-5": (Decimal(2), Decimal(10)),
    "claude-sonnet-5": (Decimal(2), Decimal(10)),
}

# Above this prompt size the whole request costs more, not only the excess
LONG_PROMPT_TOKENS = 100_000
LONG_PROMPT_PRICES = {"claude-haiku-5-5": (Decimal("0.50"), Decimal("2.50"))}


def token_cost(model: str, input_tokens: int, output_tokens: int) -> Decimal | None:
    prices = PRICES.get(model)
    if input_tokens > LONG_PROMPT_TOKENS:
        prices = LONG_PROMPT_PRICES.get(model, prices)
    if prices is None:
        # None and not zero: an unknown cost must not look like a free answer
        logger.error("No price registered for model %s", model)
        return None
    input_price, output_price = prices
    return (input_tokens * input_price + output_tokens * output_price) / MILLION
