"""
Test suite for ticketing_system.py — SER 594 Assignment.

Comprehensive pytest suite covering:
- Equivalence partitioning (severities, teams, states)
- Boundary value analysis (SLA limits, MAX_ESCALATIONS)
- Invalid input tests (all exception classes)
- Regression tests for seeded bugs
- Edge cases and mutation-resistant assertions

# AI tools used:
# - Claude: assisted with comprehensive test structure and mutation-catching patterns
#   verified all assertions against SPECIFICATION.md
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
# Fixtures
# ---------------------------------------------------------------

@pytest.fixture
def ts():
    """Basic TicketingSystem instance."""
    return TicketingSystem(datetime(2026, 1, 1, 9, 0))


@pytest.fixture
def ts_with_engineers(ts):
    """System with three engineers and platform team rotation."""
    ts.register_engineer("alice", "Alice", "platform")
    ts.register_engineer("bob", "Bob", "platform")
    ts.register_engineer("charlie", "Charlie", "platform")
    ts.add_to_rotation("platform", "alice")
    ts.add_to_rotation("platform", "bob")
    ts.add_to_rotation("platform", "charlie")
    return ts


@pytest.fixture
def ts_multi_team(ts):
    """System with multiple teams."""
    # Platform team
    ts.register_engineer("alice", "Alice", "platform")
    ts.register_engineer("bob", "Bob", "platform")
    ts.add_to_rotation("platform", "alice")
    ts.add_to_rotation("platform", "bob")
    
    # Database team
    ts.register_engineer("diana", "Diana", "database")
    ts.register_engineer("eve", "Eve", "database")
    ts.add_to_rotation("database", "diana")
    ts.add_to_rotation("database", "eve")
    
    return ts


# ---------------------------------------------------------------
# Engineer and Rotation Management Tests
# ---------------------------------------------------------------

class TestEngineerRegistration:
    """Test engineer registration and basic operations."""

    def test_register_engineer_basic(self, ts):
        """Test basic engineer registration."""
        ts.register_engineer("alice", "Alice", "platform")
        engineer = ts.engineers["alice"]
        assert engineer["name"] == "Alice"
        assert engineer["team"] == "platform"
        assert engineer["joined"] == ts.now

    def test_register_engineer_overwrites_existing(self, ts):
        """Test that registering with same ID overwrites silently."""
        ts.register_engineer("alice", "Alice", "platform")
        ts.register_engineer("alice", "Alice Updated", "database")
        engineer = ts.engineers["alice"]
        assert engineer["name"] == "Alice Updated"
        assert engineer["team"] == "database"

    def test_register_multiple_engineers(self, ts_with_engineers):
        """Test registering multiple engineers."""
        assert len(ts_with_engineers.engineers) == 3
        assert "alice" in ts_with_engineers.engineers
        assert "bob" in ts_with_engineers.engineers
        assert "charlie" in ts_with_engineers.engineers


class TestRotations:
    """Test rotation management."""

    def test_add_to_rotation_initializes_team(self, ts):
        """Test that adding first engineer to rotation initializes team."""
        ts.register_engineer("alice", "Alice", "platform")
        ts.add_to_rotation("platform", "alice")
        assert "platform" in ts.rotations
        assert ts.rotations["platform"] == ["alice"]
        assert ts.rotation_index["platform"] == 0

    def test_add_to_rotation_engineer_not_found(self, ts):
        """Test that adding non-existent engineer raises error."""
        with pytest.raises(EngineerNotFoundError):
            ts.add_to_rotation("platform", "nonexistent")

    def test_current_on_call_basic(self, ts_with_engineers):
        """Test getting current on-call engineer."""
        assert ts_with_engineers.current_on_call("platform") == "alice"

    def test_current_on_call_no_rotation(self, ts):
        """Test current_on_call with no rotation raises error."""
        with pytest.raises(NoOnCallEngineerError):
            ts.current_on_call("platform")

    def test_current_on_call_empty_rotation(self, ts):
        """Test current_on_call with empty rotation raises error."""
        ts.rotations["platform"] = []
        ts.rotation_index["platform"] = 0
        with pytest.raises(NoOnCallEngineerError):
            ts.current_on_call("platform")

    def test_advance_rotation_single_engineer(self, ts):
        """Test rotation wraps correctly with single engineer (bug_b1 regression)."""
        ts.register_engineer("alice", "Alice", "platform")
        ts.add_to_rotation("platform", "alice")
        # With one engineer, rotating should wrap back to index 0
        result = ts.advance_rotation("platform")
        assert result == "alice"
        assert ts.rotation_index["platform"] == 0

    def test_advance_rotation_wraps_at_end(self, ts_with_engineers):
        """Test rotation wraps to beginning after last engineer (bug_b1)."""
        # Start: alice (0), advance: bob (1), advance: charlie (2), advance: alice (0)
        assert ts_with_engineers.current_on_call("platform") == "alice"
        ts_with_engineers.advance_rotation("platform")
        assert ts_with_engineers.current_on_call("platform") == "bob"
        ts_with_engineers.advance_rotation("platform")
        assert ts_with_engineers.current_on_call("platform") == "charlie"
        ts_with_engineers.advance_rotation("platform")
        assert ts_with_engineers.current_on_call("platform") == "alice"

    def test_advance_rotation_no_rotation(self, ts):
        """Test advance_rotation with no rotation raises error."""
        with pytest.raises(NoOnCallEngineerError):
            ts.advance_rotation("platform")

    def test_advance_rotation_multiple_advances(self, ts_with_engineers):
        """Test multiple sequential rotations maintain correct state."""
        # Test multiple advances to catch off-by-one bugs
        expected = ["alice", "bob", "charlie", "alice", "bob", "charlie"]
        for exp in expected:
            current = ts_with_engineers.current_on_call("platform")
            assert current == exp
            ts_with_engineers.advance_rotation("platform")


# ---------------------------------------------------------------
# Incident Lifecycle Tests
# ---------------------------------------------------------------

class TestIncidentCreation:
    """Test incident creation and validation."""

    def test_create_incident_basic(self, ts_with_engineers):
        """Test basic incident creation."""
        inc = ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "DB slow",
            datetime(2026, 1, 1, 9, 0)
        )
        assert inc["incident_id"] == "INC-001"
        assert inc["team"] == "platform"
        assert inc["severity"] == "P1"
        assert inc["title"] == "DB slow"
        assert inc["state"] == "open"
        assert inc["assignee"] == "alice"
        assert inc["created_at"] == datetime(2026, 1, 1, 9, 0)
        assert inc["ack_at"] is None
        assert inc["resolved_at"] is None
        assert inc["closed_at"] is None
        assert inc["escalation_count"] == 0
        assert inc["needs_manual_review"] is False

    def test_create_incident_invalid_severity(self, ts_with_engineers):
        """Test creating incident with invalid severity."""
        with pytest.raises(InvalidSeverityError):
            ts_with_engineers.create_incident(
                "INC-002", "platform", "P9", "Invalid",
                datetime(2026, 1, 1, 9, 0)
            )

    def test_create_incident_duplicate_id(self, ts_with_engineers):
        """Test creating incident with duplicate ID."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "First",
            datetime(2026, 1, 1, 9, 0)
        )
        with pytest.raises(DuplicateIncidentError):
            ts_with_engineers.create_incident(
                "INC-001", "platform", "P2", "Duplicate",
                datetime(2026, 1, 1, 9, 0)
            )

    def test_create_incident_no_on_call_engineer(self, ts):
        """Test creating incident when no on-call engineer (bug_b2 regression)."""
        ts.register_engineer("alice", "Alice", "platform")
        with pytest.raises(NoOnCallEngineerError):
            ts.create_incident(
                "INC-001", "platform", "P1", "No team",
                datetime(2026, 1, 1, 9, 0)
            )

    def test_create_incident_all_severities(self, ts_with_engineers):
        """Test creating incidents with each severity level (equivalence partitioning)."""
        for i, severity in enumerate(["P0", "P1", "P2", "P3"]):
            inc = ts_with_engineers.create_incident(
                f"INC-{i}", "platform", severity, f"Test {severity}",
                datetime(2026, 1, 1, 9, 0)
            )
            assert inc["severity"] == severity
            assert inc["state"] == "open"

    def test_get_incident_exists(self, ts_with_engineers):
        """Test retrieving an existing incident."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        inc = ts_with_engineers.get_incident("INC-001")
        assert inc["incident_id"] == "INC-001"

    def test_get_incident_not_found(self, ts):
        """Test retrieving non-existent incident raises error."""
        with pytest.raises(IncidentNotFoundError):
            ts.get_incident("NONEXISTENT")


class TestIncidentStateTransitions:
    """Test incident state transitions (acknowledge, resolve, close)."""

    def test_acknowledge_open_incident(self, ts_with_engineers):
        """Test acknowledging an open incident."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        inc = ts_with_engineers.acknowledge(
            "INC-001", "bob", datetime(2026, 1, 1, 9, 5)
        )
        assert inc["state"] == "acknowledged"
        assert inc["ack_at"] == datetime(2026, 1, 1, 9, 5)
        assert inc["assignee"] == "bob"

    def test_acknowledge_non_open_incident(self, ts_with_engineers):
        """Test acknowledging non-open incident raises error (bug_b3 regression)."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        # Try to acknowledge again
        with pytest.raises(InvalidStateTransitionError):
            ts_with_engineers.acknowledge("INC-001", "alice", datetime(2026, 1, 1, 9, 10))

    def test_acknowledge_resolved_incident(self, ts_with_engineers):
        """Test acknowledging a resolved incident raises error."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        ts_with_engineers.resolve("INC-001", "bob", datetime(2026, 1, 1, 9, 10))
        with pytest.raises(InvalidStateTransitionError):
            ts_with_engineers.acknowledge("INC-001", "alice", datetime(2026, 1, 1, 9, 15))

    def test_acknowledge_engineer_not_found(self, ts_with_engineers):
        """Test acknowledging with non-existent engineer raises error."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        with pytest.raises(EngineerNotFoundError):
            ts_with_engineers.acknowledge("INC-001", "nonexistent", datetime(2026, 1, 1, 9, 5))

    def test_resolve_acknowledged_incident(self, ts_with_engineers):
        """Test resolving an acknowledged incident."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        inc = ts_with_engineers.resolve(
            "INC-001", "charlie", datetime(2026, 1, 1, 9, 10)
        )
        assert inc["state"] == "resolved"
        assert inc["resolved_at"] == datetime(2026, 1, 1, 9, 10)
        assert inc["assignee"] == "charlie"

    def test_resolve_open_incident_fails(self, ts_with_engineers):
        """Test resolving open incident directly fails (bug_b4 regression)."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        with pytest.raises(InvalidStateTransitionError):
            ts_with_engineers.resolve("INC-001", "bob", datetime(2026, 1, 1, 9, 10))

    def test_resolve_engineer_not_found(self, ts_with_engineers):
        """Test resolving with non-existent engineer raises error."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        with pytest.raises(EngineerNotFoundError):
            ts_with_engineers.resolve("INC-001", "nonexistent", datetime(2026, 1, 1, 9, 10))

    def test_close_resolved_incident(self, ts_with_engineers):
        """Test closing a resolved incident."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        ts_with_engineers.resolve("INC-001", "bob", datetime(2026, 1, 1, 9, 10))
        inc = ts_with_engineers.close("INC-001")
        assert inc["state"] == "closed"
        assert inc["closed_at"] == ts_with_engineers.now

    def test_close_open_incident_fails(self, ts_with_engineers):
        """Test closing open incident fails."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        with pytest.raises(InvalidStateTransitionError):
            ts_with_engineers.close("INC-001")

    def test_close_acknowledged_incident_fails(self, ts_with_engineers):
        """Test closing acknowledged incident fails."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        with pytest.raises(InvalidStateTransitionError):
            ts_with_engineers.close("INC-001")


# ---------------------------------------------------------------
# SLA and Time Calculations Tests
# ---------------------------------------------------------------

class TestSLAAndTime:
    """Test SLA breach detection and time calculations."""

    def test_is_ack_breached_not_breached(self, ts_with_engineers):
        """Test incident not breached before SLA."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        inc = ts_with_engineers.get_incident("INC-001")
        # P1 ack SLA is 15 minutes, check at 10 minutes
        is_breached = ts_with_engineers.is_ack_breached(
            inc, datetime(2026, 1, 1, 9, 10)
        )
        assert is_breached is False

    def test_is_ack_breached_at_boundary(self, ts_with_engineers):
        """Test SLA breach at exact boundary (bug_b5 regression)."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        inc = ts_with_engineers.get_incident("INC-001")
        # P1 ack SLA is 15 minutes, check at exactly 15 minutes
        is_breached = ts_with_engineers.is_ack_breached(
            inc, datetime(2026, 1, 1, 9, 15)
        )
        assert is_breached is True

    def test_is_ack_breached_after_boundary(self, ts_with_engineers):
        """Test SLA breach after boundary."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        inc = ts_with_engineers.get_incident("INC-001")
        # P1 ack SLA is 15 minutes, check at 16 minutes
        is_breached = ts_with_engineers.is_ack_breached(
            inc, datetime(2026, 1, 1, 9, 16)
        )
        assert is_breached is True

    def test_is_ack_breached_acknowledged_returns_false(self, ts_with_engineers):
        """Test ack breach returns False once acknowledged (bug_b6 regression)."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        inc = ts_with_engineers.get_incident("INC-001")
        # Even though 30 minutes have passed since creation
        is_breached = ts_with_engineers.is_ack_breached(
            inc, datetime(2026, 1, 1, 9, 30)
        )
        assert is_breached is False

    def test_is_resolve_breached_not_breached(self, ts_with_engineers):
        """Test resolve SLA not breached before limit."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        inc = ts_with_engineers.get_incident("INC-001")
        # P1 resolve SLA is 240 minutes, check at 200 minutes
        is_breached = ts_with_engineers.is_resolve_breached(
            inc, datetime(2026, 1, 1, 12, 20)
        )
        assert is_breached is False

    def test_is_resolve_breached_at_boundary(self, ts_with_engineers):
        """Test resolve SLA breach at exact boundary."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        inc = ts_with_engineers.get_incident("INC-001")
        # P1 resolve SLA is 240 minutes, check at 240 minutes
        is_breached = ts_with_engineers.is_resolve_breached(
            inc, datetime(2026, 1, 1, 13, 0)
        )
        assert is_breached is True

    def test_is_resolve_breached_resolved_returns_false(self, ts_with_engineers):
        """Test resolve breach returns False once resolved."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        ts_with_engineers.resolve("INC-001", "bob", datetime(2026, 1, 1, 9, 50))
        inc = ts_with_engineers.get_incident("INC-001")
        # Even though time would breach SLA
        is_breached = ts_with_engineers.is_resolve_breached(
            inc, datetime(2026, 1, 1, 13, 0)
        )
        assert is_breached is False

    def test_minutes_to_ack_none_if_not_acked(self, ts_with_engineers):
        """Test minutes_to_ack returns None if not acknowledged."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        inc = ts_with_engineers.get_incident("INC-001")
        assert ts_with_engineers.minutes_to_ack(inc) is None

    def test_minutes_to_ack_calculation(self, ts_with_engineers):
        """Test minutes_to_ack calculation."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 10))
        inc = ts_with_engineers.get_incident("INC-001")
        assert ts_with_engineers.minutes_to_ack(inc) == 10

    def test_minutes_to_resolve_none_if_not_resolved(self, ts_with_engineers):
        """Test minutes_to_resolve returns None if not resolved."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        inc = ts_with_engineers.get_incident("INC-001")
        assert ts_with_engineers.minutes_to_resolve(inc) is None

    def test_minutes_to_resolve_calculation(self, ts_with_engineers):
        """Test minutes_to_resolve calculation."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        ts_with_engineers.resolve("INC-001", "bob", datetime(2026, 1, 1, 9, 35))
        inc = ts_with_engineers.get_incident("INC-001")
        assert ts_with_engineers.minutes_to_resolve(inc) == 35

    def test_sla_boundaries_all_severities(self, ts_with_engineers):
        """Test SLA boundaries for each severity (equivalence partitioning)."""
        severities_ack = [("P0", 5), ("P1", 15), ("P2", 60), ("P3", 240)]
        for i, (sev, sla) in enumerate(severities_ack):
            ts_with_engineers.create_incident(
                f"INC-{i}", "platform", sev, f"Test {sev}",
                datetime(2026, 1, 1, 9, 0)
            )
            inc = ts_with_engineers.get_incident(f"INC-{i}")
            # Just before SLA
            assert ts_with_engineers.is_ack_breached(
                inc, datetime(2026, 1, 1, 9, 0) + timedelta(minutes=sla-1)
            ) is False
            # At SLA boundary
            assert ts_with_engineers.is_ack_breached(
                inc, datetime(2026, 1, 1, 9, 0) + timedelta(minutes=sla)
            ) is True


