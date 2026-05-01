# SER 594 — Assignment: AI-Assisted Debugging & Test Engineering

## The One-Line Version

Fix the bugs in `ticketing_system.py`, write a thorough `test_ticketing_system.py`, and verify every AI suggestion you use along the way.

---

## What You're Submitting

Exactly two files:

1. `ticketing_system.py` — the corrected source (bugs fixed)
2. `test_ticketing_system.py` — your comprehensive pytest test suite

Nothing else. Do not submit notebooks, zip files, screenshots, or reports.

---

## What's In the Starter

```
ticketing_system.py          The buggy starter. You modify and submit this.
test_ticketing_system.py     An empty stub. Your tests go here.
SPECIFICATION.md             The authoritative behavioral spec. READ THIS.
sample_run.py                Runnable demo showing intended usage.
requirements.txt             pytest, pytest-cov
examples/                    Example CSV input and a session log.
README.md                    This file.
```

`SPECIFICATION.md` is the source of truth. If the starter code contradicts the spec, the spec is correct and the code is buggy. If your AI tool contradicts the spec, your AI tool is wrong.

---

## The Assignment

You've been given a single-file Python codebase for an **incident / on-call ticketing system**. The system tracks engineers, rotations, incidents (P0-P3), SLA breaches, and escalations. It has 12 seeded bugs spanning:

- Logic errors
- Off-by-one and boundary bugs
- Incorrect state transitions
- Missing validation
- Parsing issues
- State update bugs

**Deliverable 1:** Fix all bugs. Your corrected `ticketing_system.py` must preserve all public signatures, exception classes, and module-level constants exactly as specified in `SPECIFICATION.md`.

**Deliverable 2:** Write a pytest test suite in `test_ticketing_system.py` that rigorously validates the corrected system. Your tests must include:

- Equivalence partitioning (e.g., across severity levels, team rotations)
- Boundary value analysis (e.g., at exact SLA limits, at `MAX_ESCALATIONS`)
- Invalid input tests (using `pytest.raises` for each exception class)
- Regression tests for the bugs you fixed — see the naming rule below
- Edge cases (empty rotations, unresolved incidents, malformed CSV)

**Regression test naming (required for scenario credit):** The autograder identifies regression tests by pattern-matching on the function name or docstring. To be counted as a regression test, your test must contain ONE of the following (case-insensitive) in its name or docstring:

- The word `regression`
- `bug_bN`, `bug bN`, `bugbN`, `bug_N`, or `bugN` (where N is 1–12)
- `fix_bN` or `fix_N`
- `seeded_bug` or `seeded bug`
- The word `fixed` (useful in docstrings)

You need at least 3 such tests to earn the regression category (2.5 points out of 10 for the scenario-coverage component). Descriptive test names without these tokens are fine as code but won't be automatically recognized as regression tests.

Examples that count:
```python
def test_bug_b5_resolved_incident_not_escalated():
    ...

def test_rotation_wraps_correctly():
    """Regression test for advance_rotation modulo fix."""
    ...

def test_csv_parsing_seeded_bug():
    ...
```

---

## AI Policy — Read This Carefully

**You are expected to use AI tools.** ChatGPT, Claude, Copilot, Cursor — whichever you prefer. This is an AI for Software Engineers course, and your goal is to develop the professional skill of working with AI tools effectively.

**You are also expected to verify everything they tell you.** Your grade depends on it.

Here's the thing: AI tools will confidently give you wrong answers on several of these bugs. Not obviously wrong — subtly wrong. A suggestion that looks reasonable, fixes the symptom you asked about, and happens to break something else. The grading is designed to catch this.

Specifically:
- The autograder has a **hidden test suite** that checks primary bug behavior AND secondary effects. A fix that addresses the surface symptom but not the underlying issue will fail hidden tests.
- The autograder runs **mutation testing** on your test suite: it applies small changes to a correct reference implementation and checks whether your tests catch them. Tests that just call methods without meaningful assertions won't catch these mutations.

The two together form a trap for copy-paste-from-ChatGPT workflows: if you didn't verify the fix, hidden tests will fail. If you didn't verify the tests, mutation testing will fail. The only way to score well on both is to understand the spec and reason about the code yourself — using AI as a tool, not a replacement for your judgment.

**AI attribution:** At the top of each submitted file, add a short comment indicating which AI tools you used and roughly how. This is a professional-practice requirement, not graded content.

```python
# AI tools used:
# - Claude: explained module sections, proposed candidate fixes
#   which I verified against SPECIFICATION.md
# - Copilot: assisted with pytest fixture boilerplate
```

---

## How to Run Locally

```bash
pip install -r requirements.txt
pytest test_ticketing_system.py -v
```

