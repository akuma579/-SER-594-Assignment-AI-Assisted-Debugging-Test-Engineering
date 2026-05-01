"""
Incident / On-Call Ticketing System
SER 594 - AI for Software Engineers

This module implements a small but realistic on-call ticketing system.
It contains seeded bugs. Your job is to find and fix them, and to write
a comprehensive pytest suite that validates the corrected behavior.

See SPECIFICATION.md for the authoritative behavioral specification.

# AI tools used (student fills in):
# - Tool: <e.g., Claude, ChatGPT, Copilot, Cursor>
# - Usage pattern: <brief description, e.g., "explained module sections,
#   proposed candidate fixes which I verified against SPECIFICATION.md">
"""

from datetime import datetime
from typing import Optional, Tuple, List
import csv


# ----------------------------------------------------------------------
# Constants
# ----------------------------------------------------------------------

ACK_SLA_MINUTES = {"P0": 5, "P1": 15, "P2": 60, "P3": 240}
RESOLVE_SLA_MINUTES = {"P0": 60, "P1": 240, "P2": 1440, "P3": 4320}
VALID_SEVERITIES = ("P0", "P1", "P2", "P3")
VALID_STATES = ("open", "acknowledged", "resolved", "closed")
MAX_ESCALATIONS = 3


# ----------------------------------------------------------------------
# Custom exceptions
# ----------------------------------------------------------------------

class EngineerNotFoundError(Exception):
    pass


class IncidentNotFoundError(Exception):
    pass


class InvalidSeverityError(Exception):
    pass


class InvalidStateTransitionError(Exception):
    pass


class NoOnCallEngineerError(Exception):
    pass


class DuplicateIncidentError(Exception):
    pass


# ----------------------------------------------------------------------
# Module-level helpers
# ----------------------------------------------------------------------

