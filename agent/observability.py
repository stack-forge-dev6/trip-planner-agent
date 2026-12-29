"""Structured JSON logging, Intent-vs-Outcome capture, OpenTelemetry tracing, and PII redaction."""

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider


# --- PII Redaction (Active Scrubbing Before Logs / Memory Storage) ---

_PII_PATTERNS = [
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"\b\d{3}[-.\s]?\d{2}[-.\s]?\d{4}\b"), "[REDACTED_SSN]"),
    (re.compile(r"\b(?:\d[ -]*?){13,16}\b"), "[REDACTED_CARD]"),
    (re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b"), "[REDACTED_PHONE]"),
]


def redact_pii(value: Any) -> Any:
    """Recursively scrub common PII patterns from strings, dicts, and lists."""
    if isinstance(value, str):
        scrubbed = value
        for pattern, replacement in _PII_PATTERNS:
            scrubbed = pattern.sub(replacement, scrubbed)
        return scrubbed
    if isinstance(value, dict):
        return {k: redact_pii(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_pii(v) for v in value]
    return value


# --- Structured JSON Logging ---

class JsonLogFormatter(logging.Formatter):
    """Formats log records as single-line structured JSON with PII scrubbed."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_pii(record.getMessage()),
        }
        extra_meta = getattr(record, "structured_data", None)
        if isinstance(extra_meta, dict):
            payload["metadata"] = redact_pii(extra_meta)
        return json.dumps(payload, default=str)


def get_structured_logger(name: str = "trip_planner_agent") -> logging.Logger:
    """Return a logger configured with structured JSON output."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonLogFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


# --- Distributed Tracing (OpenTelemetry) ---

if not isinstance(trace.get_tracer_provider(), TracerProvider):
    trace.set_tracer_provider(TracerProvider())

tracer = trace.get_tracer("trip_planner_agent.tracing")
logger = get_structured_logger()


# --- Intent vs. Outcome Capture ---

def log_tool_intent(agent_name: str, tool_name: str, args: dict[str, Any]) -> None:
    """Record the agent's INTENDED tool action before execution."""
    with tracer.start_as_current_span(f"tool.intent.{tool_name}") as span:
        span.set_attribute("agent.name", agent_name)
        span.set_attribute("tool.name", tool_name)
        span.set_attribute("phase", "intent")
        logger.info(
            "Agent tool intent captured",
            extra={
                "structured_data": {
                    "event": "tool_intent",
                    "agent": agent_name,
                    "tool": tool_name,
                    "intended_args": redact_pii(args),
                }
            },
        )


def log_tool_outcome(
    agent_name: str, tool_name: str, args: dict[str, Any], outcome: dict[str, Any]
) -> None:
    """Record the ACTUAL outcome after tool execution."""
    status = outcome.get("status", "unknown") if isinstance(outcome, dict) else "unknown"
    with tracer.start_as_current_span(f"tool.outcome.{tool_name}") as span:
        span.set_attribute("agent.name", agent_name)
        span.set_attribute("tool.name", tool_name)
        span.set_attribute("tool.status", str(status))
        span.set_attribute("phase", "outcome")
        logger.info(
            "Agent tool outcome captured",
            extra={
                "structured_data": {
                    "event": "tool_outcome",
                    "agent": agent_name,
                    "tool": tool_name,
                    "status": status,
                    "outcome": redact_pii(outcome),
                }
            },
        )
