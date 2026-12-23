"""A wrong ruler would lead to wrong decisions, so it is tested too."""

import json
from uuid import uuid4

import pytest

from app.services.search import Result
from evals.measure_search import BUDGET, QUESTIONS, Question, Score, interval, orders, score

QUESTION = Question("type", "How long?", ["lasts 30 days", "for a month"])


def result(text: str, similarity: float = 0, words: float = 0) -> Result:
    total = similarity + 0.1 * words
    return Result(uuid4(), uuid4(), "name", 0, text, [], None, None, similarity, words, total)


def test_any_of_the_answers_counts_even_across_lines() -> None:
    assert score(QUESTION, [result("no"), result("It lasts\n30  days")]) == Score(2, True)
    assert score(QUESTION, [result("for a month"), result("lasts 30 days")]) == Score(1, True)
    assert score(QUESTION, [result("30 days")]) == Score(None, False)


def test_an_answer_that_does_not_fit_in_the_budget_is_not_read() -> None:
    long = result("x" * (BUDGET - len("lasts 30 days")))

    assert score(QUESTION, [long, result("lasts 30 days")]).within_budget
    assert not score(QUESTION, [long, result("x"), result("lasts 30 days")]).within_budget


def test_few_questions_give_a_wide_interval() -> None:
    # reference values of the Wilson interval
    assert interval(5, 10) == pytest.approx((0.237, 0.763), abs=0.001)
    assert interval(500, 1000) == pytest.approx((0.469, 0.531), abs=0.001)
    assert interval(10, 10)[1] == 1


def test_rank_fusion_looks_only_at_the_positions() -> None:
    both = result("both", similarity=0.8, words=0.1)
    meaning = result("meaning", similarity=0.9)
    none = result("none", similarity=0.1)

    value = orders([none, meaning, both])["rank fusion"]

    assert value(both) == pytest.approx(1 / 62 + 1 / 61)
    assert value(meaning) == pytest.approx(1 / 61)
    assert value(none) == pytest.approx(1 / 63)


def test_the_questions_are_complete() -> None:
    questions = [Question(**item) for item in json.loads(QUESTIONS.read_text())["questions"]]

    assert len({question.question for question in questions}) == len(questions)
    for question in questions:
        assert bool(question.answers) == (question.type != "sem resposta"), question.question
