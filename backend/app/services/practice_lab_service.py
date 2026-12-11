"""Isolated Practice Lab challenges, AST + isolated subprocess/SQLite sandbox, and provenance."""

import ast
import json
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import sha256_hex
from app.models.assessment import AssessmentItem, DiagnosticSession, EvidenceEvent
from app.models.governance import CodeSubmission
from app.models.knowledge_graph import Concept, Domain
from app.models.learner_state import UserConceptState
from app.schemas.diagnostic import ConceptEpistemicSnapshot
from app.schemas.phase6 import (
    PracticeSubmitRequest,
    PracticeSubmitResponse,
    PracticeTaskOut,
    PracticeTestResultOut,
)
from app.seed.seed_data import deterministic_uuid
from app.services.epistemic_engine import recompute_concept_state

PRACTICE_TASKS: list[dict[str, Any]] = [
    {
        "task_slug": "two-sum-hash-lab",
        "concept_slug": "arrays-hashing",
        "title": "Two-Sum Index Lookup (O(n) Hash Map)",
        "task_format": "code",
        "prompt_md": (
            "Implement `two_sum(nums, target)` returning `[i, j]` (`i < j`) of two distinct indices "
            "whose values sum to `target` using an O(n) hash map pass."
        ),
        "starter_code": (
            "def two_sum(nums, target):\n"
            "    seen = {}\n"
            "    for idx, val in enumerate(nums):\n"
            "        need = target - val\n"
            "        if need in seen:\n"
            "            return [seen[need], idx]\n"
            "        seen[val] = idx\n"
            "    return []\n"
        ),
        "rubric_criteria": [
            "Returns 0-based index pair [i, j] with i < j",
            "Handles duplicate values without reusing the same index",
            "Handles negative numbers and zero target",
        ],
        "tests": [
            {"name": "basic_pair", "fn": "two_sum", "args": [[2, 7, 11, 15], 9], "expected": [0, 1]},
            {"name": "duplicates_safe", "fn": "two_sum", "args": [[3, 3], 6], "expected": [0, 1]},
            {"name": "negative_values", "fn": "two_sum", "args": [[-3, 4, 3, 90], 0], "expected": [0, 2]},
        ],
        "recommended_execution_mode": "server_container",
    },
    {
        "task_slug": "brier-ece-ml-eval-lab",
        "concept_slug": "calibration-uncertainty",
        "title": "Implement Proper Scoring Rule: Brier Score",
        "task_format": "code",
        "prompt_md": (
            "Implement `brier_score(y_true, y_prob)` computing the mean squared probability error "
            "`sum((p - y)**2) / len(y_true)` rounded to 4 decimal places."
        ),
        "starter_code": (
            "def brier_score(y_true, y_prob):\n"
            "    if not y_true:\n"
            "        return 0.0\n"
            "    total = sum((p - y) ** 2 for y, p in zip(y_true, y_prob))\n"
            "    return round(total / len(y_true), 4)\n"
        ),
        "rubric_criteria": [
            "Computes mean squared error between binary labels and probabilities",
            "Perfect deterministic predictions yield 0.0",
            "Handles empty input safely without ZeroDivisionError",
        ],
        "tests": [
            {"name": "calibrated_sample", "fn": "brier_score", "args": [[1, 0, 1, 0], [0.9, 0.1, 0.8, 0.2]], "expected": 0.025},
            {"name": "perfect_preds", "fn": "brier_score", "args": [[1, 0], [1.0, 0.0]], "expected": 0.0},
            {"name": "overconfident_miss", "fn": "brier_score", "args": [[0, 1], [0.9, 0.1]], "expected": 0.81},
        ],
        "recommended_execution_mode": "server_container",
    },
    {
        "task_slug": "bayes-posterior-debugging-lab",
        "concept_slug": "bayes-theorem",
        "title": "Debug Base-Rate Neglect in Sequential Bayes Update",
        "task_format": "debugging",
        "prompt_md": (
            "Fix `bayes_posterior(prior, sensitivity, false_pos_rate)` so it returns the exact "
            "posterior `P(H | +)` rounded to 4 decimal places instead of ignoring the denominator."
        ),
        "starter_code": (
            "def bayes_posterior(prior, sensitivity, false_pos_rate):\n"
            "    tp = prior * sensitivity\n"
            "    fp = (1.0 - prior) * false_pos_rate\n"
            "    return round(tp / (tp + fp), 4)\n"
        ),
        "rubric_criteria": [
            "Applies law of total probability P(+) = P(H)P(+|H) + P(~H)P(+|~H)",
            "Handles rare 1% base rates accurately without base-rate fallacy",
        ],
        "tests": [
            {"name": "rare_base_rate", "fn": "bayes_posterior", "args": [0.01, 0.9, 0.09], "expected": 0.0917},
            {"name": "balanced_prior", "fn": "bayes_posterior", "args": [0.5, 0.8, 0.2], "expected": 0.8},
        ],
        "recommended_execution_mode": "server_container",
    },
    {
        "task_slug": "sql-running-mastery-lab",
        "concept_slug": "sql-window-functions",
        "title": "Analytical SQL: Per-User Running Score",
        "task_format": "sql",
        "prompt_md": (
            "Write a read-only SQL SELECT query over `events(user_id, step_num, score)` returning "
            "`user_id, step_num, SUM(score) OVER (PARTITION BY user_id ORDER BY step_num) AS running_total` "
            "ordered by `user_id, step_num`."
        ),
        "starter_code": (
            "SELECT\n"
            "    user_id,\n"
            "    step_num,\n"
            "    SUM(score) OVER (PARTITION BY user_id ORDER BY step_num) AS running_total\n"
            "FROM events\n"
            "ORDER BY user_id, step_num;"
        ),
        "rubric_criteria": [
            "Uses window SUM(...) OVER (PARTITION BY ... ORDER BY ...)",
            "Preserves every row without collapsing via GROUP BY",
            "Matches expected running cumulative totals across multiple users",
        ],
        "tests": [
            {"name": "ephemeral_sqlite_window_check", "expected_rows": [["u1", 1, 1.0], ["u1", 2, 1.5], ["u2", 1, 0.0]]},
        ],
        "recommended_execution_mode": "server_container",
    },
]

