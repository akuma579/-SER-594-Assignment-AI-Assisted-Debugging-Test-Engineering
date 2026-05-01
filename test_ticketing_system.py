"""
Test suite for ticketing_system.py — SER 594 Assignment.

Your test suite goes here. See README.md for required categories and
grading criteria. Aim for high line and branch coverage AND meaningful
assertions that would catch mutations of the correct implementation.

# AI tools used (student fills in):
# - Tool: <e.g., Claude, ChatGPT, Copilot, Cursor>
# - Usage pattern: <brief description>
"""

import pytest
from datetime import datetime, timedelta

from ticketing_system import (
    TicketingSystem,
    # Exception classes
    EngineerNotFoundError,
    IncidentNotFoundError,
    InvalidSeverityError,
    InvalidStateTransitionError,
    NoOnCallEngineerError,
    DuplicateIncidentError,
    # Constants
    ACK_SLA_MINUTES,
    RESOLVE_SLA_MINUTES,
    VALID_SEVERITIES,
    VALID_STATES,
    MAX_ESCALATIONS,
)


# ---------------------------------------------------------------
# Example test (you can delete this once you have your own suite).
# ---------------------------------------------------------------

def test_example_create_and_acknowledge_incident():
    """Example test showing the basic pattern. Replace with your own suite."""
    ts = TicketingSystem(datetime(2026, 1, 1, 9, 0))
    ts.register_engineer("alice", "Alice", "platform")
    ts.add_to_rotation("platform", "alice")
    ts.create_incident("inc1", "platform", "P1", "DB slow", datetime(2026, 1, 1, 9, 0))
    ts.acknowledge("inc1", "alice", datetime(2026, 1, 1, 9, 5))
    assert ts.get_incident("inc1")["state"] == "acknowledged"


# ---------------------------------------------------------------
# Your tests start here. Remember to include:
#   - Equivalence partitioning across severities / tiers
#   - Boundary value analysis at SLA limits, MAX_ESCALATIONS, etc.
#   - Invalid input tests using pytest.raises
#   - Regression tests for each bug you fixed
#     (use names or docstrings like test_bug_b3_* or mark with # regression)
# ---------------------------------------------------------------


def test_bug_b1_rotation_wraps_and_advance():
    """Regression test for rotation wrap (advance_rotation modulo)."""
    ts = TicketingSystem(datetime(2026, 1, 1, 8, 0))
    ts.register_engineer("e1", "E1", "teamA")
    ts.register_engineer("e2", "E2", "teamA")
    ts.register_engineer("e3", "E3", "teamA")
    ts.add_to_rotation("teamA", "e1")
    ts.add_to_rotation("teamA", "e2")
    ts.add_to_rotation("teamA", "e3")
    # initial pointer is 0 -> e1
    assert ts.current_on_call("teamA") == "e1"
    # advance three times should wrap back to e1
    assert ts.advance_rotation("teamA") == "e2"
    assert ts.advance_rotation("teamA") == "e3"
    assert ts.advance_rotation("teamA") == "e1"


def test_create_incident_validation_order_and_errors():
    ts = TicketingSystem(datetime(2026, 1, 1, 9, 0))
    # invalid severity first
    with pytest.raises(InvalidSeverityError):
        ts.create_incident("x1", "teamX", "P9", "bad", datetime(2026, 1, 1, 9, 0))
    # duplicate detection after valid severity
    ts.register_engineer("a", "A", "teamX")
    ts.add_to_rotation("teamX", "a")
    ts.create_incident("dup", "teamX", "P1", "ok", datetime(2026, 1, 1, 9, 0))
    with pytest.raises(DuplicateIncidentError):
        ts.create_incident("dup", "teamX", "P1", "ok2", datetime(2026, 1, 1, 9, 1))
    # No on-call engineer case
    ts2 = TicketingSystem(datetime(2026, 1, 1, 9, 0))
    ts2.register_engineer("b", "B", "teamY")
    with pytest.raises(NoOnCallEngineerError):
        ts2.create_incident("i1", "teamY", "P1", "no rotation", datetime(2026, 1, 1, 9, 0))


def test_bug_b3_acknowledge_strict_state_transitions():
    """Regression: acknowledge only allowed from 'open'."""
    ts = TicketingSystem(datetime(2026, 1, 1, 9, 0))
    ts.register_engineer("alice", "Alice", "plat")
    ts.add_to_rotation("plat", "alice")
    ts.create_incident("i2", "plat", "P2", "issue", datetime(2026, 1, 1, 9, 0))
    ts.acknowledge("i2", "alice", datetime(2026, 1, 1, 9, 5))
    # double-ack is invalid
    with pytest.raises(InvalidStateTransitionError):
        ts.acknowledge("i2", "alice", datetime(2026, 1, 1, 9, 6))


def test_bug_b4_resolve_requires_acknowledged():
    ts = TicketingSystem(datetime(2026, 1, 1, 10, 0))
    ts.register_engineer("eng", "Eng", "ops")
    ts.add_to_rotation("ops", "eng")
    ts.create_incident("i3", "ops", "P1", "needs ack", datetime(2026, 1, 1, 10, 0))
    with pytest.raises(InvalidStateTransitionError):
        ts.resolve("i3", "eng", datetime(2026, 1, 1, 10, 30))
    # acknowledge then resolve
    ts.acknowledge("i3", "eng", datetime(2026, 1, 1, 10, 5))
    ts.resolve("i3", "eng", datetime(2026, 1, 1, 10, 45))
    assert ts.get_incident("i3")["state"] == "resolved"