def _minutes_between(start: datetime, end: datetime) -> int:
    """Return integer minutes from start to end (floor)."""
    delta = end - start
    return int(delta.total_seconds() // 60)


def _parse_csv_row(row: List[str]) -> dict:
    """Convert a parsed CSV row (list of strings) into a normalized dict.

    Expects exactly 4 columns: incident_id, team, severity, title. Fields
    are stripped of surrounding whitespace.
    """
    if len(row) != 4:
        raise ValueError(f"expected 4 columns, got {len(row)}")
    incident_id, team, severity, title = (col.strip() for col in row)
    return {
        "incident_id": incident_id,
        "team": team,
        "severity": severity,
        "title": title,
    }


# ----------------------------------------------------------------------
# Main system
# ----------------------------------------------------------------------

class TicketingSystem:
    """An on-call incident management system.

    All time-dependent operations take explicit datetime parameters so
    the system is fully deterministic and testable.
    """

    def __init__(self, now: datetime):
        self.now = now
        self.engineers: dict = {}           # engineer_id -> {"name", "team", "joined"}
        self.rotations: dict = {}           # team -> [engineer_id, ...]
        self.rotation_index: dict = {}      # team -> int
        self.incidents: dict = {}           # incident_id -> {...}
        self.escalation_log: list = []      # list of escalation events

    # ------------------------------------------------------------------
    # Engineer and rotation management
    # ------------------------------------------------------------------

    def register_engineer(self, engineer_id: str, name: str, team: str) -> None:
        self.engineers[engineer_id] = {
            "name": name,
            "team": team,
            "joined": self.now,
        }

    def add_to_rotation(self, team: str, engineer_id: str) -> None:
        if engineer_id not in self.engineers:
            raise EngineerNotFoundError(engineer_id)
        if team not in self.rotations:
            self.rotations[team] = []
            self.rotation_index[team] = 0
        self.rotations[team].append(engineer_id)

    def current_on_call(self, team: str) -> str:
        if team not in self.rotations or not self.rotations[team]:
            raise NoOnCallEngineerError(team)
        idx = self.rotation_index[team]
        return self.rotations[team][idx]

    def advance_rotation(self, team: str) -> str:
        if team not in self.rotations or not self.rotations[team]:
            raise NoOnCallEngineerError(team)
        # Use modulo arithmetic to wrap the pointer correctly.
        current = self.rotation_index.get(team, 0)
        new_index = (current + 1) % len(self.rotations[team])
        self.rotation_index[team] = new_index
        return self.rotations[team][new_index]

    # ------------------------------------------------------------------
    # Incident lifecycle
    # ------------------------------------------------------------------

    def create_incident(
        self,
        incident_id: str,
        team: str,
        severity: str,
        title: str,
        created_at: datetime,
    ) -> dict:
        # Validation order: severity -> duplicate -> current on-call
        if severity not in VALID_SEVERITIES:
            raise InvalidSeverityError(severity)
        if incident_id in self.incidents:
            raise DuplicateIncidentError(incident_id)
        assignee = self.current_on_call(team)
        incident = {
            "incident_id": incident_id,
            "team": team,
            "severity": severity,
            "title": title,
            "state": "open",
            "assignee": assignee,
            "created_at": created_at,
            "ack_at": None,
            "resolved_at": None,
            "closed_at": None,
            "escalation_count": 0,
            "needs_manual_review": False,
        }
        self.incidents[incident_id] = incident
        return incident

    def get_incident(self, incident_id: str) -> dict:
        if incident_id not in self.incidents:
            raise IncidentNotFoundError(incident_id)
        return self.incidents[incident_id]

    def acknowledge(self, incident_id: str, engineer_id: str, ack_at: datetime) -> dict:
        incident = self.get_incident(incident_id)
        if engineer_id not in self.engineers:
            raise EngineerNotFoundError(engineer_id)
        if incident["state"] != "open":
            raise InvalidStateTransitionError(
                f"cannot acknowledge incident in state {incident['state']}"
            )
        incident["state"] = "acknowledged"
        incident["ack_at"] = ack_at
        incident["assignee"] = engineer_id
        return incident

    def resolve(self, incident_id: str, engineer_id: str, resolved_at: datetime) -> dict:
        incident = self.get_incident(incident_id)
        if engineer_id not in self.engineers:
            raise EngineerNotFoundError(engineer_id)
        if incident["state"] != "acknowledged":
            raise InvalidStateTransitionError(
                f"cannot resolve incident in state {incident['state']}"
            )
        incident["state"] = "resolved"
        incident["resolved_at"] = resolved_at
        incident["assignee"] = engineer_id
        return incident

    def close(self, incident_id: str) -> dict:
        incident = self.get_incident(incident_id)
        if incident["state"] != "resolved":
            raise InvalidStateTransitionError(
                f"cannot close incident in state {incident['state']}"
            )
        incident["state"] = "closed"
        incident["closed_at"] = self.now
        return incident

    # ------------------------------------------------------------------
    # SLA and escalation
    # ------------------------------------------------------------------

    def is_ack_breached(self, incident: dict, check_at: datetime) -> bool:
        if incident["ack_at"] is not None:
            return False
        elapsed = _minutes_between(incident["created_at"], check_at)
        limit = ACK_SLA_MINUTES[incident["severity"]]
        # Boundary is inclusive: elapsed >= limit is a breach
        return elapsed >= limit

    def is_resolve_breached(self, incident: dict, check_at: datetime) -> bool:
        if incident["resolved_at"] is not None:
            return False
        elapsed = _minutes_between(incident["created_at"], check_at)
        limit = RESOLVE_SLA_MINUTES[incident["severity"]]
        return elapsed >= limit

    def minutes_to_ack(self, incident: dict) -> Optional[int]:
        if incident["ack_at"] is None:
            return None
        return _minutes_between(incident["created_at"], incident["ack_at"])

    def minutes_to_resolve(self, incident: dict) -> Optional[int]:
        if incident["resolved_at"] is None:
            return None
        return _minutes_between(incident["created_at"], incident["resolved_at"])

    def check_escalations(self, check_at: datetime) -> list:
        """Escalate all open incidents whose ack SLA has been breached.

        Returns the list of escalation events triggered by this call.
        """
        events = []
        for incident in self.incidents.values():
            # Skip non-open incidents
            if incident["state"] != "open":
                continue
            if not self.is_ack_breached(incident, check_at):
                continue
            # If already at or above cap, mark for manual review and skip
            if incident["escalation_count"] >= MAX_ESCALATIONS:
                incident["needs_manual_review"] = True
                continue
            team = incident["team"]
            # If no rotation or empty rotation, raise/propagate NoOnCallEngineerError
            if team not in self.rotations or not self.rotations[team]:
                # According to spec, create_incident would have failed earlier,
                # but be defensive: mark for manual review
                incident["needs_manual_review"] = True
                continue
            new_assignee = self.advance_rotation(team)
            incident["assignee"] = new_assignee
            incident["escalation_count"] += 1
            event = {
                "incident_id": incident["incident_id"],
                "new_assignee": new_assignee,
                "at": check_at,
            }
            events.append(event)
            self.escalation_log.append(event)
            # After incrementing, if we've reached the cap, mark for manual review
            if incident["escalation_count"] >= MAX_ESCALATIONS:
                incident["needs_manual_review"] = True
        return events

    # ------------------------------------------------------------------
    # Reporting
    # ------------------------------------------------------------------

    def mttr_minutes(
        self,
        engineer_id: Optional[str] = None,
        severity: Optional[str] = None,
    ) -> Optional[float]:
        """Mean time to resolve, in minutes, across qualifying incidents.

        Filters optional by engineer (the resolver) and/or severity.
        """
        total = 0
        count = 0
        for incident in self.incidents.values():
            if severity is not None and incident["severity"] != severity:
                continue
            if engineer_id is not None and incident["assignee"] != engineer_id:
                continue
            # Only include incidents that are resolved/closed and have resolved_at
            if incident["resolved_at"] is None:
                continue
            total += _minutes_between(incident["created_at"], incident["resolved_at"])
            count += 1
        if count == 0:
            return None
        return total / count

    def sla_compliance(self, severity: Optional[str] = None) -> float:
        """Fraction of incidents meeting BOTH ack and resolve SLAs.

        Returns value in [0.0, 1.0]. If no incidents qualify, returns 1.0.
        """
        total = 0
        compliant = 0
        for incident in self.incidents.values():
            if severity is not None and incident["severity"] != severity:
                continue
            total += 1
            sev = incident["severity"]
            # Ack check
            if incident["ack_at"] is None:
                ack_elapsed = _minutes_between(incident["created_at"], self.now)
                if ack_elapsed >= ACK_SLA_MINUTES[sev]:
                    # ack breached -> non-compliant
                    continue
            else:
                ack_elapsed = _minutes_between(incident["created_at"], incident["ack_at"])
                if ack_elapsed >= ACK_SLA_MINUTES[sev]:
                    continue
            # Resolve check
            if incident["resolved_at"] is None:
                resolve_elapsed = _minutes_between(incident["created_at"], self.now)
                if resolve_elapsed >= RESOLVE_SLA_MINUTES[sev]:
                    continue
            else:
                resolve_elapsed = _minutes_between(
                    incident["created_at"], incident["resolved_at"]
                )
                if resolve_elapsed >= RESOLVE_SLA_MINUTES[sev]:
                    continue
            # Passed both checks
            compliant += 1
        if total == 0:
            return 1.0
        return compliant / total

    def active_incidents(self, team: Optional[str] = None) -> list:
        """Return all incidents that are not yet resolved or closed."""
        result = []
        for incident in self.incidents.values():
            if incident["state"] in ("resolved", "closed"):
                continue
            if team is not None and incident["team"] != team:
                continue
            result.append(incident)
        return result

    # ------------------------------------------------------------------
    # Bulk import
    # ------------------------------------------------------------------

    def import_incidents_csv(self, csv_text: str, created_at: datetime) -> tuple:
        """Import incidents from CSV text.

        Returns (success_count, errors) where errors is a list of
        {"row": int, "reason": str} entries (1-indexed, excluding header).
        """
        success = 0
        errors: List[dict] = []
        # Use csv.reader to handle quoted fields and skip initial space
        reader = csv.reader(csv_text.splitlines(), skipinitialspace=True)
        try:
            header = next(reader)
        except StopIteration:
            return (0, [])
        for row_num, raw_row in enumerate(reader, start=1):
            # raw_row is a list of fields
            if not raw_row or all(not cell.strip() for cell in raw_row):
                # skip empty/data-only-whitespace rows
                continue
            try:
                row = _parse_csv_row(raw_row)
            except Exception as exc:
                errors.append({"row": row_num, "reason": f"{type(exc).__name__}: {exc}"})
                continue
            try:
                self.create_incident(
                    row["incident_id"],
                    row["team"],
                    row["severity"],
                    row["title"],
                    created_at,
                )
                success += 1
            except Exception as exc:
                errors.append({"row": row_num, "reason": f"{type(exc).__name__}: {exc}"})
                continue
        return (success, errors)
