# SPECIFICATION — Incident / On-Call Ticketing System

This document is the **authoritative behavioral specification** for the ticketing system. When grading disputes arise, this file resolves them.

If the starter code contradicts this document, the starter code is wrong. Your job is to make `ticketing_system.py` conform to this specification.

---

## 1. Domain Model

### 1.1 Engineers
An **engineer** represents a member of an on-call rotation.

Fields:
- `engineer_id` — unique string identifier
- `name` — display name
- `team` — the team the engineer belongs to
- `joined` — the datetime when `register_engineer` was called (uses `self.now`)

### 1.2 Rotations
A **rotation** is an ordered list of engineer IDs assigned to a team. Each team has exactly one rotation.

The rotation has a **current pointer** (`rotation_index[team]`) indicating which engineer is currently on-call. When a new team's rotation is initialized, the pointer starts at 0 (the first engineer added).

### 1.3 Incidents
An **incident** represents a ticket requiring engineering response.

Fields:
- `incident_id` — unique string identifier
- `team` — owning team
- `severity` — one of `"P0"`, `"P1"`, `"P2"`, `"P3"`
- `title` — free-text description
- `state` — one of `"open"`, `"acknowledged"`, `"resolved"`, `"closed"`
- `assignee` — engineer_id currently responsible
- `created_at`, `ack_at`, `resolved_at`, `closed_at` — datetime stamps (some may be `None`)
- `escalation_count` — integer, starts at 0
- `needs_manual_review` — boolean, starts at `False`

### 1.4 Constants

```python
ACK_SLA_MINUTES     = {"P0": 5,  "P1": 15,  "P2": 60,   "P3": 240}
RESOLVE_SLA_MINUTES = {"P0": 60, "P1": 240, "P2": 1440, "P3": 4320}
VALID_SEVERITIES    = ("P0", "P1", "P2", "P3")
VALID_STATES        = ("open", "acknowledged", "resolved", "closed")
MAX_ESCALATIONS     = 3
```

These constants must remain exported from the module with these exact names and values.

---

## 2. Custom Exceptions

All six exception classes must remain exported with these exact names:

- `EngineerNotFoundError` — raised when an engineer_id is not registered
- `IncidentNotFoundError` — raised when an incident_id is not found
- `InvalidSeverityError` — raised when a severity is not in `VALID_SEVERITIES`
- `InvalidStateTransitionError` — raised when a state transition is not allowed
- `NoOnCallEngineerError` — raised when no on-call engineer can be determined
- `DuplicateIncidentError` — raised when an incident_id already exists

Each inherits from `Exception` and requires no special construction beyond a message.

---

## 3. Determinism Contract

The system never reads the current wall-clock time. All time-dependent operations take explicit `datetime` parameters:

- `__init__(now)` — injects a reference "now"
- `create_incident(..., created_at)`
- `acknowledge(..., ack_at)`
- `resolve(..., resolved_at)`
- `is_ack_breached(..., check_at)`
- `is_resolve_breached(..., check_at)`
- `check_escalations(check_at)`
- `import_incidents_csv(..., created_at)`

The only method that uses `self.now` internally is `close()` (to set `closed_at`) and `sla_compliance()` (to evaluate whether unresolved incidents have breached SLA).

---

## 4. Method Specifications

### 4.1 `register_engineer(engineer_id, name, team) -> None`

Stores an engineer with the given fields. `joined` is set to `self.now`. Silently overwrites any existing engineer with the same ID (no explicit duplicate check required).

### 4.2 `add_to_rotation(team, engineer_id) -> None`

Appends `engineer_id` to the rotation for `team`.

- Raises `EngineerNotFoundError` if `engineer_id` is not registered.
- If `team` has no existing rotation, initializes an empty list and sets `rotation_index[team] = 0`.

### 4.3 `current_on_call(team) -> str`

Returns the engineer_id at the current rotation pointer.

- Raises `NoOnCallEngineerError` if `team` has no rotation or an empty rotation.

### 4.4 `advance_rotation(team) -> str`

Advances the rotation pointer by 1, **wrapping around to 0** when it reaches the end of the list. Returns the new current on-call engineer_id.

- Raises `NoOnCallEngineerError` if `team` has no rotation or an empty rotation.
- **The pointer must never exceed `len(rotation) - 1`** — use modulo arithmetic.

### 4.5 `create_incident(incident_id, team, severity, title, created_at) -> dict`

Creates a new incident and returns the incident dict.

Validation (in this order):
1. If `severity` not in `VALID_SEVERITIES` → raise `InvalidSeverityError`.
2. If `incident_id` already exists → raise `DuplicateIncidentError`.
3. Look up current on-call for `team` (may raise `NoOnCallEngineerError`).

