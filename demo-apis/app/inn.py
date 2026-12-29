"""The fictional inn: its rooms, its calendar and its bookings. It knows nothing about HTTP."""

import secrets
from dataclasses import dataclass, field
from datetime import date, timedelta

MAX_NIGHTS = 30

FRIDAY, SATURDAY = 4, 5


@dataclass(frozen=True)
class Room:
    id: str
    name: str
    description: str
    max_guests: int
    price_per_night_brl: int
    # Nights that are always taken (Monday is 0). With a fixed rule instead of random bookings,
    # we know the right answer for any date, so we can tell if an agent was right
    busy_weekdays: frozenset[int]


ROOMS = (
    Room(
        id="suite-mar",
        name="Suíte Mar",
        description="Cama de casal, varanda e vista para o mar",
        max_guests=2,
        price_per_night_brl=420,
        busy_weekdays=frozenset({FRIDAY, SATURDAY}),
    ),
    Room(
        id="quarto-jardim",
        name="Quarto Jardim",
        description="Cama de casal e uma de solteiro, de frente para o jardim",
        max_guests=3,
        price_per_night_brl=280,
        busy_weekdays=frozenset({SATURDAY}),
    ),
    Room(
        id="chale-familia",
        name="Chalé Família",
        description="Dois quartos, cozinha e rede na varanda",
        max_guests=5,
        price_per_night_brl=560,
        busy_weekdays=frozenset(),
    ),
)


@dataclass(frozen=True)
class Stay:
    check_in: date
    check_out: date

    @property
    def nights(self) -> list[date]:
        """The nights slept there. The day of the check-out is not one of them."""
        total = (self.check_out - self.check_in).days
        return [self.check_in + timedelta(days=day) for day in range(total)]


@dataclass(frozen=True)
class Booking:
    code: str
    room: Room
    stay: Stay
    guests: int
    guest_name: str

    @property
    def total_brl(self) -> int:
        return price(self.room, self.stay)


class InnError(Exception):
    """Something the inn cannot do. The message is for the guest."""


class InvalidStayError(InnError):
    pass


class UnknownRoomError(InnError):
    pass


class TooManyGuestsError(InnError):
    pass


class RoomTakenError(InnError):
    pass


class UnknownBookingError(InnError):
    pass


def price(room: Room, stay: Stay) -> int:
    return room.price_per_night_brl * len(stay.nights)


@dataclass
class Inn:
    """Keeps the bookings in memory: restarting the service brings back the initial state."""

    bookings: dict[str, Booking] = field(default_factory=dict)

    def find_free_rooms(self, stay: Stay, guests: int, today: date) -> list[Room]:
        check_stay(stay, today)
        return [room for room in ROOMS if room.max_guests >= guests and self._is_free(room, stay)]

    def book(self, room_id: str, stay: Stay, guests: int, guest_name: str, today: date) -> Booking:
        check_stay(stay, today)
        room = next((room for room in ROOMS if room.id == room_id), None)
        if room is None:
            known = ", ".join(room.id for room in ROOMS)
            raise UnknownRoomError(f"Não existe o quarto '{room_id}'. Os quartos são: {known}.")
        if guests > room.max_guests:
            raise TooManyGuestsError(f"{room.name} recebe até {room.max_guests} pessoas.")
        if not self._is_free(room, stay):
            raise RoomTakenError(f"{room.name} já está reservado em alguma dessas noites.")
        code = f"MM-{secrets.token_hex(4).upper()}"
        booking = Booking(code, room, stay, guests, guest_name)
        self.bookings[code] = booking
        return booking

    def find_booking(self, code: str) -> Booking:
        booking = self.bookings.get(code.strip().upper())
        if booking is None:
            raise UnknownBookingError(f"Não encontramos a reserva '{code}'.")
        return booking

    def _is_free(self, room: Room, stay: Stay) -> bool:
        if any(night.weekday() in room.busy_weekdays for night in stay.nights):
            return False
        # Two stays clash only if each one starts before the other ends, so a guest can
        # arrive on the day another one leaves
        return not any(
            booking.room.id == room.id
            and booking.stay.check_in < stay.check_out
            and stay.check_in < booking.stay.check_out
            for booking in self.bookings.values()
        )


def check_stay(stay: Stay, today: date) -> None:
    if stay.check_in < today:
        raise InvalidStayError(f"A entrada não pode ser no passado. Hoje é {today.isoformat()}.")
    if stay.check_out <= stay.check_in:
        raise InvalidStayError("A saída precisa ser depois da entrada.")
    if (stay.check_out - stay.check_in).days > MAX_NIGHTS:
        raise InvalidStayError(f"A estadia pode ter no máximo {MAX_NIGHTS} noites.")
