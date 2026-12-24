# WP-HCA-006 — dispatch.py `UnboundLocalError` Fix — Request & Implementation Report

**Work Item:** WP-HCA-006
**Project:** HCA (HULK Orchestration / Janus dispatcher)
**Handled by:** Aegis (PM) → Orion (implementation) → Argus (QA)
**Date:** 2026-08-27
**Final QA status:** **BLOCKED** (fix verified correct; scope isolation not sign-offable — see §7)

---

## 1. Request (defect)

A focused governance regression test exposed a blocking runtime defect in
`tools/dispatch.py`:

```
ERROR: test_existing_workflow_orion_completed_to_argus
  File "tools/dispatch.py", line 888, in process_work_item
    if work_type in {"implementation", "engineering"}:
       ^^^^^^^^^
UnboundLocalError: cannot access local variable 'work_type' where it is not associated with a value
```

The normal `implementation → Orion → Argus` workflow crashed at the
`ORION_COMPLETED → Argus` handoff.

**Constraints:**
- Preserve the two passing governance behaviours (READY `work_type → assigned_to`
  enforcement; BA_APPROVED routing by work_type).
- Restore the `implementation → Orion → Argus` workflow.
- Update stale tests caused by the new ownership rules.
- No protocol, agent/skill, provider, or unrelated dispatcher changes.
- Full E2E to wait until this focused regression is resolved and QA-passed.

## 2. Root cause

In `process_work_item()`, `work_type` and `assigned_to` were assigned **only** inside
the `if status == "BA_APPROVED":` branch, but the work-type routing blocks that follow
sat at **function-level indentation**, outside that branch:

```python
if status == "BA_APPROVED":
    work_type = data.get("work_type")
    assigned_to = data.get("assigned_to")

# <-- function level, NOT nested under BA_APPROVED -->
if work_type in {"implementation", "engineering"}:
    ...
if work_type in {"analysis", "business_analysis", "project_context", "orientation_documentation"}:
    ...
block_work_item(...)
```

Because `work_type` is assigned somewhere in the function body, Python treats it as a
local for the whole function. Any status that does not `return` early and is not
`BA_APPROVED` (specifically `ORION_COMPLETED`, which calls `run_argus()` then falls
through) hit an unbound local.

## 3. Implementation (Orion)

**Files changed by this WP (only these two):**
- `tools/dispatch.py`
- `tools/test_dispatch.py`

**Fix in `tools/dispatch.py`** — the entire work-type routing block (from the comment
`# Implementation work continues through Orion -> Argus.` through the trailing
`block_work_item(...)`) was moved **inside** the `if status == "BA_APPROVED":` body.
`work_type`/`assigned_to` are now assigned and consumed entirely within that branch, so
the `ORION_COMPLETED` fall-through path no longer references an unbound local.

Unchanged (preserved): `WORK_TYPE_OWNERS`, the READY-time `work_type → assigned_to`
enforcement in `dispatch_ready()`, the BA_APPROVED routing semantics, and all other
functions.

**Test updates in `tools/test_dispatch.py`:**
- `test_direct_argus` → now uses `work_type="validation"` (argus-owned) instead of the
  default `implementation`.
- `test_existing_workflow_ba_approved_to_orion` → now uses `assigned_to="orion"` with
  `work_type=implementation`, asserting `status == "READY"`.
