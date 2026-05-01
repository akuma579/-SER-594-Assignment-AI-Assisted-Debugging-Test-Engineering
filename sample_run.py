"""
Sample run — demonstrates the intended usage of the ticketing system.

This file does NOT exercise every feature and does NOT serve as a test.
Its purpose is to give you a quick feel for how the system is meant to
be used end-to-end.

Run with:  python sample_run.py
"""

from datetime import datetime
from ticketing_system import TicketingSystem


def main():
    print("=" * 60)
    print("Ticketing System - Sample Session")
    print("=" * 60)

    # Initialize system with a reference "now" of Jan 1, 2026 09:00
    ts = TicketingSystem(datetime(2026, 1, 1, 9, 0))

    # Register engineers and add them to the platform team's rotation
    for eid, name in [("alice", "Alice"), ("bob", "Bob"), ("carol", "Carol")]:
        ts.register_engineer(eid, name, "platform")
        ts.add_to_rotation("platform", eid)

    print(f"\nCurrent on-call for platform: {ts.current_on_call('platform')}")

    # Create a P1 incident at 09:00
    inc = ts.create_incident(
        "INC-001", "platform", "P1",
        "Database connection pool exhausted",
        datetime(2026, 1, 1, 9, 0),
    )
    print(f"\nCreated {inc['incident_id']} "
          f"(severity={inc['severity']}, assigned to={inc['assignee']})")

    # Alice acknowledges at 09:08 (within 15-min P1 ack SLA)
    ts.acknowledge("INC-001", "alice", datetime(2026, 1, 1, 9, 8))
    inc = ts.get_incident("INC-001")
    print(f"Acknowledged by {inc['assignee']} at {inc['ack_at']} "
          f"(state={inc['state']})")

    # Alice resolves at 10:45
    ts.resolve("INC-001", "alice", datetime(2026, 1, 1, 10, 45))
    inc = ts.get_incident("INC-001")
    mins = ts.minutes_to_resolve(inc)
    print(f"Resolved at {inc['resolved_at']}  (MTTR: {mins} minutes)")

    # Close it out
    ts.close("INC-001")
    print(f"Closed at {ts.get_incident('INC-001')['closed_at']}")

    # ------------------------------------------------------------
    # Demonstrate escalation
    # ------------------------------------------------------------
    print("\n" + "=" * 60)
    print("Escalation Scenario")
    print("=" * 60)

    # Create a P0 incident at 09:30 (5-min ack SLA)
    ts.create_incident(
        "INC-002", "platform", "P0",
        "Production API returning 500s",
        datetime(2026, 1, 1, 9, 30),
    )
    inc = ts.get_incident("INC-002")
    print(f"\nCreated {inc['incident_id']} assigned to {inc['assignee']}")

    # Nobody acknowledges. At 09:36, we run check_escalations.
    events = ts.check_escalations(datetime(2026, 1, 1, 9, 36))
    print(f"\nEscalations at 09:36: {len(events)} event(s)")
    for e in events:
        print(f"  {e['incident_id']} -> {e['new_assignee']} at {e['at']}")

    # ------------------------------------------------------------
    # Bulk CSV import
    # ------------------------------------------------------------
    print("\n" + "=" * 60)
    print("Bulk CSV Import")
    print("=" * 60)

    csv_text = """incident_id,team,severity,title
INC-010,platform,P2,Slow search queries
INC-011,platform,P3,Minor UI glitch
"""
    succ, errs = ts.import_incidents_csv(csv_text, datetime(2026, 1, 1, 10, 0))
    print(f"\nImported {succ} incidents ({len(errs)} errors)")

    # ------------------------------------------------------------
    # Reporting
    # ------------------------------------------------------------
    print("\n" + "=" * 60)
    print("Reporting")
    print("=" * 60)
    print(f"MTTR (all):           {ts.mttr_minutes()} minutes")
    print(f"SLA compliance (all): {ts.sla_compliance():.2%}")
    print(f"Active incidents:     {len(ts.active_incidents())}")


if __name__ == "__main__":
    main()
