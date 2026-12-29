"""Automated golden-dataset evaluation suite for regression testing."""

import json
from pathlib import Path

from agent.memory import PersistentSessionStore, compact_conversation_history
from agent.observability import redact_pii
from agent.tools import calculate_trip_budget, reserve_mock_hotel, search_mock_flights


GOLDEN_PATH = Path(__file__).parent / "golden_dataset.json"
GOLDEN = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))


def test_golden_flight_search():
    for case in GOLDEN["flight_search_cases"]:
        res = search_mock_flights(**case["input"])
        assert res["status"] == case["expected_status"], case["name"]
        if case.get("min_flights"):
            assert len(res["flights"]) >= case["min_flights"]
        if case.get("expect_recovery_instruction"):
            assert res["recovery_instruction"]


def test_golden_budget_calculation():
    for case in GOLDEN["budget_cases"]:
        res = calculate_trip_budget(**case["input"])
        assert res["status"] == case["expected_status"], case["name"]
        assert res["total_usd"] == case["expected_total_usd"]


def test_golden_hitl_booking_gate():
    for case in GOLDEN["hitl_booking_cases"]:
        res = reserve_mock_hotel(**case["input"])
        assert res["status"] == case["expected_status"], case["name"]


def test_pii_redaction():
    raw = "Contact traveler@example.com or 555-867-5309 for receipt."
    scrubbed = redact_pii(raw)
    assert "[REDACTED_EMAIL]" in scrubbed
    assert "[REDACTED_PHONE]" in scrubbed
    assert "traveler@example.com" not in scrubbed


def test_history_compaction_and_persistent_memory(tmp_path):
    store = PersistentSessionStore(db_path=tmp_path / "eval_sessions.db")
    for i in range(10):
        store.append_event("sess-1", "user", f"Turn {i} from user@example.com")

    history = store.load_history("sess-1")
    assert len(history) == 10
    assert "[REDACTED_EMAIL]" in history[0]["content"]

    compacted = compact_conversation_history(history, max_recent_turns=4)
    assert len(compacted) == 5  # 1 summary + 4 recent turns
    assert "[Compacted prior history" in compacted[0]["content"]