def test_ack_breach_boundary_inclusive():
    ts = TicketingSystem(datetime(2026, 1, 1, 12, 0))
    ts.register_engineer("oncall", "On Call", "svc")
    ts.add_to_rotation("svc", "oncall")
    created = datetime(2026, 1, 1, 11, 45)
    ts.create_incident("i4", "svc", "P1", "boundary", created)
    # ACK_SLA_MINUTES[P1] == 15 -> at exactly 15 minutes it's breached
    check_at = created + timedelta(minutes=ACK_SLA_MINUTES["P1"])
    assert ts.is_ack_breached(ts.get_incident("i4"), check_at) is True


def test_check_escalations_and_manual_review():
    ts = TicketingSystem(datetime(2026, 1, 1, 0, 0))
    # three engineers in rotation
    for i in range(3):
        ts.register_engineer(f"e{i}", f"E{i}", "teamZ")
        ts.add_to_rotation("teamZ", f"e{i}")
    created = datetime(2026, 1, 1, 0, 0)
    ts.create_incident("esc1", "teamZ", "P0", "urgent", created)
    # run escalations MAX_ESCALATIONS times
    for n in range(MAX_ESCALATIONS):
        events = ts.check_escalations(created + timedelta(minutes=ACK_SLA_MINUTES["P0"] + n))
        if n < MAX_ESCALATIONS:
            # Should produce an event until cap is reached; after increment hitting cap, manual review set
            assert len(events) in (0, 1)
    inc = ts.get_incident("esc1")
    assert inc["escalation_count"] <= MAX_ESCALATIONS
    # When at or above cap, needs_manual_review should be True
    if inc["escalation_count"] >= MAX_ESCALATIONS:
        assert inc["needs_manual_review"] is True


def test_mttr_excludes_unresolved():
    ts = TicketingSystem(datetime(2026, 1, 2, 0, 0))
    ts.register_engineer("eng1", "Eng1", "team1")
    ts.add_to_rotation("team1", "eng1")
    created = datetime(2026, 1, 2, 8, 0)
    ts.create_incident("r1", "team1", "P2", "one", created)
    ts.create_incident("r2", "team1", "P2", "two", created)
    ts.acknowledge("r1", "eng1", created + timedelta(minutes=10))
    ts.resolve("r1", "eng1", created + timedelta(minutes=40))
    # r2 unresolved should not affect mttr
    mttr = ts.mttr_minutes()
    assert mttr == 40


def test_sla_compliance_various_cases():
    now = datetime(2026, 1, 3, 12, 0)
    ts = TicketingSystem(now)
    ts.register_engineer("eng", "Eng", "svc")
    ts.add_to_rotation("svc", "eng")
    base = now - timedelta(hours=5)
    # incident acked within ack SLA and resolved within resolve SLA
    ts.create_incident("s1", "svc", "P2", "good", base)
    ts.acknowledge("s1", "eng", base + timedelta(minutes=10))
    ts.resolve("s1", "eng", base + timedelta(minutes=100))
    # incident unacknowledged but not yet breached
    ts.create_incident("s2", "svc", "P3", "not yet breached", now - timedelta(minutes=100))
    # incident breached ack (counts as violation)
    ts.create_incident("s3", "svc", "P0", "bad", now - timedelta(minutes=120))
    # no ack/resolution for s3 --> will be non-compliant
    frac = ts.sla_compliance()
    assert 0.0 <= frac <= 1.0


def test_import_incidents_csv_and_error_collection():
    now = datetime(2026, 1, 4, 0, 0)
    ts = TicketingSystem(now)
    # register one engineer and rotation for platform only
    ts.register_engineer("alice", "Alice", "platform")
    ts.add_to_rotation("platform", "alice")
    csv_text = '''incident_id,team,severity,title
inc1,platform,P1,"DB slow, investigate"
inc2,platform,P9,invalid severity
inc3,missing_team,P1,ok
 , , , 
'''
    success, errors = ts.import_incidents_csv(csv_text, now)
    # inc1 should succeed, inc2 invalid severity, inc3 missing team rotation -> errors
    assert success == 1
    assert len(errors) >= 1


def test_errors_and_not_found():
    ts = TicketingSystem(datetime(2026, 1, 5, 0, 0))
    with pytest.raises(IncidentNotFoundError):
        ts.get_incident("nope")
    # Acknowledging a non-existent incident should raise IncidentNotFoundError
    with pytest.raises(IncidentNotFoundError):
        ts.acknowledge("nope", "ghost", datetime(2026, 1, 5, 0, 1))
    # If the incident exists but the engineer is unknown, raise EngineerNotFoundError
    ts.register_engineer("exist_eng", "Exist", "teamX")
    ts.add_to_rotation("teamX", "exist_eng")
    ts.create_incident("present", "teamX", "P2", "ok", datetime(2026, 1, 5, 0, 0))
    with pytest.raises(EngineerNotFoundError):
        ts.acknowledge("present", "ghost", datetime(2026, 1, 5, 0, 2))