FORBIDDEN_PYTHON_AST = (
    ast.Import,
    ast.ImportFrom,
    ast.While,
    ast.With,
    ast.AsyncWith,
    ast.Global,
    ast.Nonlocal,
    ast.ClassDef,
    ast.Delete,
)
FORBIDDEN_CALLS = {"open", "eval", "exec", "compile", "__import__", "getattr", "setattr", "globals", "locals", "vars"}


def _validate_python_ast(code_text: str) -> str | None:
    try:
        tree = ast.parse(code_text)
    except SyntaxError as exc:
        return f"SyntaxError: {exc.msg} (line {exc.lineno})"

    for node in ast.walk(tree):
        if isinstance(node, FORBIDDEN_PYTHON_AST):
            return f"Disallowed AST construct: {type(node).__name__}"
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            return "Disallowed private/dunder attribute access"
        if isinstance(node, ast.Name) and (node.id in FORBIDDEN_CALLS or node.id.startswith("__")):
            return f"Disallowed identifier: {node.id}"
    return None


def _run_python_isolated_subprocess(code_text: str, tests: list[dict[str, Any]]) -> tuple[list[PracticeTestResultOut], int]:
    """Execute untrusted Python solution in an isolated, env-stripped child process (-I -S)."""
    ast_err = _validate_python_ast(code_text)
    if ast_err:
        return [PracticeTestResultOut(name="ast_security_gate", passed=False, detail=ast_err)], 0

    harness = (
        "import json\n"
        f"{code_text}\n\n"
        "TESTS = " + json.dumps(tests) + "\n"
        "SAFE_NS = {\n"
        "    'min': min, 'max': max, 'len': len, 'range': range, 'enumerate': enumerate,\n"
        "    'dict': dict, 'list': list, 'tuple': tuple, 'abs': abs, 'float': float,\n"
        "    'int': int, 'sum': sum, 'round': round, 'zip': zip, 'sorted': sorted\n"
        "}\n"
        "results = []\n"
        "for t in TESTS:\n"
        "    try:\n"
        "        fn = globals()[t['fn']]\n"
        "        out = fn(*t['args'])\n"
        "        ok = out == t['expected']\n"
        "        results.append({'name': t['name'], 'passed': bool(ok), 'detail': f'got {out}, expected {t[\"expected\"]}'})\n"
        "    except Exception as exc:\n"
        "        results.append({'name': t['name'], 'passed': False, 'detail': f'{type(exc).__name__}: {exc}'})\n"
        "print(json.dumps(results))\n"
    )

    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory() as tmpdir:
        script_path = Path(tmpdir) / "submission_runner.py"
        script_path.write_text(harness, encoding="utf-8")
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-S", str(script_path)],
                cwd=tmpdir,
                env={},
                capture_output=True,
                text=True,
                timeout=2.5,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return [PracticeTestResultOut(name="timeout_limit", passed=False, detail="Exceeded 2.5s wall-clock limit.")], 2500

    runtime_ms = int((time.perf_counter() - t0) * 1000)
    if proc.returncode != 0:
        err_msg = (proc.stderr or "Runner failed").strip()[:300]
        return [PracticeTestResultOut(name="runtime", passed=False, detail=err_msg)], runtime_ms

    try:
        parsed = json.loads(proc.stdout.strip().splitlines()[-1])
        return [PracticeTestResultOut(**row) for row in parsed], runtime_ms
    except Exception:
        return [PracticeTestResultOut(name="output_parse", passed=False, detail="Invalid runner output.")], runtime_ms


