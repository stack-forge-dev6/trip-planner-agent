"""Persistent session state, history compaction, and async background memory consolidation."""

import asyncio
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from .observability import logger, redact_pii, tracer


DEFAULT_DB_PATH = Path(".trip_planner_sessions.db")


class PersistentSessionStore:
    """SQLite-backed persistent store for conversational history and trip memory across turns."""

    def __init__(self, db_path: Path = DEFAULT_DB_PATH) -> None:
        self.db_path = db_path
        self._init_schema()

    def _init_schema(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS session_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS consolidated_memories (
                    session_id TEXT PRIMARY KEY,
                    summary_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    def append_event(self, session_id: str, role: str, content: str) -> None:
        """Persist a PII-scrubbed turn event."""
        clean_content = redact_pii(content)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO session_events (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (session_id, role, clean_content, datetime.now(timezone.utc).isoformat()),
            )

    def load_history(self, session_id: str) -> List[Dict[str, str]]:
        """Retrieve stored conversation events for a session."""
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT role, content FROM session_events WHERE session_id = ? ORDER BY id ASC",
                (session_id,),
            ).fetchall()
        return [{"role": r, "content": c} for r, c in rows]

    def save_consolidated_memory(self, session_id: str, summary: Dict[str, Any]) -> None:
        """Upsert compacted/consolidated session memory."""
        clean_summary = redact_pii(summary)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO consolidated_memories (session_id, summary_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    summary_json = excluded.summary_json,
                    updated_at = excluded.updated_at
                """,
                (session_id, json.dumps(clean_summary), datetime.now(timezone.utc).isoformat()),
            )


def compact_conversation_history(
    messages: List[Dict[str, str]],
    max_recent_turns: int = 6,
    max_summary_chars: int = 600,
) -> List[Dict[str, str]]:
    """Manage context bloat via sliding-window retention + older-turn summarization."""
    if len(messages) <= max_recent_turns:
        return messages

    older = messages[:-max_recent_turns]
    recent = messages[-max_recent_turns:]

    condensed_snippets = [f"{m['role']}: {m['content'][:120]}" for m in older]
    summary_text = " | ".join(condensed_snippets)[:max_summary_chars]
    summary_entry = {
        "role": "system",
        "content": f"[Compacted prior history ({len(older)} turns)]: {summary_text}",
    }
    return [summary_entry] + recent


async def _consolidate_memory_worker(
    store: PersistentSessionStore, session_id: str, event_summary: Dict[str, Any]
) -> None:
    """Background coroutine that persists and compacts session memory without blocking the UI."""
    with tracer.start_as_current_span("memory.async_consolidation") as span:
        span.set_attribute("session.id", session_id)
        await asyncio.sleep(0)  # Yield control to keep response path non-blocking
        store.append_event(session_id, "tool_event", json.dumps(event_summary))
        history = store.load_history(session_id)
        compacted = compact_conversation_history(history)
        store.save_consolidated_memory(
            session_id,
            {"turn_count": len(history), "compacted_window": compacted},
        )
        logger.info(
            "Async memory consolidation completed",
            extra={"structured_data": {"session_id": session_id, "turn_count": len(history)}},
        )


def schedule_async_memory_consolidation(
    store: PersistentSessionStore, session_id: str, event_summary: Dict[str, Any]
) -> None:
    """Fire-and-forget async memory consolidation when inside an active event loop."""
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_consolidate_memory_worker(store, session_id, event_summary))
    except RuntimeError:
        # Fallback for synchronous unit test callers
        asyncio.run(_consolidate_memory_worker(store, session_id, event_summary))
