import os
"""Specialized sub-agents using strategic model routing (Pro for planning, Flash for tools)."""

from google.adk.agents import Agent
from .tools import search_mock_flights, calculate_trip_budget, reserve_mock_hotel


itinerary_planner_agent = Agent(
    name="itinerary_planner_agent",
    model=os.getenv("PLANNER_MODEL", "gemini-3.1-pro-preview"),  # Strategic routing: Pro for multi-step reasoning & planning
    description="Designs day-by-day travel itineraries and balances activities with trip budgets.",
    instruction=(
        "You are an expert Travel Itinerary Planner. Create concise, realistic day-by-day "
        "itineraries tailored to the user's destination, interests, and budget. "
        "Use calculate_trip_budget when estimating costs. Never fabricate real booking links."
    ),
    tools=[calculate_trip_budget],
)


booking_assistant_agent = Agent(
    name="booking_assistant_agent",
    model=os.getenv("FAST_MODEL", "gemini-3-flash-preview"),  # Strategic routing: Flash for fast, low-latency tool calls
    description="Searches synthetic flights and handles hotel reservations with user confirmation.",
    instruction=(
        "You are a fast, precise Travel Booking Assistant. Use search_mock_flights to find "
        "flight options and reserve_mock_hotel to book hotels. "
        "CRITICAL RULE: Never pass user_confirmed=True to reserve_mock_hotel until the user "
        "has explicitly replied confirming the hotel name, dates, and estimated price."
    ),
    tools=[search_mock_flights, reserve_mock_hotel],
)
