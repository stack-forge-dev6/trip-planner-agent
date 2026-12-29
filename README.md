# Synthetic Trip & Budget Planner Agent (Google ADK)

> **Synthetic Example Notice:** All flights, hotels, confirmation codes, and prices in this repository are 100% synthetic/mock data created for educational assessment purposes. No production, internal, or customer data is used.

## Problem & Solution
Planning a multi-day trip while keeping flights, lodging, and daily expenses within a budget is manual and error-prone. This **Concierge Agent** uses Google's Agent Development Kit (**ADK-Python**) to coordinate specialized sub-agents that search synthetic flights, build day-by-day itineraries, calculate itemized budgets, and enforce explicit Human-in-the-Loop (HITL) approval before any mock booking is finalized.

## Architecture & AgentOps Highlights
- **Tool & Interface Design (`agent/tools.py`):** Specific tool names (`search_mock_flights`, `calculate_trip_budget`, `reserve_mock_hotel`), comprehensive docstrings, strict Pydantic input/output JSON schemas, and guided error-recovery instructions.
- **Context & Memory (`agent/memory.py`):** Constitution-style system prompt, persistent SQLite session storage, sliding-window history compaction, and non-blocking `asyncio` background memory consolidation.
- **Orchestration & Logic (`agent/agent.py`, `agent/sub_agents.py`):** Coordinator multi-agent pattern with strategic model routing (Gemini Pro for planning, Gemini Flash for fast tool calls), spending-cap policy guardrails (`before_tool_callback`), and mandatory Human-in-the-Loop booking confirmation.
- **Observability & Tracing (`agent/observability.py`):** Structured JSON logging, before/after Intent-vs-Outcome capture, OpenTelemetry distributed tracing spans, and active PII redaction prior to logging or memory persistence.
- **Infrastructure & CI/CD (`evals/`, `infra/`, `agent/secrets.py`):** Automated golden-dataset evaluation suite (`pytest`), Terraform IaC (`infra/main.tf`), and Google Cloud Secret Manager integration with zero hardcoded secrets.

## Quick Start (ADK CLI)

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -e ".[dev]"

    cp .env.example agent/.env
    # Fill in GOOGLE_CLOUD_PROJECT in agent/.env

    # Run interactive CLI or Web UI via ADK CLI
    adk run agent
    adk web

## Run Automated Evaluations

    pytest -v
