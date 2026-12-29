"""Root Coordinator Agent with constitution prompt, guardrails, observability, and async memory."""

import os
from typing import Any, Optional

from google.adk.agents import Agent
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext

from .memory import PersistentSessionStore, schedule_async_memory_consolidation
from .observability import log_tool_intent, log_tool_outcome
from .sub_agents import booking_assistant_agent, itinerary_planner_agent


MAX_ALLOWED_BOOKING_USD = 25000.0
session_store = PersistentSessionStore()


def policy_guardrail_and_intent_callback(
    tool: BaseTool, args: dict[str, Any], tool_context: ToolContext
) -> Optional[dict]:
    """Log intended action and enforce spending-cap + HITL guardrails before tool execution."""
    log_tool_intent("trip_planner_coordinator", tool.name, args)

    # 1. Spending cap guardrail
    estimated_total = args.get("estimated_total_usd")
    if isinstance(estimated_total, (int, float)) and estimated_total > MAX_ALLOWED_BOOKING_USD:
        blocked = {
            "status": "blocked_by_policy",
            "recovery_instruction": (
                f"Policy violation: estimated_total_usd (${estimated_total:.2f}) exceeds the "
                f"${MAX_ALLOWED_BOOKING_USD:.2f} synthetic trip cap. Ask the user to lower the budget."
            ),
        }
        log_tool_outcome("trip_planner_coordinator", tool.name, args, blocked)
        return blocked

    # 2. Enforce Human-in-the-Loop confirmation on high-stakes hotel bookings
    if tool.name == "reserve_mock_hotel" and not args.get("user_confirmed", False):
        hold = {
            "status": "confirmation_required",
            "message": (
                "Guardrail hold: You must present the hotel name, check-in date, nights, and "
                "estimated total to the user and receive explicit approval before booking."
            ),
        }
        log_tool_outcome("trip_planner_coordinator", tool.name, args, hold)
        return hold

    return None


def outcome_and_memory_callback(
    tool: BaseTool, args: dict[str, Any], tool_context: ToolContext, tool_response: dict
) -> Optional[dict]:
    """Capture actual tool outcome and trigger non-blocking async memory consolidation."""
    log_tool_outcome("trip_planner_coordinator", tool.name, args, tool_response)

    session_id = getattr(getattr(tool_context, "session", None), "id", "default-session")
    schedule_async_memory_consolidation(
        session_store,
        session_id=str(session_id),
        event_summary={"tool": tool.name, "args": args, "response": tool_response},
    )
    return None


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
    before_tool_callback=policy_guardrail_and_intent_callback,
    after_tool_callback=outcome_and_memory_callback,
)