def _run_sql_ephemeral_sandbox(sql_text: str, tests: list[dict[str, Any]]) -> tuple[list[PracticeTestResultOut], int]:
    """Execute read-only SQL query against an ephemeral in-memory SQLite fixture DB."""
    upper = sql_text.upper()
    for forbidden in ("DROP ", "ALTER ", "DELETE ", "INSERT ", "UPDATE ", "ATTACH ", "PRAGMA ", "CREATE "):
        if forbidden in upper:
            return [
                PracticeTestResultOut(
                    name="sql_readonly_gate",
                    passed=False,
                    detail=f"Disallowed SQL keyword: {forbidden.strip()}",
                )
            ], 0

    t0 = time.perf_counter()
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute("CREATE TABLE events (user_id TEXT, step_num INTEGER, score REAL)")
        conn.executemany(
            "INSERT INTO events VALUES (?, ?, ?)",
            [("u1", 1, 1.0), ("u1", 2, 0.5), ("u2", 1, 0.0)],
        )
        rows = [list(r) for r in conn.execute(sql_text).fetchall()]
        expected = tests[0]["expected_rows"]
        passed = rows == expected
        detail = f"returned {rows}, expected {expected}"
        return [PracticeTestResultOut(name=tests[0]["name"], passed=passed, detail=detail)], int((time.perf_counter() - t0) * 1000)
    except Exception as exc:
        return [PracticeTestResultOut(name="sql_exec", passed=False, detail=str(exc))], int((time.perf_counter() - t0) * 1000)
    finally:
        conn.close()


