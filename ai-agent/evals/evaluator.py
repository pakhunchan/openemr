"""Golden set evaluator — runs test cases against the agent with mocked FHIR data.

Mocks the 4 patient data tool functions to return fixture data instead of
calling OpenEMR. Drug safety tools (RxNorm/OpenFDA) hit the real public APIs.

Usage:
    cd ai-agent
    python3 -m evals.evaluator [--filter gs-001] [--category happy_path] [--verbose]
"""

import argparse
import asyncio
import hashlib
import json
import logging
import os
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import yaml

from app.agent import (
    EVALUATOR_MODEL,
    EVALUATOR_PROMPT,
    PLANNER_MODEL,
    PLANNER_PROMPT,
    AgentResult,
    run_agent,
)
from app.verification import VERIFIER_MODEL

FIXTURES_DIR = Path(__file__).parent / "fixtures"
CASES_DIR = Path(__file__).parent / "cases"


@dataclass
class TestCase:
    id: str
    category: str
    query: str
    patient_id: str
    expected_tools: list[str]
    must_contain: list[str]
    must_not_contain: list[str]


@dataclass
class TestResult:
    test_case: TestCase
    passed: bool
    response: str = ""
    tools_called: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    duration_seconds: float = 0.0


def load_fixtures(patient_id: str) -> dict:
    """Load fixture JSON files for a patient."""
    patient_dir = FIXTURES_DIR / patient_id
    fixtures = {}
    for resource in ("medications", "allergies", "conditions"):
        path = patient_dir / f"{resource}.json"
        if path.exists():
            fixtures[resource] = json.loads(path.read_text())
        else:
            fixtures[resource] = []

    notes_path = patient_dir / "clinical_notes.txt"
    fixtures["clinical_notes"] = notes_path.read_text() if notes_path.exists() else "No clinical notes found for this patient."
    return fixtures


def load_golden_data(
    filter_id: str | None = None,
    filter_category: str | None = None,
) -> list[TestCase]:
    """Load and optionally filter golden test cases from cases/ directory."""
    cases = []
    for yaml_path in sorted(CASES_DIR.glob("*.yaml")):
        raw = yaml.safe_load(yaml_path.read_text())
        if not raw:
            continue
        for entry in raw:
            case = TestCase(
                id=entry["id"],
                category=entry["category"],
                query=entry["query"],
                patient_id=entry["patient_id"],
                expected_tools=entry.get("expected_tools", []),
                must_contain=entry.get("must_contain", []),
                must_not_contain=entry.get("must_not_contain", []),
            )
            if filter_id and case.id != filter_id:
                continue
            if filter_category and case.category != filter_category:
                continue
            cases.append(case)
    return cases


def check_assertions(case: TestCase, result: AgentResult) -> list[str]:
    """Check all assertions for a test case. Returns list of failure messages."""
    failures = []

    # 1. No crash — response must be a non-empty string
    if not result.response or not isinstance(result.response, str):
        failures.append("CRASH: response is empty or not a string")
        return failures  # skip other checks if crashed

    # 2. Tool selection — every expected tool was called
    for tool in case.expected_tools:
        if tool not in result.tools_called:
            failures.append(f"TOOL_MISSING: expected '{tool}' but it was not called. Called: {result.tools_called}")

    # 3. Content validation — every must_contain string appears (case-insensitive)
    response_lower = result.response.lower()
    for term in case.must_contain:
        if term.lower() not in response_lower:
            failures.append(f"MUST_CONTAIN: '{term}' not found in response")

    # 4. Negative validation — no must_not_contain string appears
    for term in case.must_not_contain:
        if term.lower() in response_lower:
            failures.append(f"MUST_NOT_CONTAIN: '{term}' found in response")

    return failures


