from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models import Tool
from app.schemas.tool import IntegrationSave, ToolSave
from app.services.tools import define


def parameter(**changes: Any) -> dict[str, Any]:
    return {
        "name": "check_in",
        "description": "Day of arrival",
        "type": "date",
        "location": "query",
        "required": True,
        **changes,
    }


def save(**changes: Any) -> ToolSave:
    values = {
        "integration_id": str(uuid4()),
        "name": "check_availability",
        "description": "Free rooms.",
        "path": "/availability",
        "parameters": [parameter()],
        **changes,
    }
    return ToolSave.model_validate(values)


CODE = parameter(name="code", type="string", location="path")


def test_the_model_receives_a_json_schema_and_nothing_else() -> None:
    data = save(
        path="/inns/{code}/availability",
        parameters=[
            CODE,
            parameter(),
            parameter(name="guests", type="integer", description="How many", required=False),
            parameter(name="view", type="string", description="View", choices=["sea", "garden"]),
        ],
    )
    definition = define(Tool(**data.model_dump()))

    assert definition.model_dump() == {
        "name": "check_availability",
        "description": "Free rooms.",
        "input_schema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "Day of arrival"},
                "check_in": {
                    "type": "string",
                    "format": "date",
                    "description": "Day of arrival",
                },
                "guests": {"type": "integer", "description": "How many"},
                "view": {"type": "string", "description": "View", "enum": ["sea", "garden"]},
            },
            "required": ["code", "check_in", "view"],
            "additionalProperties": False,
        },
    }


@pytest.mark.parametrize("name", ["", "Check", "1check", "check-in", "check in", "é", "a" * 65])
def test_names_that_some_provider_refuses(name: str) -> None:
    with pytest.raises(ValidationError):
        save(name=name)


@pytest.mark.parametrize(
    "path", ["/", "/rooms", "/v1/rooms:list", "/a%20b/", "/@me", "/rooms.json"]
)
def test_accepts_common_paths(path: str) -> None:
    assert save(path=path).path == path


@pytest.mark.parametrize(
    "path",
    [
        "",
        "rooms",
        "@evil.com/rooms",
        ".evil.com",
        "https://evil.com",
        "/rooms?token=1",
        "/rooms#top",
        "/rooms/../admin",
        "/./rooms",
        "/rooms\\admin",
        "/rooms\n",
        "/two words",
        "/{}",
        "/{code",
        "/{code}",
    ],
)
def test_refuses_paths_that_could_go_elsewhere_or_have_loose_places(path: str) -> None:
    with pytest.raises(ValidationError):
        save(path=path)


@pytest.mark.parametrize(
    ("path", "parameters"),
    [
        ("/bookings", [CODE]),
        ("/bookings/{id}", [CODE]),
        ("/bookings/{code}/{code}", [CODE]),
        ("/bookings/{code}", [parameter(name="code")]),
        ("/bookings/{code}", [CODE, parameter(name="code")]),
        ("/bookings/{code}", [{**CODE, "required": False}]),
    ],
)
def test_the_path_and_the_parameters_must_agree(path: str, parameters: list[Any]) -> None:
    with pytest.raises(ValidationError):
        save(path=path, parameters=parameters)


@pytest.mark.parametrize(
    "changes",
    [
        {"name": "with space"},
        {"name": "a" * 65},
        {"description": "  "},
        {"type": "object"},
        {"location": "header"},
        {"choices": ["2027-01-01"]},
        {"type": "string", "choices": []},
        {"type": "string", "choices": ["a", "a"]},
        {"type": "string", "choices": [" "]},
        {"extra": 1},
    ],
)
def test_invalid_parameters(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        save(parameters=[parameter(**changes)])


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "get"])
def test_only_reading_for_now(method: str) -> None:
    with pytest.raises(ValidationError):
        save(method=method)


@pytest.mark.parametrize(
    "auth",
    [
        {"auth_kind": "header"},
        {"auth_kind": "query"},
        {"auth_kind": "bearer", "auth_name": "X-Key"},
        {"auth_kind": "none", "auth_name": "X-Key"},
        {"auth_kind": "none", "token": "abc"},
        {"auth_kind": "header", "auth_name": "Host"},
        {"auth_kind": "header", "auth_name": "content-length"},
        {"auth_kind": "header", "auth_name": "X-Key: a"},
        {"auth_kind": "header", "auth_name": "X\nY"},
        {"auth_kind": "other"},
    ],
)
def test_invalid_authentication(auth: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        IntegrationSave.model_validate({"name": "Inn", "base_url": "https://a.com", **auth})