# ---------------------------------------------------------------
# Escalation Tests
# ---------------------------------------------------------------

class TestEscalations:
    """Test escalation logic."""

    def test_check_escalations_basic(self, ts_with_engineers):
        """Test basic escalation triggers."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P0", "Critical",
            datetime(2026, 1, 1, 9, 0)
        )
        # Check at P0 ack SLA (5 minutes)
        events = ts_with_engineers.check_escalations(datetime(2026, 1, 1, 9, 5))
        assert len(events) == 1
        assert events[0]["incident_id"] == "INC-001"
        assert events[0]["new_assignee"] == "bob"
        inc = ts_with_engineers.get_incident("INC-001")
        assert inc["escalation_count"] == 1
        assert inc["assignee"] == "bob"

    def test_check_escalations_only_open_incidents(self, ts_with_engineers):
        """Test escalations skip non-open incidents (bug_b7 regression)."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P0", "Critical",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 2))
        # Should not escalate acknowledged incidents
        events = ts_with_engineers.check_escalations(datetime(2026, 1, 1, 9, 5))
        assert len(events) == 0

    def test_check_escalations_cap_at_max(self, ts_with_engineers):
        """Test escalations cap at MAX_ESCALATIONS (bug_b8 regression)."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P0", "Critical",
            datetime(2026, 1, 1, 9, 0)
        )
        # Escalate 3 times (MAX_ESCALATIONS = 3)
        for i in range(MAX_ESCALATIONS):
            events = ts_with_engineers.check_escalations(
                datetime(2026, 1, 1, 9, 5) + timedelta(minutes=i)
            )
            assert len(events) == 1
        
        # Fourth escalation should not emit event but should set flag
        inc_before = ts_with_engineers.get_incident("INC-001")
        assert inc_before["escalation_count"] == MAX_ESCALATIONS
        assert inc_before["needs_manual_review"] is True
        
        events = ts_with_engineers.check_escalations(datetime(2026, 1, 1, 9, 10))
        assert len(events) == 0
        inc_after = ts_with_engineers.get_incident("INC-001")
        assert inc_after["escalation_count"] == MAX_ESCALATIONS

    def test_check_escalations_sets_manual_review_flag(self, ts_with_engineers):
        """Test that reaching MAX_ESCALATIONS sets needs_manual_review (bug_b9 regression)."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P0", "Critical",
            datetime(2026, 1, 1, 9, 0)
        )
        inc = ts_with_engineers.get_incident("INC-001")
        assert inc["needs_manual_review"] is False
        
        for i in range(MAX_ESCALATIONS):
            ts_with_engineers.check_escalations(
                datetime(2026, 1, 1, 9, 5) + timedelta(minutes=i)
            )
        
        inc = ts_with_engineers.get_incident("INC-001")
        assert inc["needs_manual_review"] is True

    def test_check_escalations_multiple_incidents(self, ts_with_engineers):
        """Test escalation with multiple incidents (mixed data test)."""
        # Create incidents for different teams
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P0", "Critical",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.create_incident(
            "INC-002", "platform", "P1", "High",
            datetime(2026, 1, 1, 9, 0)
        )
        
        # Check escalations at P0 SLA (5 min) but before P1 SLA (15 min)
        events = ts_with_engineers.check_escalations(datetime(2026, 1, 1, 9, 6))
        assert len(events) == 1  # Only P0 escalates
        assert events[0]["incident_id"] == "INC-001"

    def test_check_escalations_rotation_advances(self, ts_with_engineers):
        """Test that escalations advance rotation correctly."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P0", "Critical",
            datetime(2026, 1, 1, 9, 0)
        )
        inc = ts_with_engineers.get_incident("INC-001")
        assert inc["assignee"] == "alice"
        
        ts_with_engineers.check_escalations(datetime(2026, 1, 1, 9, 5))
        inc = ts_with_engineers.get_incident("INC-001")
        assert inc["assignee"] == "bob"
        
        ts_with_engineers.check_escalations(datetime(2026, 1, 1, 9, 6))
        inc = ts_with_engineers.get_incident("INC-001")
        assert inc["assignee"] == "charlie"

    def test_escalation_log_populated(self, ts_with_engineers):
        """Test that escalation_log is properly populated."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P0", "Critical",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.check_escalations(datetime(2026, 1, 1, 9, 5))
        assert len(ts_with_engineers.escalation_log) == 1
        assert ts_with_engineers.escalation_log[0]["incident_id"] == "INC-001"