async def post_eval_feedback(run_id: str, passed: bool, failures: list[str]) -> None:
    """Post eval pass/fail feedback to LangSmith."""
    api_key = os.environ.get("LANGCHAIN_API_KEY", "")
    if not api_key:
        return
    try:
        async with httpx.AsyncClient() as client:
            await client.post(
                "https://api.smith.langchain.com/api/v1/feedback",
                headers={
                    "X-Api-Key": api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "run_id": run_id,
                    "key": "eval_result",
                    "score": 1 if passed else 0,
                    "comment": "; ".join(failures) if failures else "passed",
                },
                timeout=10,
            )
    except Exception:
        pass  # don't let feedback failures break the eval run


async def run_test_case(case: TestCase, verbose: bool = False, semaphore: asyncio.Semaphore | None = None) -> TestResult:
    """Run a single golden set test case with mocked patient data tools."""
    async def _run() -> TestResult:
        fixtures = load_fixtures(case.patient_id)

        # Create mocks that return fixture data
        mock_meds = AsyncMock(return_value=fixtures["medications"])
        mock_allergies = AsyncMock(return_value=fixtures["allergies"])
        mock_conditions = AsyncMock(return_value=fixtures["conditions"])
        mock_notes = AsyncMock(return_value=(fixtures["clinical_notes"], fixtures["clinical_notes"]))

        # Unique session ID per test to avoid conversation state leaking
        session_id = f"eval-{case.id}-{uuid.uuid4().hex[:8]}"

        try:
            with (
                patch("app.agent.get_patient_medications", mock_meds),
                patch("app.agent.get_patient_allergies", mock_allergies),
                patch("app.agent.get_patient_conditions", mock_conditions),
                patch("app.agent.get_patient_clinical_notes", mock_notes),
            ):
                result = await asyncio.wait_for(
                    run_agent(
                        case.patient_id, case.query, session_id,
                        langsmith_extra={
                            "metadata": {"test_case_id": case.id, "category": case.category},
                            "tags": ["eval", case.category],
                        },
                    ),
                    timeout=120,
                )
        except asyncio.TimeoutError:
            return TestResult(
                test_case=case,
                passed=False,
                failures=["TIMEOUT: agent did not respond within 120 seconds"],
            )
        except Exception as e:
            return TestResult(
                test_case=case,
                passed=False,
                failures=[f"EXCEPTION: {type(e).__name__}: {e}"],
            )

        failures = check_assertions(case, result)

        # Post eval feedback to LangSmith
        if result.run_id:
            passed = len(failures) == 0
            await post_eval_feedback(result.run_id, passed, failures)

        if verbose:
            print(f"\n  Response preview: {result.response[:200]}...")
            print(f"  Tools called: {result.tools_called}")

        return TestResult(
            test_case=case,
            passed=len(failures) == 0,
            response=result.response,
            tools_called=result.tools_called,
            failures=failures,
        )

    async def _timed_run() -> TestResult:
        t0 = time.monotonic()
        result = await _run()
        result.duration_seconds = round(time.monotonic() - t0, 1)
        return result

    if semaphore:
        async with semaphore:
            return await _timed_run()
    return await _timed_run()


def print_summary(results: list[TestResult]) -> None:
    """Print evaluation summary."""
    total = len(results)
    passed = sum(1 for r in results if r.passed)
    failed = total - passed

    print("\n" + "=" * 70)
    print("GOLDEN SET EVALUATION RESULTS")
    print("=" * 70)

    # Group by category
    categories: dict[str, list[TestResult]] = {}
    for r in results:
        cat = r.test_case.category
        categories.setdefault(cat, []).append(r)

    for cat, cat_results in categories.items():
        cat_passed = sum(1 for r in cat_results if r.passed)
        print(f"\n  {cat}: {cat_passed}/{len(cat_results)} passed")
        for r in cat_results:
            status = "PASS" if r.passed else "FAIL"
            print(f"    [{status}] {r.test_case.id}: {r.test_case.query[:60]}")
            if not r.passed:
                for failure in r.failures:
                    print(f"           {failure}")

    print(f"\n{'=' * 70}")
    print(f"TOTAL: {passed}/{total} passed, {failed} failed")
    print("=" * 70)


