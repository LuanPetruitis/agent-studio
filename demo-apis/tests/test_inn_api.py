from collections.abc import Iterator
from datetime import UTC, date, datetime, tzinfo
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import main
from app.main import create_app, create_app_from_environment, get_today

TOKEN = "test-token"
# A Monday
TODAY = date(2027, 1, 4)


@pytest.fixture
def app() -> FastAPI:
    app = create_app(TOKEN)
    app.dependency_overrides[get_today] = lambda: TODAY
    return app


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        yield client


def booking(**changes: Any) -> dict[str, Any]:
    return {
        "room_id": "quarto-jardim",
        "check_in": "2027-01-11",
        "check_out": "2027-01-13",
        "guests": 2,
        "guest_name": "Ana Souza",
        **changes,
    }


def free_rooms(client: TestClient, check_in: str, check_out: str, guests: int = 1) -> list[str]:
    response = client.get(
        "/availability", params={"check_in": check_in, "check_out": check_out, "guests": guests}
    )
    assert response.status_code == 200, response.text
    return [room["id"] for room in response.json()["rooms"]]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/rooms"),
        ("GET", "/availability?check_in=2027-01-11&check_out=2027-01-12"),
        ("POST", "/bookings"),
        ("GET", "/bookings/MM-00000000"),
    ],
)
@pytest.mark.parametrize(
    "header", [None, "Bearer wrong", "Bearer ", f"Basic {TOKEN}", f"Bearer {TOKEN}x", TOKEN]
)
def test_every_route_needs_the_token(
    app: FastAPI, method: str, path: str, header: str | None
) -> None:
    headers = {"Authorization": header} if header is not None else {}

    response = TestClient(app).request(method, path, headers=headers)

    assert response.status_code == 401
    assert response.json() == {"detail": "Token ausente ou inválido."}
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_a_token_with_accents_is_refused_without_breaking(app: FastAPI) -> None:
    response = TestClient(app).get("/rooms", headers={b"Authorization": "Bearer maré".encode()})

    assert response.status_code == 401


def test_the_health_is_public(app: FastAPI) -> None:
    assert TestClient(app).get("/health").json() == {"status": "ok"}


def test_it_does_not_start_without_a_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEMO_API_TOKEN", raising=False)

    with pytest.raises(ValueError, match="DEMO_API_TOKEN"):
        create_app_from_environment()


def test_the_rooms_are_listed(client: TestClient) -> None:
    rooms = client.get("/rooms").json()

    assert [room["id"] for room in rooms] == ["suite-mar", "quarto-jardim", "chale-familia"]
    assert rooms[0] == {
        "id": "suite-mar",
        "name": "Suíte Mar",
        "description": "Cama de casal, varanda e vista para o mar",
        "max_guests": 2,
        "price_per_night_brl": 420,
    }


@pytest.mark.parametrize(
    ("check_in", "check_out", "expected"),
    [
        # From Monday to Friday: the night of Friday is not part of it
        ("2027-01-11", "2027-01-15", ["suite-mar", "quarto-jardim", "chale-familia"]),
        ("2027-01-15", "2027-01-16", ["quarto-jardim", "chale-familia"]),
        ("2027-01-16", "2027-01-17", ["chale-familia"]),
        ("2027-01-17", "2027-01-18", ["suite-mar", "quarto-jardim", "chale-familia"]),
        # One taken night in the middle is enough
        ("2027-01-14", "2027-01-18", ["chale-familia"]),
        # Today is allowed
        ("2027-01-04", "2027-01-05", ["suite-mar", "quarto-jardim", "chale-familia"]),
    ],
)
def test_the_calendar_follows_the_days_of_the_week(
    client: TestClient, check_in: str, check_out: str, expected: list[str]
) -> None:
    assert free_rooms(client, check_in, check_out) == expected