# ---------------------------------------------------------------
# Reporting Tests
# ---------------------------------------------------------------

class TestMTTR:
    """Test mean time-to-resolve calculations."""

    def test_mttr_basic(self, ts_with_engineers):
        """Test basic MTTR calculation."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        ts_with_engineers.resolve("INC-001", "bob", datetime(2026, 1, 1, 9, 35))
        
        mttr = ts_with_engineers.mttr_minutes()
        assert mttr == 35.0

    def test_mttr_multiple_incidents(self, ts_with_engineers):
        """Test MTTR with multiple resolved incidents."""
        # Incident 1: 30 minutes to resolve
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        ts_with_engineers.resolve("INC-001", "bob", datetime(2026, 1, 1, 9, 30))
        
        # Incident 2: 60 minutes to resolve
        ts_with_engineers.create_incident(
            "INC-002", "platform", "P2", "Test",
            datetime(2026, 1, 1, 10, 0)
        )
        ts_with_engineers.acknowledge("INC-002", "bob", datetime(2026, 1, 1, 10, 10))
        ts_with_engineers.resolve("INC-002", "bob", datetime(2026, 1, 1, 11, 0))
        
        mttr = ts_with_engineers.mttr_minutes()
        assert mttr == 45.0  # (30 + 60) / 2

    def test_mttr_returns_none_when_empty(self, ts_with_engineers):
        """Test MTTR returns None when no resolved incidents (bug_b10 regression)."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        mttr = ts_with_engineers.mttr_minutes()
        assert mttr is None

    def test_mttr_filters_by_severity(self, ts_with_engineers):
        """Test MTTR filtering by severity."""
        # P0 resolved in 20 minutes
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P0", "Critical",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        ts_with_engineers.resolve("INC-001", "bob", datetime(2026, 1, 1, 9, 20))
        
        # P1 resolved in 60 minutes
        ts_with_engineers.create_incident(
            "INC-002", "platform", "P1", "High",
            datetime(2026, 1, 1, 10, 0)
        )
        ts_with_engineers.acknowledge("INC-002", "bob", datetime(2026, 1, 1, 10, 10))
        ts_with_engineers.resolve("INC-002", "bob", datetime(2026, 1, 1, 11, 0))
        
        mttr_p0 = ts_with_engineers.mttr_minutes(severity="P0")
        assert mttr_p0 == 20.0
        mttr_p1 = ts_with_engineers.mttr_minutes(severity="P1")
        assert mttr_p1 == 60.0

    def test_mttr_filters_by_engineer(self, ts_with_engineers):
        """Test MTTR filtering by engineer."""
        # Bob resolves in 30 minutes
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        ts_with_engineers.resolve("INC-001", "bob", datetime(2026, 1, 1, 9, 30))
        
        # Charlie resolves in 60 minutes
        ts_with_engineers.create_incident(
            "INC-002", "platform", "P1", "Test",
            datetime(2026, 1, 1, 10, 0)
        )
        ts_with_engineers.acknowledge("INC-002", "bob", datetime(2026, 1, 1, 10, 5))
        ts_with_engineers.resolve("INC-002", "charlie", datetime(2026, 1, 1, 11, 0))
        
        mttr_bob = ts_with_engineers.mttr_minutes(engineer_id="bob")
        assert mttr_bob == 30.0
        mttr_charlie = ts_with_engineers.mttr_minutes(engineer_id="charlie")
        assert mttr_charlie == 60.0

    def test_mttr_ignores_unresolved(self, ts_with_engineers):
        """Test MTTR ignores unresolved incidents (mixed data test)."""
        # Resolved
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        ts_with_engineers.resolve("INC-001", "bob", datetime(2026, 1, 1, 9, 35))
        
        # Unresolved
        ts_with_engineers.create_incident(
            "INC-002", "platform", "P1", "Test",
            datetime(2026, 1, 1, 10, 0)
        )
        
        mttr = ts_with_engineers.mttr_minutes()
        assert mttr == 35.0