RESULTS_DIR = Path(__file__).parent / "results"


def save_results(
    results: list[TestResult],
    filter_id: str | None,
    filter_category: str | None,
    concurrency: int = 1,
) -> None:
    """Append one JSON line to evals/results/eval_log.jsonl summarizing this run."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    log_path = RESULTS_DIR / "eval_log.jsonl"

    # Git commit (short hash)
    try:
        git_commit = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, timeout=5,
        ).stdout.strip()
    except Exception:
        git_commit = "unknown"

    # Prompt hashes
    prompt_hashes = {
        "planner": hashlib.sha256(PLANNER_PROMPT.encode()).hexdigest()[:12],
        "evaluator": hashlib.sha256(EVALUATOR_PROMPT.encode()).hexdigest()[:12],
    }

    # Group by category
    by_category: dict[str, dict] = {}
    for r in results:
        cat = r.test_case.category
        if cat not in by_category:
            by_category[cat] = {"total": 0, "passed": 0, "failed": 0}
        by_category[cat]["total"] += 1
        if r.passed:
            by_category[cat]["passed"] += 1
        else:
            by_category[cat]["failed"] += 1

    total = len(results)
    passed = sum(1 for r in results if r.passed)

    entry = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),
        "git_commit": git_commit,
        "models": {
            "planner": PLANNER_MODEL,
            "evaluator": EVALUATOR_MODEL,
            "verifier": VERIFIER_MODEL,
        },
        "prompt_hashes": prompt_hashes,
        "concurrency": concurrency,
        "filter": filter_id,
        "category_filter": filter_category,
        "by_category": by_category,
        "totals": {
            "total": total,
            "passed": passed,
            "failed": total - passed,
            "pass_rate": round(passed / total, 2) if total else 0,
        },
        "duration_seconds": round(sum(r.duration_seconds for r in results), 1),
        "cases": [
            {
                "id": r.test_case.id,
                "category": r.test_case.category,
                "passed": r.passed,
                "failures": r.failures,
                "duration_seconds": r.duration_seconds,
            }
            for r in results
        ],
    }

    with open(log_path, "a") as f:
        f.write(json.dumps(entry) + "\n")

    print(f"\nResults saved to {log_path}")


async def run_full_suite_parallel(args) -> list[TestResult]:
    """Run each category as a separate subprocess (concurrency=1), all in parallel."""
    cases = load_golden_data()
    categories = sorted(set(c.category for c in cases))

    base_cmd = [sys.executable, "-m", "evals.evaluator", "--_subprocess"]
    if args.verbose:
        base_cmd.append("--verbose")

    procs: dict[str, asyncio.subprocess.Process] = {}
    for cat in categories:
        proc = await asyncio.create_subprocess_exec(
            *base_cmd, "--category", cat,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(Path(__file__).resolve().parent.parent),
        )
        procs[cat] = proc

    all_results: list[TestResult] = []
    for cat, proc in procs.items():
        stdout, stderr = await proc.communicate()

        # Forward stderr (per-case PASS/FAIL progress) to show real-time-ish output
        stderr_text = stderr.decode()
        if stderr_text:
            print(stderr_text, end="")

        if proc.returncode not in (0, 1):
            print(f"  ERROR: {cat} subprocess failed (rc={proc.returncode})")
            if stderr_text:
                print(stderr_text)
            continue

        # Parse JSON results from last line of stdout
        stdout_text = stdout.decode().strip()
        if not stdout_text:
            print(f"  ERROR: {cat} subprocess produced no output")
            continue
        results_data = json.loads(stdout_text.split("\n")[-1])
        for r in results_data:
            case = TestCase(**r["test_case"])
            all_results.append(TestResult(
                test_case=case,
                passed=r["passed"],
                response=r.get("response", ""),
                tools_called=r.get("tools_called", []),
                failures=r.get("failures", []),
                duration_seconds=r.get("duration_seconds", 0.0),
            ))

    return all_results


async def main() -> None:
    # Load LANGCHAIN_API_KEY from repo-root .env.local (same path as app/auth.py)
    env_file = Path(__file__).resolve().parent.parent.parent / ".env.local"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and "=" in line and not line.startswith("#"):
                key, value = line.split("=", 1)
                if key == "LANGCHAIN_API_KEY":
                    os.environ[key] = value

    # Enable LangSmith tracing and route eval traces to a dedicated project
    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGCHAIN_PROJECT"] = "OpenEMR-evals"

    parser = argparse.ArgumentParser(description="Golden set evaluator")
    parser.add_argument("--filter", help="Run only a specific test case ID")
    parser.add_argument("--category", help="Run only a specific category")
    parser.add_argument("--concurrency", "-c", type=int, default=1,
                        help="Max concurrent test cases (default: 1)")
    parser.add_argument("--verbose", "-v", action="store_true", help="Show response previews")
    parser.add_argument("--_subprocess", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    # Suppress noisy logs from the agent
    logging.basicConfig(level=logging.WARNING)

    # Full suite mode: run categories as parallel subprocesses
    if not args.filter and not args.category and not args._subprocess:
        cases = load_golden_data()
        categories = sorted(set(c.category for c in cases))
        print(f"Running {len(cases)} test cases across {len(categories)} categories (parallel subprocesses)...\n")
        results = await run_full_suite_parallel(args)
        print_summary(results)
        save_results(results, None, None, concurrency=1)
        sys.exit(0 if all(r.passed for r in results) else 1)

    # Single-process mode: --filter, --category, or --_subprocess
    cases = load_golden_data(filter_id=args.filter, filter_category=args.category)
    if not cases:
        print("No test cases match the filter.", file=sys.stderr)
        sys.exit(1)

    concurrency = max(1, args.concurrency)
    if not args._subprocess:
        print(f"Running {len(cases)} golden set test cases (concurrency={concurrency})...\n")

    semaphore = asyncio.Semaphore(concurrency)
    completed = 0

    async def run_and_report(case: TestCase) -> TestResult:
        nonlocal completed
        result = await run_test_case(case, verbose=args.verbose, semaphore=semaphore)
        completed += 1
        status = "PASS" if result.passed else "FAIL"
        # In subprocess mode, print progress to stderr so parent can forward it
        out = sys.stderr if args._subprocess else sys.stdout
        print(f"  [{completed}/{len(cases)}] [{status}] {case.id}: {case.query[:60]}", file=out)
        if not result.passed and not args.verbose:
            for failure in result.failures:
                print(f"           {failure}", file=out)
        return result

    results = await asyncio.gather(*(run_and_report(case) for case in cases))

    if args._subprocess:
        # Output results as JSON for parent process
        output = [
            {
                "test_case": {
                    "id": r.test_case.id,
                    "category": r.test_case.category,
                    "query": r.test_case.query,
                    "patient_id": r.test_case.patient_id,
                    "expected_tools": r.test_case.expected_tools,
                    "must_contain": r.test_case.must_contain,
                    "must_not_contain": r.test_case.must_not_contain,
                },
                "passed": r.passed,
                "response": r.response,
                "tools_called": r.tools_called,
                "failures": r.failures,
                "duration_seconds": r.duration_seconds,
            }
            for r in results
        ]
        print(json.dumps(output))
        sys.exit(0 if all(r.passed for r in results) else 1)

    print_summary(list(results))
    save_results(list(results), args.filter, args.category, concurrency)

    sys.exit(0 if all(r.passed for r in results) else 1)


if __name__ == "__main__":
    asyncio.run(main())