def test_today_is_the_day_in_brazil(monkeypatch: pytest.MonkeyPatch) -> None:
    class LateEvening(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:  # type: ignore[override]
            # Already the 5th in UTC, but 10 pm of the 4th in Brazil
            return datetime(2027, 1, 5, 1, 0, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(main, "datetime", LateEvening)

    assert get_today() == date(2027, 1, 4)


def test_only_rooms_that_fit_everyone_are_offered(client: TestClient) -> None:
    assert free_rooms(client, "2027-01-11", "2027-01-12", guests=3) == [
        "quarto-jardim",
        "chale-familia",
    ]
    assert free_rooms(client, "2027-01-11", "2027-01-12", guests=6) == []


def test_the_price_is_of_the_whole_stay(client: TestClient) -> None:
    response = client.get(
        "/availability", params={"check_in": "2027-01-11", "check_out": "2027-01-14"}
    )

    body = response.json()
    assert (body["nights"], body["guests"]) == (3, 1)
    assert [room["total_brl"] for room in body["rooms"]] == [1260, 840, 1680]


@pytest.mark.parametrize(
    ("check_in", "check_out", "message"),
    [
        ("2027-01-03", "2027-01-05", "A entrada não pode ser no passado. Hoje é 2027-01-04."),
        ("2027-01-11", "2027-01-11", "A saída precisa ser depois da entrada."),
        ("2027-01-12", "2027-01-11", "A saída precisa ser depois da entrada."),
        ("2027-01-11", "2027-02-11", "A estadia pode ter no máximo 30 noites."),
    ],
)
def test_impossible_dates_are_explained(
    client: TestClient, check_in: str, check_out: str, message: str
) -> None:
    dates = {"check_in": check_in, "check_out": check_out}

    consulted = client.get("/availability", params=dates)
    booked = client.post("/bookings", json=booking(**dates))

    assert (consulted.status_code, consulted.json()) == (422, {"detail": message})
    assert (booked.status_code, booked.json()) == (422, {"detail": message})


def test_the_longest_stay_is_accepted(client: TestClient) -> None:
    assert free_rooms(client, "2027-01-11", "2027-02-10") == ["chale-familia"]


@pytest.mark.parametrize(
    "changes",
    [
        {"check_in": "amanhã"},
        {"guests": 0},
        {"guests": 21},
        {"guest_name": ""},
        {"guest_name": "a" * 101},
    ],
)
def test_invalid_fields_are_refused(client: TestClient, changes: dict[str, Any]) -> None:
    response = client.post("/bookings", json=booking(**changes))

    assert response.status_code == 422
    # Says which field is wrong, so the agent can correct it
    assert response.json()["detail"][0]["loc"][-1] == next(iter(changes))


def test_a_booking_can_be_consulted_later(client: TestClient) -> None:
    created = client.post("/bookings", json=booking())

    assert created.status_code == 201
    body = created.json()
    code = body.pop("code")
    assert body == {
        "room_name": "Quarto Jardim",
        "check_in": "2027-01-11",
        "check_out": "2027-01-13",
        "guests": 2,
        "guest_name": "Ana Souza",
        "total_brl": 560,
    }
    assert client.get(f"/bookings/{code}").json() == created.json()
    assert client.get(f"/bookings/{code.lower()}").json() == created.json()


def test_a_booked_room_is_no_longer_free(client: TestClient) -> None:
    client.post("/bookings", json=booking())

    assert "quarto-jardim" not in free_rooms(client, "2027-01-12", "2027-01-14")
    repeated = client.post("/bookings", json=booking(guest_name="Bruno Lima"))

    assert repeated.status_code == 409
    assert repeated.json() == {"detail": "Quarto Jardim já está reservado em alguma dessas noites."}


def test_guests_can_leave_and_arrive_on_the_same_day(client: TestClient) -> None:
    client.post("/bookings", json=booking())

    assert "quarto-jardim" in free_rooms(client, "2027-01-13", "2027-01-14")
    assert "quarto-jardim" in free_rooms(client, "2027-01-10", "2027-01-11")


def test_a_booking_takes_only_its_own_room(client: TestClient) -> None:
    client.post("/bookings", json=booking())

    assert free_rooms(client, "2027-01-11", "2027-01-13") == ["suite-mar", "chale-familia"]


def test_a_booking_needs_a_free_room_that_exists_and_fits(client: TestClient) -> None:
    unknown = client.post("/bookings", json=booking(room_id="cobertura"))
    crowded = client.post("/bookings", json=booking(guests=4))
    taken = client.post("/bookings", json=booking(check_in="2027-01-16", check_out="2027-01-17"))

    assert (unknown.status_code, crowded.status_code, taken.status_code) == (404, 422, 409)
    assert "suite-mar, quarto-jardim, chale-familia" in unknown.json()["detail"]
    assert crowded.json() == {"detail": "Quarto Jardim recebe até 3 pessoas."}


def test_an_unknown_booking_is_not_found(client: TestClient) -> None:
    response = client.get("/bookings/MM-00000000")

    assert response.status_code == 404
    assert response.json() == {"detail": "Não encontramos a reserva 'MM-00000000'."}


def test_each_app_begins_without_bookings(client: TestClient) -> None:
    code = client.post("/bookings", json=booking()).json()["code"]
    other = TestClient(create_app(TOKEN), headers={"Authorization": f"Bearer {TOKEN}"})

    assert other.get(f"/bookings/{code}").status_code == 404


def test_the_documentation_is_ready_to_become_tools(app: FastAPI) -> None:
    operations = {
        operation["operationId"]: operation
        for path in app.openapi()["paths"].values()
        for operation in path.values()
    }

    assert set(operations) == {"list_rooms", "check_availability", "create_booking", "get_booking"}
    for operation in operations.values():
        assert operation["summary"]
        assert operation["description"]
        assert operation["security"] == [{"HTTPBearer": []}]
        for parameter in operation.get("parameters", []):
            assert parameter["description"], parameter["name"]