Initial field values:
- `state` = `"open"`
- `assignee` = current on-call engineer for the team
- `ack_at`, `resolved_at`, `closed_at` = `None`
- `escalation_count` = `0`
- `needs_manual_review` = `False`

### 4.6 `get_incident(incident_id) -> dict`

Returns the incident dict. Raises `IncidentNotFoundError` if not found.

### 4.7 `acknowledge(incident_id, engineer_id, ack_at) -> dict`

Marks an open incident as acknowledged.

Validation:
- Raises `IncidentNotFoundError` if the incident does not exist.
- Raises `EngineerNotFoundError` if `engineer_id` is not registered.
- Raises `InvalidStateTransitionError` if the incident's current state is not `"open"`. This means **re-acknowledgment is not allowed**, and acknowledging a resolved or closed incident is not allowed.

On success:
- Sets `state = "acknowledged"`, `ack_at = ack_at`, `assignee = engineer_id`.
- Returns the updated incident dict.

### 4.8 `resolve(incident_id, engineer_id, resolved_at) -> dict`

Marks an acknowledged incident as resolved.

Validation:
- Raises `IncidentNotFoundError` if the incident does not exist.
- Raises `EngineerNotFoundError` if `engineer_id` is not registered.
- Raises `InvalidStateTransitionError` if the incident's current state is **not exactly `"acknowledged"`**. This means an open incident cannot be resolved directly (it must be acknowledged first), and a resolved or closed incident cannot be re-resolved.

On success:
- Sets `state = "resolved"`, `resolved_at = resolved_at`, `assignee = engineer_id`.
- Returns the updated incident dict.

### 4.9 `close(incident_id) -> dict`

Closes a resolved incident.

Validation:
- Raises `IncidentNotFoundError` if not found.
- Raises `InvalidStateTransitionError` if state is not `"resolved"`.

On success:
- Sets `state = "closed"`, `closed_at = self.now`.

### 4.10 `is_ack_breached(incident, check_at) -> bool`

Returns `True` if the incident has breached its acknowledgment SLA at `check_at`.

- If `ack_at` is not `None` → returns `False` (the incident has been acknowledged; it can no longer breach the ack SLA).
- Otherwise: let `elapsed = minutes from created_at to check_at` (integer floor). Returns `elapsed >= ACK_SLA_MINUTES[severity]`.

**The boundary is inclusive.** At exactly the SLA limit, the incident IS breached.

### 4.11 `is_resolve_breached(incident, check_at) -> bool`

Same semantics as `is_ack_breached` but for the resolution SLA:
- Returns `False` if `resolved_at` is not `None`.
- Otherwise returns `elapsed >= RESOLVE_SLA_MINUTES[severity]` where `elapsed` is minutes from `created_at` to `check_at`.

### 4.12 `minutes_to_ack(incident) -> int | None`

- Returns `None` if `ack_at` is `None`.
- Otherwise returns integer minutes from `created_at` to `ack_at`.

### 4.13 `minutes_to_resolve(incident) -> int | None`

- Returns `None` if `resolved_at` is `None`.
- Otherwise returns integer minutes from `created_at` to `resolved_at`.

### 4.14 `check_escalations(check_at) -> list`

Iterates through all incidents. For each incident:

1. **Skip** if `state != "open"`. Acknowledged, resolved, or closed incidents are never escalated.
2. **Skip** if `is_ack_breached(incident, check_at)` is `False`.
3. **If** `escalation_count >= MAX_ESCALATIONS`, set `needs_manual_review = True` and skip to the next incident (do not emit an event).
4. Otherwise, advance the rotation for the incident's team (`advance_rotation(team)`), set the new assignee, increment `escalation_count` by 1, and append an event dict to the local events list and to `self.escalation_log`.
5. After incrementing, if `escalation_count >= MAX_ESCALATIONS`, set `needs_manual_review = True`.

Returns the list of escalation events triggered by this call. Each event dict has:
```python
{"incident_id": str, "new_assignee": str, "at": datetime}
```

### 4.15 `mttr_minutes(engineer_id=None, severity=None) -> float | None`

Returns the mean time-to-resolve (in minutes) averaged over qualifying incidents.

**Qualifying incidents** must satisfy ALL of:
- `state` is `"resolved"` or `"closed"`
- `resolved_at` is not `None`
- If `severity` is provided: `incident["severity"] == severity`
- If `engineer_id` is provided: `incident["assignee"] == engineer_id`

For each qualifying incident, contribute `minutes_between(created_at, resolved_at)`.

**If no incidents qualify, return `None`** (not 0.0, not 0).

### 4.16 `sla_compliance(severity=None) -> float`

Returns the fraction (in `[0.0, 1.0]`) of incidents that are SLA-compliant.

For each incident (optionally filtered by severity):

