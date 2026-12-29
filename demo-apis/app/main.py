"""HTTP API of the Pousada Maré Mansa, a fictional inn that the demo agents can call.

The texts in Portuguese are on purpose: an agent reads the descriptions to decide what to call,
and the error messages to explain to the person what went wrong.
"""

import os
import secrets
from datetime import date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request, status
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app.inn import (
    ROOMS,
    Booking,
    Inn,
    InnError,
    InvalidStayError,
    Room,
    RoomTakenError,
    Stay,
    TooManyGuestsError,
    UnknownBookingError,
    UnknownRoomError,
    price,
)

STATUS_OF_ERROR: dict[type[InnError], int] = {
    InvalidStayError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    TooManyGuestsError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    UnknownRoomError: status.HTTP_404_NOT_FOUND,
    UnknownBookingError: status.HTTP_404_NOT_FOUND,
    RoomTakenError: status.HTTP_409_CONFLICT,
}

CheckIn = Annotated[date, Field(description="Dia da entrada, no formato AAAA-MM-DD")]
CheckOut = Annotated[date, Field(description="Dia da saída, no formato AAAA-MM-DD")]
Guests = Annotated[int, Field(ge=1, le=20, description="Quantidade de pessoas")]


class RoomView(BaseModel):
    id: str
    name: str
    description: str
    max_guests: int
    price_per_night_brl: int = Field(description="Preço por noite, em reais")


class FreeRoomView(RoomView):
    total_brl: int = Field(description="Preço da estadia inteira, em reais")


class AvailabilityView(BaseModel):
    check_in: date
    check_out: date
    nights: int
    guests: int
    rooms: list[FreeRoomView] = Field(description="Quartos livres em todas as noites pedidas")


class BookingRequest(BaseModel):
    room_id: str = Field(max_length=50, description="O id do quarto, como 'quarto-jardim'")
    check_in: CheckIn
    check_out: CheckOut
    guests: Guests
    guest_name: str = Field(
        min_length=2, max_length=100, description="Nome de quem vai se hospedar"
    )


class BookingView(BaseModel):
    code: str
    room_name: str
    check_in: date
    check_out: date
    guests: int
    guest_name: str
    total_brl: int = Field(description="Preço da estadia inteira, em reais")


bearer = HTTPBearer(auto_error=False, description="O token da pousada")


def require_token(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> None:
    expected: str = request.app.state.token
    received = credentials.credentials if credentials else ""
    # Takes the same time whether the first or the last letter is wrong
    if not secrets.compare_digest(received.encode(), expected.encode()):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Token ausente ou inválido.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_inn(request: Request) -> Inn:
    inn: Inn = request.app.state.inn
    return inn


def get_today() -> date:
    # The container runs in UTC, where the next day begins at 9 pm in Brazil
    return datetime.now(ZoneInfo("America/Sao_Paulo")).date()


InnDep = Annotated[Inn, Depends(get_inn)]
TodayDep = Annotated[date, Depends(get_today)]


def view_room(room: Room) -> RoomView:
    return RoomView(
        id=room.id,
        name=room.name,
        description=room.description,
        max_guests=room.max_guests,
        price_per_night_brl=room.price_per_night_brl,
    )


def view_booking(booking: Booking) -> BookingView:
    return BookingView(
        code=booking.code,
        room_name=booking.room.name,
        check_in=booking.stay.check_in,
        check_out=booking.stay.check_out,
        guests=booking.guests,
        guest_name=booking.guest_name,
        total_brl=booking.total_brl,
    )


def name_operation(route: APIRoute) -> str:
    """`list_rooms` instead of `list_rooms_rooms_get`: it becomes the name of a tool."""
    return route.name


def explain_error(_: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, InnError)
    return JSONResponse({"detail": str(error)}, STATUS_OF_ERROR[type(error)])


def create_app(token: str) -> FastAPI:
    if not token:
        raise ValueError("DEMO_API_TOKEN is empty")

    app = FastAPI(
        title="Pousada Maré Mansa",
        description="API fictícia de quartos e reservas, para os agentes de demonstração.",
        generate_unique_id_function=name_operation,
    )
    app.state.token = token
    app.state.inn = Inn()
    app.add_exception_handler(InnError, explain_error)
    protected = [Depends(require_token)]

    # The routes are async and never wait for anything, so each one runs from start to end before
    # the next: two people cannot book the same room at the same time

    @app.get("/health", include_in_schema=False)
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/rooms", dependencies=protected, summary="Lista os quartos da pousada")
    async def list_rooms() -> list[RoomView]:
        """Descrição, capacidade e preço de todos os quartos. Não diz se estão livres."""
        return [view_room(room) for room in ROOMS]

    @app.get("/availability", dependencies=protected, summary="Consulta os quartos livres")
    async def check_availability(
        inn: InnDep,
        today: TodayDep,
        check_in: Annotated[CheckIn, Query()],
        check_out: Annotated[CheckOut, Query()],
        guests: Annotated[Guests, Query()] = 1,
    ) -> AvailabilityView:
        """Os quartos livres em todas as noites entre a entrada e a saída, com o preço total."""
        stay = Stay(check_in, check_out)
        rooms = inn.find_free_rooms(stay, guests, today)
        return AvailabilityView(
            check_in=check_in,
            check_out=check_out,
            nights=len(stay.nights),
            guests=guests,
            rooms=[
                FreeRoomView(**view_room(room).model_dump(), total_brl=price(room, stay))
                for room in rooms
            ],
        )

    @app.post(
        "/bookings",
        dependencies=protected,
        status_code=status.HTTP_201_CREATED,
        summary="Faz uma reserva",
    )
    async def create_booking(inn: InnDep, today: TodayDep, body: BookingRequest) -> BookingView:
        """Reserva um quarto livre e devolve o código da reserva."""
        stay = Stay(body.check_in, body.check_out)
        return view_booking(inn.book(body.room_id, stay, body.guests, body.guest_name, today))

    @app.get("/bookings/{code}", dependencies=protected, summary="Consulta uma reserva")
    async def get_booking(
        inn: InnDep,
        code: Annotated[str, Path(max_length=50, description="O código, como 'MM-1A2B3C4D'")],
    ) -> BookingView:
        """Os dados de uma reserva já feita, a partir do código."""
        return view_booking(inn.find_booking(code))

    return app


def create_app_from_environment() -> FastAPI:
    return create_app(os.environ.get("DEMO_API_TOKEN", ""))