To check coverage locally (recommended):

```bash
pytest test_ticketing_system.py --cov=ticketing_system --cov-branch --cov-report=term-missing
```

The autograder requires **line coverage ≥ 90%** and **branch coverage ≥ 80%** for full credit on the coverage component.

To try the sample session:

```bash
python sample_run.py
```

---

## Writing Strong Tests (Why This Matters for Your Grade)

A portion of your grade comes from **mutation testing** — an automated check that happens after you submit. You won't see this feedback during development, so you need to write tests strong enough upfront.

Here's what mutation testing does (conceptually): the autograder takes the correct reference implementation and applies 20 small, targeted changes — flip a `>=` to `>`, remove a state check, drop a validation step. For each modified version, it runs your test suite. If any of your tests fails, the "mutation" is caught. If all your tests still pass, the modification slipped through undetected — which means your tests aren't specific enough to distinguish correct behavior from subtly wrong behavior.

**You need to kill ≥ 17 of 20 mutations (85%) for full credit.** That's above industry norms for mutation testing; you don't need to be perfect.

Because you can't see this feedback while developing, here are the four test patterns that reliably catch most mutations. Apply these proactively:

**1. Test exact boundaries, not just ranges.** An SLA breach test at "15 minutes past creation" covers the general case. But a modification that flips `>=` to `>` only shows up at exactly `15` minutes. Test at `14`, `15`, and `16` to catch both directions.

**2. Test state combinations, not just states.** If `check_escalations` is supposed to skip non-open incidents, an acknowledged-incident test doesn't catch a modification that forgets the state filter — because acknowledged incidents are blocked by the ack-breach check anyway. Test a resolved incident that's past SLA. Test a closed incident. Test state transitions directly.

**3. Test with mixed data, not just homogeneous data.** `mttr_minutes` with all-unresolved incidents returns `None` either way — whether the filter works or not. The bug shows up when you have one resolved (30 min) AND one unresolved in the same system: correct code returns 30.0, broken code returns 15.0 (averaging the unresolved as 0).

**4. Test that error paths actually produce errors.** A CSV test that asserts `len(errors) == 0` on valid input passes whether errors are collected properly or silently dropped. Add a test with deliberately malformed input and assert `len(errors) >= 1` AND check the content of the error entries.

**Sanity check:** every test should have at least one `assert` that compares a real value (not just `assert True` or `assert something is not None`). Every `pytest.raises` should name the specific exception class. Every loop-based test should assert something about the loop's output, not just that it ran.

---

## Grading Breakdown

| Component | Weight | What's measured |
|---|---|---|
| Bugs correctly fixed | 35% | Hidden tests grouped by bug; each of 12 bugs contributes equally |
| No regressions introduced | 10% | 25 always-pass tests on originally-correct functionality |
| Test suite validity | 5% | Your tests run against the reference implementation |
| Line + branch coverage | 10% | 90% / 80% thresholds |
| Mutation score | 25% | Kill ≥ 17 of 20 mutants for full credit; linear scaling below |
| Scenario category coverage | 10% | Presence of boundary, invalid-input, regression, equivalence tests |
| Code quality & signature preservation | 5% | Imports work, signatures preserved, no forbidden calls |

**Floors:**
- If your submitted code fails to import, or you change public signatures, maximum grade is capped at 20%.
- If your tests fail to run (`pytest` collection error), you receive 0 on Deliverable 2.

---

## Constraints

- Python 3.11 standard library + `pytest` + `pytest-cov` only. No other dependencies.
- No network calls, no file I/O beyond reading the examples directory.
- No randomness. The system takes explicit datetime parameters; do not introduce `datetime.now()` calls.
- Preserve all public method signatures, class names, exception names, and constants as specified.

---

## Tips For Doing Well

1. **Read `SPECIFICATION.md` first, completely, before touching the code.** It tells you what correct behavior is. The starter code does not.
2. **Run `sample_run.py`** to see what the system is supposed to do.
3. **Fix bugs one at a time.** Write a test for each bug before or after fixing it. This is both pedagogically sound and matches real professional workflow.
4. **When AI proposes a fix, ask "what could go wrong with this?"** and check the spec for that specific concern. The spec was written to answer exactly those questions.
5. **Make every assertion specific.** Don't just assert that a method ran without raising. Assert on concrete return values, exception types, and state changes. Ambiguous assertions (e.g., `assert result is not None`) won't distinguish correct behavior from subtly wrong behavior, and this costs mutation-test points you won't see until after grading.
6. **Don't rewrite code that isn't broken.** The regression-guard tests catch students who refactored correct code into something subtly different. If you didn't need to change a line, don't.

Good luck.
