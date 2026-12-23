from decimal import Decimal
from typing import get_args

import pytest

from app.llm.pricing import token_cost
from app.schemas.agent import ModelId


@pytest.mark.parametrize("model", get_args(ModelId))
def test_every_model_offered_to_the_user_has_a_price(model: str) -> None:
    assert token_cost(model, 1, 1) is not None


def test_input_and_output_have_different_prices() -> None:
    assert token_cost("claude-opus-5-6", 1_000_000, 0) == 4
    assert token_cost("claude-opus-5-6", 0, 1_000_000) == 20


def test_haiku_costs_more_above_100k_input_tokens() -> None:
    assert token_cost("claude-haiku-5-5", 100_000, 1_000) == Decimal("0.0105")
    assert token_cost("claude-haiku-5-5", 100_001, 1_000) == Decimal("0.0525005")


def test_unknown_model_has_unknown_cost() -> None:
    assert token_cost("claude-future", 100, 100) is None