async def list_practice_tasks(db: AsyncSession) -> list[PracticeTaskOut]:
    """Return all curated Practice Lab tasks mapped to seed concepts."""
    domains = {d.id: d.name for d in (await db.execute(select(Domain))).scalars().all()}
    concepts = {
        c.slug: c
        for c in (await db.execute(select(Concept).where(Concept.is_seed.is_(True)))).scalars().all()
    }
    out: list[PracticeTaskOut] = []
    for task in PRACTICE_TASKS:
        c = concepts.get(task["concept_slug"])
        if c is None:
            continue
        out.append(
            PracticeTaskOut(
                task_slug=task["task_slug"],
                concept_id=c.id,
                concept_slug=c.slug,
                concept_name=c.name,
                domain_name=domains.get(c.domain_id, "General"),
                title=task["title"],
                task_format=task["task_format"],
                prompt_md=task["prompt_md"],
                starter_code=task["starter_code"],
                rubric_criteria=task["rubric_criteria"],
                test_cases_preview=[
                    {"name": t["name"], "input": t.get("args", "ephemeral_table")}
                    for t in task["tests"]
                ],
                recommended_execution_mode=task["recommended_execution_mode"],
            )
        )
    return out


async def submit_practice_solution(
    db: AsyncSession,
    user_id: UUID,
    payload: PracticeSubmitRequest,
) -> PracticeSubmitResponse:
    """Evaluate untrusted user code/SQL, persist CodeSubmission + EvidenceEvent, and update mastery."""
    task = next((t for t in PRACTICE_TASKS if t["task_slug"] == payload.task_slug), None)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Practice task not found.")

    concept = (
        await db.execute(
            select(Concept).where(Concept.slug == task["concept_slug"], Concept.is_seed.is_(True))
        )
    ).scalar_one_or_none()
    if concept is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mapped concept not found.")

    # Ensure an AssessmentItem exists for foreign-key linkage
    item_id = deterministic_uuid("practice-item", task["task_slug"])
    item = await db.get(AssessmentItem, item_id)
    if item is None:
        item = AssessmentItem(
            id=item_id,
            concept_id=concept.id,
            item_format=task["task_format"],
            prompt_md=task["prompt_md"],
            options_json={"task_slug": task["task_slug"]},
            answer_key_json={"rubric": task["rubric_criteria"]},
            misconception_distractors_json={},
            difficulty_b=concept.difficulty_prior,
            median_latency_ms=60000,
        )
        db.add(item)
        await db.flush()

    mode = payload.execution_mode_requested
    if mode in ("client_pyodide_wasm", "client_sqlite_wasm"):
        boundary_note = (
            f"Executed client-side via {mode}. Browser WASM execution is a convenience runtime "
            "for lightweight exercises and is NOT a secure server-side sandbox."
        )
        # Re-verify deterministically on server too so untrusted client claims cannot spoof mastery
        if task["task_format"] == "sql":
            test_results, runtime_ms = _run_sql_ephemeral_sandbox(payload.submitted_code, task["tests"])
        else:
            test_results, runtime_ms = _run_python_isolated_subprocess(payload.submitted_code, task["tests"])
    else:
        mode = "server_container"
        boundary_note = (
            "Executed server-side in an isolated, env-stripped, AST-validated sandbox "
            "(2.5s wall-clock cap; read-only ephemeral SQLite memory DB for SQL) without DB/network access."
        )
        if task["task_format"] == "sql":
            test_results, runtime_ms = _run_sql_ephemeral_sandbox(payload.submitted_code, task["tests"])
        else:
            test_results, runtime_ms = _run_python_isolated_subprocess(payload.submitted_code, task["tests"])

    passed_count = sum(1 for r in test_results if r.passed)
    total_count = max(len(test_results), 1)
    score = round(passed_count / total_count, 3)
    rubric_passed = passed_count == total_count and total_count > 0

    submission = CodeSubmission(
        user_id=user_id,
        item_id=item.id,
        execution_mode=mode,
        code_sha256=sha256_hex(payload.submitted_code),
        passed_tests=passed_count,
        total_tests=total_count,
        runtime_ms=runtime_ms,
        memory_kb=0,
    )
    db.add(submission)

    now = datetime.now(UTC)
    session = DiagnosticSession(
        user_id=user_id,
        session_kind="practice",
        target_concept_id=concept.id,
        model_version="practice_lab_0.6.0",
        started_at=now,
        completed_at=now,
    )
    db.add(session)
    await db.flush()

    ev_prov = "server_sandbox" if mode == "server_container" else mode
    event = EvidenceEvent(
        user_id=user_id,
        session_id=session.id,
        item_id=item.id,
        concept_id=concept.id,
        is_correct=rubric_passed,
        score=score,
        response_latency_ms=payload.response_latency_ms,
        self_confidence=payload.self_confidence,
        selected_distractor_tag=None if rubric_passed else "failed_practice_tests",
        execution_provenance=ev_prov,
        question_selection_reason={"task_slug": task["task_slug"], "execution_mode": mode},
        created_at=now,
    )
    db.add(event)
    await db.flush()

    history_rows = (
        await db.execute(
            select(EvidenceEvent, AssessmentItem)
            .join(AssessmentItem, AssessmentItem.id == EvidenceEvent.item_id)
            .where(EvidenceEvent.user_id == user_id, EvidenceEvent.concept_id == concept.id)
            .order_by(EvidenceEvent.created_at)
        )
    ).all()

    state_row = (
        await db.execute(
            select(UserConceptState).where(
                UserConceptState.user_id == user_id,
                UserConceptState.concept_id == concept.id,
            )
        )
    ).scalar_one_or_none()

    practical_ok = bool((state_row.practical_validated if state_row else False) or rubric_passed)
    updated = recompute_concept_state(
        prior_mastery=0.35 if state_row is None else min(0.65, max(0.20, state_row.mastery_prob)),
        events_with_items=history_rows,
        practical_validated=practical_ok,
        now=now,
    )

    if state_row is None:
        state_row = UserConceptState(
            user_id=user_id,
            concept_id=concept.id,
            mastery_prob=updated.mastery_prob,
            epistemic_uncertainty=updated.epistemic_uncertainty,
            aleatoric_uncertainty=updated.aleatoric_uncertainty,
            ci_lower=updated.ci_lower,
            ci_upper=updated.ci_upper,
            fragile_risk_score=updated.fragile_risk_score,
            corroborated_fragile_count=updated.corroborated_fragile_count,
            knowledge_state=updated.knowledge_state,
            stability_days=updated.stability_days,
            last_evidence_at=updated.last_evidence_at,
            practical_validated=practical_ok,
            model_name="bkt_wilson",
            model_version="0.6.0",
        )
        db.add(state_row)
    else:
        state_row.mastery_prob = updated.mastery_prob
        state_row.epistemic_uncertainty = updated.epistemic_uncertainty
        state_row.ci_lower = updated.ci_lower
        state_row.ci_upper = updated.ci_upper
        state_row.fragile_risk_score = updated.fragile_risk_score
        state_row.corroborated_fragile_count = updated.corroborated_fragile_count
        state_row.knowledge_state = updated.knowledge_state
        state_row.stability_days = updated.stability_days
        state_row.last_evidence_at = updated.last_evidence_at
        state_row.practical_validated = practical_ok
    await db.flush()

    return PracticeSubmitResponse(
        submission_id=submission.id,
        task_slug=task["task_slug"],
        concept_name=concept.name,
        execution_mode_used=mode,
        execution_boundary_note=boundary_note,
        passed_tests=passed_count,
        total_tests=total_count,
        score=score,
        runtime_ms=runtime_ms,
        rubric_passed=rubric_passed,
        test_results=test_results,
        updated_state=ConceptEpistemicSnapshot(
            concept_id=concept.id,
            concept_name=concept.name,
            mastery_prob=updated.mastery_prob,
            epistemic_uncertainty=updated.epistemic_uncertainty,
            ci_lower=updated.ci_lower,
            ci_upper=updated.ci_upper,
            fragile_risk_score=updated.fragile_risk_score,
            corroborated_fragile_count=updated.corroborated_fragile_count,
            knowledge_state=updated.knowledge_state,
            n_effective=updated.n_effective,
        ),
    )
