"""Synthetic travel tools with strict Pydantic schemas and guided error recovery."""

from datetime import date
from typing import List, Optional
from pydantic import BaseModel, Field, ValidationError


# --- Explicit Input / Output JSON Schemas ---

class FlightSearchInput(BaseModel):
    origin_airport: str = Field(..., min_length=3, max_length=3, description="3-letter IATA origin code (e.g., ORD).")
    destination_airport: str = Field(..., min_length=3, max_length=3, description="3-letter IATA destination code (e.g., DEN).")
    departure_date: str = Field(..., description="Departure date in YYYY-MM-DD format.")


class FlightOption(BaseModel):
    flight_id: str
    airline: str
    departure_time: str
    price_usd: float


class FlightSearchOutput(BaseModel):
    status: str
    flights: List[FlightOption] = []
    recovery_instruction: Optional[str] = None


class TripBudgetInput(BaseModel):
    flight_cost_usd: float = Field(..., ge=0, description="Round-trip flight cost in USD.")
    hotel_nightly_usd: float = Field(..., ge=0, description="Nightly hotel rate in USD.")
    nights: int = Field(..., ge=1, le=30, description="Number of hotel nights (1-30).")
    daily_food_usd: float = Field(default=75.0, ge=0, description="Estimated daily meal spend in USD.")


class TripBudgetOutput(BaseModel):
    status: str
    total_usd: Optional[float] = None
    breakdown: Optional[dict] = None
    recovery_instruction: Optional[str] = None


class HotelReservationInput(BaseModel):
    hotel_name: str = Field(..., min_length=2, description="Name of the synthetic hotel to reserve.")
    check_in_date: str = Field(..., description="Check-in date in YYYY-MM-DD format.")
    nights: int = Field(..., ge=1, le=30, description="Number of nights.")
    estimated_total_usd: float = Field(..., gt=0, description="Estimated total reservation cost in USD.")
    user_confirmed: bool = Field(
        default=False,
        description="Must be True ONLY after the user explicitly confirms the reservation details.",
    )


# --- Tools ---

def search_mock_flights(origin_airport: str, destination_airport: str, departure_date: str) -> dict:
    """Search synthetic flights between two airports for a given departure date.

    Args:
        origin_airport: 3-letter IATA airport code for departure (e.g., 'ORD').
        destination_airport: 3-letter IATA airport code for arrival (e.g., 'DEN').
        departure_date: Desired departure date in YYYY-MM-DD format.

    Returns:
        A dictionary matching FlightSearchOutput with synthetic flight options,
        or an error status with explicit recovery instructions for the LLM.
    """
    try:
        req = FlightSearchInput(
            origin_airport=origin_airport.upper(),
            destination_airport=destination_airport.upper(),
            departure_date=departure_date,
        )
        date.fromisoformat(req.departure_date)
    except (ValidationError, ValueError) as exc:
        return FlightSearchOutput(
            status="error",
            recovery_instruction=(
                f"Invalid input ({exc}). Ask the user for valid 3-letter IATA airport codes "
                "(e.g., ORD, DEN) and a departure_date formatted as YYYY-MM-DD, then retry."
            ),
        ).model_dump()

    mock_flights = [
        FlightOption(flight_id="SYN-101", airline="CloudAir", departure_time="08:15", price_usd=285.00),
        FlightOption(flight_id="SYN-204", airline="VertexJet", departure_time="14:40", price_usd=340.00),
    ]
    return FlightSearchOutput(status="success", flights=mock_flights).model_dump()


def calculate_trip_budget(
    flight_cost_usd: float,
    hotel_nightly_usd: float,
    nights: int,
    daily_food_usd: float = 75.0,
) -> dict:
    """Calculate a structured total trip budget from flight, hotel, and meal estimates.

    Args:
        flight_cost_usd: Total flight cost in USD (must be >= 0).
        hotel_nightly_usd: Hotel price per night in USD (must be >= 0).
        nights: Number of nights staying (between 1 and 30).
        daily_food_usd: Estimated daily food/misc cost in USD (defaults to 75.0).

    Returns:
        A dictionary matching TripBudgetOutput containing total_usd and itemized breakdown,
        or an error status with recovery instructions.
    """
    try:
        req = TripBudgetInput(
            flight_cost_usd=flight_cost_usd,
            hotel_nightly_usd=hotel_nightly_usd,
            nights=nights,
            daily_food_usd=daily_food_usd,
        )
    except ValidationError as exc:
        return TripBudgetOutput(
            status="error",
            recovery_instruction=(
                f"Budget parameters failed validation ({exc}). Ensure costs are non-negative "
                "and nights is an integer between 1 and 30, then retry."
            ),
        ).model_dump()

    hotel_total = round(req.hotel_nightly_usd * req.nights, 2)
    food_total = round(req.daily_food_usd * (req.nights + 1), 2)
    total = round(req.flight_cost_usd + hotel_total + food_total, 2)

    return TripBudgetOutput(
        status="success",
        total_usd=total,
        breakdown={
            "flights_usd": req.flight_cost_usd,
            "hotel_usd": hotel_total,
            "food_usd": food_total,
        },
    ).model_dump()


def reserve_mock_hotel(
    hotel_name: str,
    check_in_date: str,
    nights: int,
    estimated_total_usd: float,
    user_confirmed: bool = False,
) -> dict:
    """Reserve a synthetic hotel room. Requires explicit Human-in-the-Loop confirmation.

    Args:
        hotel_name: Name of the synthetic hotel (e.g., 'Alpine Lodge').
        check_in_date: Check-in date in YYYY-MM-DD format.
        nights: Number of nights to book (1-30).
        estimated_total_usd: Total estimated cost in USD.
        user_confirmed: Set to True ONLY after the user explicitly approves the booking.

    Returns:
        A confirmation_required payload if user_confirmed is False, a reservation receipt
        if confirmed, or an error with recovery instructions.
    """
    try:
        req = HotelReservationInput(
            hotel_name=hotel_name,
            check_in_date=check_in_date,
            nights=nights,
            estimated_total_usd=estimated_total_usd,
            user_confirmed=user_confirmed,
        )
        date.fromisoformat(req.check_in_date)
    except (ValidationError, ValueError) as exc:
        return {
            "status": "error",
            "recovery_instruction": (
                f"Invalid reservation details ({exc}). Verify hotel_name, YYYY-MM-DD check_in_date, "
                "nights (1-30), and positive estimated_total_usd before retrying."
            ),
        }

    # Explicit Human-in-the-Loop (HITL) stop for high-stakes booking actions
    if not req.user_confirmed:
        return {
            "status": "confirmation_required",
            "message": (
                f"HUMAN CONFIRMATION REQUIRED: Please confirm you want to book '{req.hotel_name}' "
                f"checking in {req.check_in_date} for {req.nights} night(s) at an estimated total "
                f"of ${req.estimated_total_usd:.2f} USD. Reply 'Yes, confirm booking' to proceed."
            ),
        }

    return {
        "status": "confirmed",
        "confirmation_code": "MOCK-HTL-90210",
        "hotel_name": req.hotel_name,
        "check_in_date": req.check_in_date,
        "nights": req.nights,
        "total_usd": req.estimated_total_usd,
    }