- Added `test_existing_workflow_ba_approved_project_context_to_hermes` → BA_APPROVED
  `project_context`+`hermes` completes to `QA_PASSED` without Orion/Argus, and a
  `WORK_RESULT.json` is written (locks governance #2).

## 4. Verification

```
$ python3 -m py_compile tools/dispatch.py
# exit 0

$ python3 tools/test_dispatch.py
Ran 10 tests in 0.014s
OK
# exit 0 — 10/10 tests pass, 0 failures, 0 errors
```

Passing tests: `test_direct_argus`, `test_direct_orion`,
`test_existing_workflow_ba_approved_project_context_to_hermes`,
`test_existing_workflow_ba_approved_to_orion`,
`test_existing_workflow_ba_ready_to_aegis`,
`test_existing_workflow_orion_completed_to_argus`,
`test_existing_workflow_qa_passed_to_aegis_final`,
`test_invalid_agent_is_blocked`, `test_missing_assigned_to_is_blocked`,
`test_registry_contains_hca_agents`.

## 5. Focused three-case regression (independent re-run by Argus)

Argus wrote its own throwaway harness (stubbed `AGENT_RUNNERS` + `run_*`, no real
agents) and drove `dispatch.process_work_item()` on temp items. **16/16 assertions
passed.**

| Case | Input | Observed | Result |
|---|---|---|---|
| 1 | `project_context` → `hermes` (READY) | `hermes` invoked; not orion/argus | PASS |
| 1b | `project_context` → `hermes` (BA_APPROVED) | `QA_PASSED`; `WORK_RESULT.json` written (`completed_by: hermes`) | PASS |
| 2 | `project_context` → `orion` (READY) | BLOCKED "must be assigned to 'hermes', not 'orion'" | PASS |
| 3 | `implementation` → `orion` (READY) | `orion` invoked | PASS |
| 3b | `implementation` → `orion` (ORION_COMPLETED) | `run_argus` invoked, **no `UnboundLocalError`** | PASS |
| 3c | `implementation` → `orion` (QA_PASSED) | `run_aegis_final` invoked | PASS |

## 6. QA result (Argus)

Final QA status: **BLOCKED**

| AC | Criterion | Verdict |
|----|-----------|---------|
| AC-1 | dispatch.py compiles cleanly | **PASS** |
| AC-2 | ORION_COMPLETED → Argus, no `UnboundLocalError` | **PASS** |
| AC-3 | Governance #1 preserved (project_context→orion BLOCKED) | **PASS** |
| AC-4 | Governance #2 preserved (project_context→hermes, no Orion/Argus) | **PASS** |
| AC-5 | Implementation workflow restored | **PASS** |
| AC-6 | test_dispatch.py green; stale tests updated | **PASS** |
| AC-7 | Scope: only dispatch.py + test_dispatch.py changed | **BLOCKED** |

## 7. Scope-isolation finding (AC-7 blocker)

AC-7 could not be cleanly sign-offed because the working tree carries **pre-existing,
unrelated, uncommitted changes** that predate this Work Item and are not part of this
defect fix:

- `M .claude/skills/{aegis,argus,hermes,orion}/SKILL.md`
- `M docs/protocol/{QA-RESULT,WORK-ITEM,WORK-RESULT}.md`
- `?? tools/dispatch-old.py` (intermediate uncommitted snapshot)
- `?? janus`
- `?? docs/architecture/JANUS-GOVERNANCE-EXISTING-STATE-REPORT.md`

These are the separate **Janus-governance** work stream (work_type ownership rules,
QA-mode policy, evidence contract), documented in
`docs/architecture/JANUS-GOVERNANCE-EXISTING-STATE-REPORT.md`. Because
`tools/dispatch.py`'s diff vs `HEAD` contains both the governance work and this fix
(259 lines), `git diff` alone cannot prove that *this* WP touched only its two files.

This is **not** a defect in the fix. Orion's changes for WP-HCA-006 were correctly
scoped to `tools/dispatch.py` + `tools/test_dispatch.py`; the interleaved changes are a
concurrent work stream.

## 8. Conclusion

- **The `UnboundLocalError` defect is fixed and independently verified correct**
  (AC-1 … AC-6 PASS; three-case regression PASS; test suite 10/10 OK).
- Both governance behaviours are preserved and the `implementation → Orion → Argus`
  workflow is restored.
- **Overall QA = BLOCKED solely on AC-7** (scope isolation), due to unrelated
  pre-existing uncommitted changes in the tree — not due to the fix.

**Recommendation:** commit/isolate the concurrent Janus-governance changes (and remove
or separately track `tools/dispatch-old.py`) before re-running AC-7 and before any full
E2E. The defect fix itself is ready.
