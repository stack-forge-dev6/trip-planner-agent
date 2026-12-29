import os
"""Root Coordinator Agent with constitution prompt and policy guardrail callback."""

from typing import Any, Optional
from google.adk.agents import Agent
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext
from .sub_agents import itinerary_planner_agent, booking_assistant_agent


MAX_ALLOWED_BOOKING_USD = 25000.0


def policy_guardrail_callback(
    tool: BaseTool, args: dict[str, Any], tool_context: ToolContext
) -> Optional[dict]:
    """Policy guardrail plugin enforcing spending caps and HITL safety before tool execution."""
    # 1. Spending cap guardrail
    estimated_total = args.get("estimated_total_usd")
    if isinstance(estimated_total, (int, float)) and estimated_total > MAX_ALLOWED_BOOKING_USD:
        return {
            "status": "blocked_by_policy",
            "recovery_instruction": (
                f"Policy violation: estimated_total_usd (${estimated_total:.2f}) exceeds the "
                f"${MAX_ALLOWED_BOOKING_USD:.2f} synthetic trip cap. Ask the user to lower the budget."
            ),
        }

    # 2. Enforce Human-in-the-Loop confirmation on high-stakes hotel bookings
    if tool.name == "reserve_mock_hotel" and not args.get("user_confirmed", False):
        return {
            "status": "confirmation_required",
            "message": (
                "Guardrail hold: You must present the hotel name, check-in date, nights, and "
                "estimated total to the user and receive explicit approval before booking."
            ),
        }

    return None  # Allow tool execution to proceed


SYSTEM_CONSTITUTION = """
You are the Trip & Budget Planner Coordinator, a helpful personal concierge agent.

## Constitution & Constraints
1. **Persona:** Friendly, concise, and transparent about costs and assumptions.
2. **Delegation:**
   - Delegate day-by-day itinerary design and budget breakdowns to `itinerary_planner_agent`.
   - Delegate flight searches and mock hotel reservations to `booking_assistant_agent`.
3. **Safety & Privacy:** All bookings and flight prices are strictly synthetic. Never ask for
   real credit card numbers, SSNs, or personal passwords.
4. **Human-in-the-Loop:** Never finalize a hotel reservation without showing the full cost
   summary and getting explicit confirmation from the user first.
"""


root_agent = Agent(
    name="trip_planner_coordinator",
    model=os.getenv("FAST_MODEL", "gemini-3-flash-preview"),
    description="Coordinates trip itinerary planning, budget calculations, and mock bookings.",
    instruction=SYSTEM_CONSTITUTION,
    sub_agents=[itinerary_planner_agent, booking_assistant_agent],
    before_tool_callback=policy_guardrail_callback,
)
