"""Prices in dollars per million tokens. Check them when adding a model.

Sources, both read on 2026-12-23:
- https://platform.claude.com/docs/en/about-claude/pricing
- https://developers.openai.com/api/docs/models (one page per model)
- https://ai.google.dev/gemini-api/docs/pricing (the paid plan: the free one costs nothing)

From 2027-01-12 on, Google also charges for writing the cache of Gemini 4 models: review these
prices and the Gemini adapter then.
"""

import logging
from dataclasses import dataclass
from decimal import Decimal

logger = logging.getLogger(__name__)

MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class Price:
    """Decimal and not float: sums of money must not accumulate rounding errors."""

    input: Decimal
    output: Decimal
    # Only for providers that cache the prompt by themselves. Claude does it only on request,
    # and we do not request it yet.
    cached_input: Decimal | None = None
    cache_write: Decimal | None = None


def price(
    input: str, output: str, cached_input: str | None = None, cache_write: str | None = None
) -> Price:
    return Price(
        Decimal(input),
        Decimal(output),
        Decimal(cached_input) if cached_input else None,
        Decimal(cache_write) if cache_write else None,
    )


PRICES: dict[str, Price] = {
    "claude-opus-5-6": price("4", "20"),
    "claude-sonnet-5-6": price("2", "10"),
    "claude-haiku-5-5": price("0.10", "0.50"),
    # Not offered to the user, but they may answer after a refusal
    "claude-opus-5-5": price("4", "20"),
    "claude-opus-5": price("5", "25"),
    "claude-opus-4-8": price("5", "25"),
    "claude-sonnet-5-5": price("2", "10"),
    "claude-sonnet-5": price("2", "10"),
    "gpt-6.3-astra": price("8", "40", cached_input="0.40", cache_write="10"),
    "gpt-6.2-sol": price("2", "10", cached_input="0.10", cache_write="2.50"),
    "gpt-6-luna": price("0.10", "0.50", cached_input="0.01", cache_write="0.125"),
    "gemini-4-carbon": price("4", "20", cached_input="0.20"),
    "gemini-4-neon": price("3", "15", cached_input="0.15"),
    "gemini-helium": price("1.50", "7.50", cached_input="0.075"),
}

# Above this prompt size the whole request costs more, not only the excess
LONG_PROMPT_PRICES: dict[str, tuple[int, Price]] = {
    "claude-haiku-5-5": (100_000, price("0.50", "2.50")),
    "gpt-6.3-astra": (272_000, price("16", "60", cached_input="0.80", cache_write="20")),
    "gpt-6.2-sol": (272_000, price("4", "15", cached_input="0.20", cache_write="5")),
    "gpt-6-luna": (272_000, price("0.20", "0.75", cached_input="0.02", cache_write="0.25")),
}


def token_cost(
    model: str,
    input_tokens: int,
    output_tokens: int,
    *,
    cached_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> Decimal | None:
    """Price one request. The cache tokens are part of `input_tokens`, not an addition to it."""
    rates = PRICES.get(model)
    long_prompt = LONG_PROMPT_PRICES.get(model)
    if long_prompt and input_tokens > long_prompt[0]:
        rates = long_prompt[1]
    if rates is None:
        # None and not zero: an unknown cost must not look like a free answer
        logger.error("No price registered for model %s", model)
        return None
    total = (
        (input_tokens - cached_tokens - cache_write_tokens) * rates.input
        + output_tokens * rates.output
    )  # fmt: skip
    for tokens, rate in (
        (cached_tokens, rates.cached_input),
        (cache_write_tokens, rates.cache_write),
    ):
        if tokens and rate is None:
            logger.error("No cache price registered for model %s", model)
            return None
        total += tokens * (rate or 0)
    return total / MILLION