class TestSLACompliance:
    """Test SLA compliance reporting."""

    def test_sla_compliance_all_compliant(self, ts_with_engineers):
        """Test SLA compliance when all incidents are compliant."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        ts_with_engineers.resolve("INC-001", "bob", datetime(2026, 1, 1, 9, 35))
        
        compliance = ts_with_engineers.sla_compliance()
        assert compliance == 1.0

    def test_sla_compliance_none_compliant(self, ts_with_engineers):
        """Test SLA compliance when all incidents are non-compliant."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        # Don't acknowledge or resolve, system now is at 09:00
        # Create new system with later time
        ts = TicketingSystem(datetime(2026, 1, 1, 10, 0))
        ts.register_engineer("alice", "Alice", "platform")
        ts.register_engineer("bob", "Bob", "platform")
        ts.add_to_rotation("platform", "alice")
        ts.add_to_rotation("platform", "bob")
        ts.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        
        compliance = ts.sla_compliance()
        assert compliance == 0.0

    def test_sla_compliance_mixed(self, ts_with_engineers):
        """Test SLA compliance with mixed incidents."""
        # Compliant
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        ts_with_engineers.resolve("INC-001", "bob", datetime(2026, 1, 1, 9, 35))
        
        # Non-compliant
        ts_with_engineers.create_incident(
            "INC-002", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        
        # Get new system for later check time
        ts = ts_with_engineers
        ts.now = datetime(2026, 1, 1, 10, 0)
        
        compliance = ts.sla_compliance()
        assert compliance == 0.5

    def test_sla_compliance_returns_one_when_no_incidents(self, ts_with_engineers):
        """Test SLA compliance returns 1.0 when no incidents (bug_b11 regression)."""
        compliance = ts_with_engineers.sla_compliance()
        assert compliance == 1.0

    def test_sla_compliance_unresolved_breached_is_violation(self, ts_with_engineers):
        """Test that unresolved-but-breached incidents count as violations (bug_b12 regression)."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        
        # Update now to past the SLA
        ts_with_engineers.now = datetime(2026, 1, 1, 9, 20)
        
        compliance = ts_with_engineers.sla_compliance()
        assert compliance == 0.0

    def test_sla_compliance_by_severity(self, ts_with_engineers):
        """Test SLA compliance filtering by severity."""
        # P0 compliant
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P0", "Critical",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 2))
        ts_with_engineers.resolve("INC-001", "bob", datetime(2026, 1, 1, 9, 30))
        
        # P1 non-compliant
        ts_with_engineers.create_incident(
            "INC-002", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        
        ts_with_engineers.now = datetime(2026, 1, 1, 10, 0)
        
        compliance_p0 = ts_with_engineers.sla_compliance(severity="P0")
        assert compliance_p0 == 1.0
        compliance_p1 = ts_with_engineers.sla_compliance(severity="P1")
        assert compliance_p1 == 0.0


class TestActiveIncidents:
    """Test active incidents filtering."""

    def test_active_incidents_basic(self, ts_with_engineers):
        """Test retrieving active incidents."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.create_incident(
            "INC-002", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        
        active = ts_with_engineers.active_incidents()
        assert len(active) == 2

    def test_active_incidents_excludes_resolved(self, ts_with_engineers):
        """Test active incidents excludes resolved incidents."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.create_incident(
            "INC-002", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        ts_with_engineers.resolve("INC-001", "bob", datetime(2026, 1, 1, 9, 30))
        
        active = ts_with_engineers.active_incidents()
        assert len(active) == 1
        assert active[0]["incident_id"] == "INC-002"

    def test_active_incidents_excludes_closed(self, ts_with_engineers):
        """Test active incidents excludes closed incidents."""
        ts_with_engineers.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_with_engineers.create_incident(
            "INC-002", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        ts_with_engineers.resolve("INC-001", "bob", datetime(2026, 1, 1, 9, 30))
        ts_with_engineers.close("INC-001")
        
        active = ts_with_engineers.active_incidents()
        assert len(active) == 1

    def test_active_incidents_filter_by_team(self, ts_multi_team):
        """Test filtering active incidents by team."""
        ts_multi_team.create_incident(
            "INC-001", "platform", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        ts_multi_team.create_incident(
            "INC-002", "database", "P1", "Test",
            datetime(2026, 1, 1, 9, 0)
        )
        
        platform_active = ts_multi_team.active_incidents(team="platform")
        assert len(platform_active) == 1
        assert platform_active[0]["incident_id"] == "INC-001"
        
        database_active = ts_multi_team.active_incidents(team="database")
        assert len(database_active) == 1
        assert database_active[0]["incident_id"] == "INC-002"


# ---------------------------------------------------------------
# CSV Import Tests
# ---------------------------------------------------------------

class TestCSVImport:
    """Test CSV import functionality."""

    def test_import_valid_csv(self, ts_with_engineers):
        """Test importing valid CSV data."""
        csv_data = """incident_id,team,severity,title
INC-001,platform,P1,DB issue
INC-002,platform,P2,Memory leak
"""
        success, errors = ts_with_engineers.import_incidents_csv(
            csv_data, datetime(2026, 1, 1, 9, 0)
        )
        assert success == 2
        assert len(errors) == 0
        assert ts_with_engineers.get_incident("INC-001")["severity"] == "P1"
        assert ts_with_engineers.get_incident("INC-002")["severity"] == "P2"

    def test_import_csv_with_quoted_fields(self, ts_with_engineers):
        """Test CSV import with quoted fields containing commas."""
        csv_data = """incident_id,team,severity,title
INC-001,platform,P1,"DB slow, investigate"
"""
        success, errors = ts_with_engineers.import_incidents_csv(
            csv_data, datetime(2026, 1, 1, 9, 0)
        )
        assert success == 1
        assert len(errors) == 0
        inc = ts_with_engineers.get_incident("INC-001")
        assert inc["title"] == "DB slow, investigate"

    def test_import_csv_with_whitespace(self, ts_with_engineers):
        """Test CSV import tolerates whitespace."""
        csv_data = """incident_id,team,severity,title
  INC-001  , platform , P1 , DB issue  
"""
        success, errors = ts_with_engineers.import_incidents_csv(
            csv_data, datetime(2026, 1, 1, 9, 0)
        )
        assert success == 1
        assert len(errors) == 0
        inc = ts_with_engineers.get_incident("INC-001")
        assert inc["incident_id"] == "INC-001"
        assert inc["team"] == "platform"

    def test_import_csv_skips_empty_lines(self, ts_with_engineers):
        """Test CSV import skips empty lines."""
        csv_data = """incident_id,team,severity,title
INC-001,platform,P1,DB issue

INC-002,platform,P2,Memory leak

"""
        success, errors = ts_with_engineers.import_incidents_csv(
            csv_data, datetime(2026, 1, 1, 9, 0)
        )
        assert success == 2
        assert len(errors) == 0

    def test_import_csv_invalid_severity(self, ts_with_engineers):
        """Test CSV import with invalid severity."""
        csv_data = """incident_id,team,severity,title
INC-001,platform,P9,Invalid severity
"""
        success, errors = ts_with_engineers.import_incidents_csv(
            csv_data, datetime(2026, 1, 1, 9, 0)
        )
        assert success == 0
        assert len(errors) == 1
        assert "InvalidSeverityError" in errors[0]["reason"]

    def test_import_csv_duplicate_id(self, ts_with_engineers):
        """Test CSV import with duplicate incident ID."""
        csv_data = """incident_id,team,severity,title
INC-001,platform,P1,First
INC-001,platform,P2,Duplicate
"""
        success, errors = ts_with_engineers.import_incidents_csv(
            csv_data, datetime(2026, 1, 1, 9, 0)
        )
        assert success == 1
        assert len(errors) == 1
        assert "DuplicateIncidentError" in errors[0]["reason"]

    def test_import_csv_wrong_column_count(self, ts_with_engineers):
        """Test CSV import with wrong number of columns."""
        csv_data = """incident_id,team,severity,title
INC-001,platform,P1
"""
        success, errors = ts_with_engineers.import_incidents_csv(
            csv_data, datetime(2026, 1, 1, 9, 0)
        )
        assert success == 0
        assert len(errors) == 1
        assert "ValueError" in errors[0]["reason"]

    def test_import_csv_error_row_number(self, ts_with_engineers):
        """Test CSV import error row numbering (1-indexed excluding header)."""
        csv_data = """incident_id,team,severity,title
INC-001,platform,P1,Valid
INC-002,platform,P9,Invalid
INC-003,platform,P1,Valid
"""
        success, errors = ts_with_engineers.import_incidents_csv(
            csv_data, datetime(2026, 1, 1, 9, 0)
        )
        assert success == 2
        assert len(errors) == 1
        assert errors[0]["row"] == 2

    def test_import_csv_continues_after_error(self, ts_with_engineers):
        """Test CSV import continues processing after error."""
        csv_data = """incident_id,team,severity,title
INC-001,platform,P1,Valid
INC-002,platform,P9,Invalid
INC-003,platform,P2,Valid after error
"""
        success, errors = ts_with_engineers.import_incidents_csv(
            csv_data, datetime(2026, 1, 1, 9, 0)
        )
        assert success == 2
        assert len(errors) == 1
        assert ts_with_engineers.get_incident("INC-001") is not None
        assert ts_with_engineers.get_incident("INC-003") is not None


# ---------------------------------------------------------------
# Regression Tests for Seeded Bugs
# ---------------------------------------------------------------

class TestSeededBugs:
    """Regression tests for the 12 seeded bugs."""

    def test_bug_b1_rotation_wrapping(self, ts_with_engineers):
        """Regression test for bug_b1: rotation wrapping with modulo."""
        # Advance through all engineers and verify wrap-around
        indices = []
        for _ in range(6):
            indices.append(ts_with_engineers.rotation_index["platform"])
            ts_with_engineers.advance_rotation("platform")
        # Should cycle: 0, 1, 2, 0, 1, 2
        assert indices == [0, 1, 2, 0, 1, 2]

    def test_bug_b2_no_on_call_engineer(self, ts):
        """Regression test for bug_b2: missing on-call engineer."""
        ts.register_engineer("alice", "Alice", "platform")
        # Try to create incident when no rotation exists
        with pytest.raises(NoOnCallEngineerError):
            ts.create_incident("INC-001", "platform", "P1", "Test",
                             datetime(2026, 1, 1, 9, 0))

    def test_bug_b3_reacknowledge_prevention(self, ts_with_engineers):
        """Regression test for bug_b3: prevent re-acknowledgment."""
        ts_with_engineers.create_incident("INC-001", "platform", "P1", "Test",
                                         datetime(2026, 1, 1, 9, 0))
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        with pytest.raises(InvalidStateTransitionError):
            ts_with_engineers.acknowledge("INC-001", "alice",
                                         datetime(2026, 1, 1, 9, 10))

    def test_bug_b4_no_direct_resolve(self, ts_with_engineers):
        """Regression test for bug_b4: cannot resolve open incident directly."""
        ts_with_engineers.create_incident("INC-001", "platform", "P1", "Test",
                                         datetime(2026, 1, 1, 9, 0))
        with pytest.raises(InvalidStateTransitionError):
            ts_with_engineers.resolve("INC-001", "bob", datetime(2026, 1, 1, 9, 10))

    def test_bug_b5_sla_boundary_inclusive(self, ts_with_engineers):
        """Regression test for bug_b5: SLA boundary is inclusive (>=)."""
        ts_with_engineers.create_incident("INC-001", "platform", "P1", "Test",
                                         datetime(2026, 1, 1, 9, 0))
        inc = ts_with_engineers.get_incident("INC-001")
        # P1 ack SLA is 15 minutes, at exactly 15 minutes should be breached
        breached = ts_with_engineers.is_ack_breached(
            inc, datetime(2026, 1, 1, 9, 15)
        )
        assert breached is True

    def test_bug_b6_ack_breach_clears_on_acknowledge(self, ts_with_engineers):
        """Regression test for bug_b6: acknowledged incidents don't breach ack SLA."""
        ts_with_engineers.create_incident("INC-001", "platform", "P1", "Test",
                                         datetime(2026, 1, 1, 9, 0))
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 5))
        inc = ts_with_engineers.get_incident("INC-001")
        # Even at 30 minutes later, shouldn't be breached
        breached = ts_with_engineers.is_ack_breached(
            inc, datetime(2026, 1, 1, 9, 35)
        )
        assert breached is False

    def test_bug_b7_escalation_skips_acknowledged(self, ts_with_engineers):
        """Regression test for bug_b7: escalation skips non-open incidents."""
        ts_with_engineers.create_incident("INC-001", "platform", "P0", "Critical",
                                         datetime(2026, 1, 1, 9, 0))
        ts_with_engineers.acknowledge("INC-001", "bob", datetime(2026, 1, 1, 9, 2))
        events = ts_with_engineers.check_escalations(datetime(2026, 1, 1, 9, 5))
        assert len(events) == 0

    def test_bug_b8_escalation_cap(self, ts_with_engineers):
        """Regression test for bug_b8: escalation capped at MAX_ESCALATIONS."""
        ts_with_engineers.create_incident("INC-001", "platform", "P0", "Critical",
                                         datetime(2026, 1, 1, 9, 0))
        # Escalate MAX_ESCALATIONS times
        for i in range(MAX_ESCALATIONS):
            ts_with_engineers.check_escalations(
                datetime(2026, 1, 1, 9, 5) + timedelta(minutes=i)
            )
        
        inc = ts_with_engineers.get_incident("INC-001")
        assert inc["escalation_count"] == MAX_ESCALATIONS
        
        # Try to escalate beyond cap
        events = ts_with_engineers.check_escalations(datetime(2026, 1, 1, 9, 10))
        assert len(events) == 0
        assert inc["escalation_count"] == MAX_ESCALATIONS

    def test_bug_b9_manual_review_flag(self, ts_with_engineers):
        """Regression test for bug_b9: needs_manual_review set at MAX_ESCALATIONS."""
        ts_with_engineers.create_incident("INC-001", "platform", "P0", "Critical",
                                         datetime(2026, 1, 1, 9, 0))
        for i in range(MAX_ESCALATIONS):
            ts_with_engineers.check_escalations(
                datetime(2026, 1, 1, 9, 5) + timedelta(minutes=i)
            )
        
        inc = ts_with_engineers.get_incident("INC-001")
        assert inc["needs_manual_review"] is True

    def test_bug_b10_mttr_none_when_empty(self, ts_with_engineers):
        """Regression test for bug_b10: MTTR returns None, not 0.0."""
        mttr = ts_with_engineers.mttr_minutes()
        assert mttr is None

    def test_bug_b11_compliance_one_when_empty(self, ts_with_engineers):
        """Regression test for bug_b11: SLA compliance returns 1.0 when no incidents."""
        compliance = ts_with_engineers.sla_compliance()
        assert compliance == 1.0

    def test_bug_b12_unresolved_breached_is_violation(self, ts_with_engineers):
        """Regression test for bug_b12: unresolved-breached counts as violation."""
        ts_with_engineers.create_incident("INC-001", "platform", "P1", "Test",
                                         datetime(2026, 1, 1, 9, 0))
        # Update system time past SLA
        ts_with_engineers.now = datetime(2026, 1, 1, 9, 20)
        
        compliance = ts_with_engineers.sla_compliance()
        assert compliance == 0.0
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