**Ack compliance:**
- If `ack_at` is `None`: compute elapsed from `created_at` to `self.now`. If `elapsed >= ACK_SLA_MINUTES[severity]`, this incident is **non-compliant** (ack SLA breached). Otherwise continue to resolve check.
- If `ack_at` is not `None`: compute elapsed from `created_at` to `ack_at`. If `elapsed >= ACK_SLA_MINUTES[severity]`, this incident is non-compliant. Otherwise continue.

**Resolve compliance:**
- If `resolved_at` is `None`: compute elapsed from `created_at` to `self.now`. If `elapsed >= RESOLVE_SLA_MINUTES[severity]`, non-compliant. Otherwise compliant.
- If `resolved_at` is not `None`: compute elapsed from `created_at` to `resolved_at`. If `elapsed >= RESOLVE_SLA_MINUTES[severity]`, non-compliant. Otherwise compliant.

An incident is compliant only if it passes BOTH the ack and resolve checks.

**If no incidents qualify (total is 0), return `1.0`.**

The key insight: **unresolved-and-breached incidents count as violations**, not as compliant. An unacknowledged P0 incident created 60 minutes ago (when `self.now` is 60 minutes past creation) has breached its 5-minute ack SLA and counts as a violation, even though nothing has "happened" to it yet.

### 4.17 `active_incidents(team=None) -> list`

Returns a list of incidents where `state` is NOT in `("resolved", "closed")`. If `team` is provided, additionally filters by `incident["team"] == team`.

### 4.18 `import_incidents_csv(csv_text, created_at) -> tuple[int, list]`

Parses CSV text and creates incidents for each valid row.

**Format:** The first line is a header and is skipped. Subsequent lines have columns in order: `incident_id, team, severity, title`.

**Parsing rules:**
- Empty or whitespace-only lines are skipped silently (not counted as errors).
- Rows must properly support **quoted fields containing commas** (use the `csv` module, not `str.split`).
- Each parsed field must be **stripped of leading and trailing whitespace**.
- Whitespace before a quoted field must be tolerated (e.g., `inc1, platform, P1, "DB slow, investigate"` must parse to 4 fields, not 5). Use `csv.reader(..., skipinitialspace=True)`.

**Return value:** A tuple `(success_count, errors)` where:
- `success_count` is the integer number of incidents successfully created.
- `errors` is a list of dicts: `[{"row": int, "reason": str}, ...]` where `row` is the 1-indexed row number within the data section (i.e., excluding the header; the first data row is row 1).

**Error handling:**
- Malformed rows (wrong number of columns) → add an error entry with `reason` in the format `"ExceptionType: message"` (e.g., `"ValueError: expected 4 columns, got 5"`), continue processing remaining rows.
- Rows that cause `create_incident` to raise (invalid severity, duplicate ID, missing team rotation) → add an error entry with `reason` in the same format (e.g., `"InvalidSeverityError: P9"`, `"DuplicateIncidentError: INC-001"`), continue processing.
- **Errors must be collected, not raised.** A bad row does not abort the import.

---

## 5. Behavioral Contracts Summary

A handful of behaviors in this spec are places where AI tools commonly get the wrong answer. You should trace these through the code and tests carefully:

1. **Rotation wraps with modulo** — the pointer must never exceed the list length.
2. **SLA breach is inclusive (`>=`)** — at exactly the SLA limit, the incident IS breached.
3. **State transitions are strict** — `acknowledge` requires `open`; `resolve` requires `acknowledged`; `close` requires `resolved`. No skipping steps, no re-doing steps.
4. **Escalation cap sets a flag** — reaching `MAX_ESCALATIONS` must set `needs_manual_review = True`. Do not forget this side effect.
5. **Resolved incidents are not escalated** — `check_escalations` filters on `state == "open"` first, before checking breach.
6. **MTTR returns `None` when empty** — not `0.0`, not `0`.
7. **SLA compliance penalizes unresolved-breached incidents** — an unacknowledged incident past its SLA is a violation, not a free pass.
8. **CSV errors are collected, not raised** — bad rows produce entries in the errors list; good rows still succeed.

---

## 6. Preservation Contract

Your submission must preserve these exact names, signatures, and structures so the autograder can call them:

**Module-level exports** (must remain importable from `ticketing_system`):
- `TicketingSystem` (class)
- `EngineerNotFoundError`, `IncidentNotFoundError`, `InvalidSeverityError`, `InvalidStateTransitionError`, `NoOnCallEngineerError`, `DuplicateIncidentError`
- `ACK_SLA_MINUTES`, `RESOLVE_SLA_MINUTES`, `VALID_SEVERITIES`, `VALID_STATES`, `MAX_ESCALATIONS`

**Public methods on `TicketingSystem`:** all methods listed in Section 4, with the exact parameter names and order shown.

You may add helper methods and internal attributes. You must not rename or remove the above.
