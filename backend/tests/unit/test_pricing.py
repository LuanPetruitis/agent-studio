from decimal import Decimal
from typing import get_args

import pytest

from app.llm.catalog import MODEL_PROVIDERS, ModelId
from app.llm.pricing import token_cost


@pytest.mark.parametrize("model", get_args(ModelId))
def test_every_model_offered_to_the_user_has_a_price(model: str) -> None:
    assert token_cost(model, 1, 1) is not None


def test_every_model_offered_to_the_user_has_a_provider() -> None:
    assert set(MODEL_PROVIDERS) == set(get_args(ModelId))


def test_input_and_output_have_different_prices() -> None:
    assert token_cost("claude-opus-5-6", 1_000_000, 0) == 4
    assert token_cost("claude-opus-5-6", 0, 1_000_000) == 20


def test_haiku_costs_more_above_100k_input_tokens() -> None:
    assert token_cost("claude-haiku-5-5", 100_000, 1_000) == Decimal("0.0105")
    assert token_cost("claude-haiku-5-5", 100_001, 1_000) == Decimal("0.0525005")


def test_unknown_model_has_unknown_cost() -> None:
    assert token_cost("claude-future", 100, 100) is None


@pytest.mark.parametrize("model", ["gpt-6.3-astra", "gpt-6.2-sol", "gpt-6-luna"])
def test_openai_doubles_the_input_above_272k_tokens(model: str) -> None:
    normal, long = token_cost(model, 272_000, 0), token_cost(model, 272_001, 0)

    assert normal is not None and long is not None
    assert long / 272_001 == 2 * normal / 272_000


def test_cached_tokens_are_part_of_the_input() -> None:
    assert token_cost("gpt-6.3-astra", 250_000, 0, cached_tokens=250_000) == Decimal("0.1")
    assert token_cost("gpt-6.3-astra", 250_000, 0, cache_write_tokens=250_000) == Decimal("2.5")


def test_cache_without_a_registered_price_has_unknown_cost() -> None:
    assert token_cost("claude-opus-5-6", 100, 100, cached_tokens=10) is None
