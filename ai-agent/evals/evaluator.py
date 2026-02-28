"""Golden set evaluator — runs test cases against the agent with mocked FHIR data.

Mocks the 3 patient data tool functions to return fixture data instead of
calling OpenEMR. Drug safety tools (RxNorm/OpenFDA) hit the real public APIs.

Usage:
    cd ai-agent
    python3 -m evals.evaluator [--filter gs-001] [--category happy_path] [--verbose]
"""

import argparse
import asyncio
import json
import logging
import os
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import yaml

from app.agent import AgentResult, run_agent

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


def load_fixtures(patient_id: str) -> dict[str, list[dict]]:
    """Load fixture JSON files for a patient."""
    patient_dir = FIXTURES_DIR / patient_id
    fixtures = {}
    for resource in ("medications", "allergies", "conditions"):
        path = patient_dir / f"{resource}.json"
        if path.exists():
            fixtures[resource] = json.loads(path.read_text())
        else:
            fixtures[resource] = []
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

        # Unique session ID per test to avoid conversation state leaking
        session_id = f"eval-{case.id}-{uuid.uuid4().hex[:8]}"

        try:
            with (
                patch("app.agent.get_patient_medications", mock_meds),
                patch("app.agent.get_patient_allergies", mock_allergies),
                patch("app.agent.get_patient_conditions", mock_conditions),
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

    if semaphore:
        async with semaphore:
            return await _run()
    return await _run()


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
    parser.add_argument("--concurrency", "-c", type=int, default=5,
                        help="Max concurrent test cases (default: 5)")
    parser.add_argument("--verbose", "-v", action="store_true", help="Show response previews")
    args = parser.parse_args()

    # Suppress noisy logs from the agent
    logging.basicConfig(level=logging.WARNING)

    cases = load_golden_data(filter_id=args.filter, filter_category=args.category)
    if not cases:
        print("No test cases match the filter.")
        sys.exit(1)

    concurrency = max(1, args.concurrency)
    print(f"Running {len(cases)} golden set test cases (concurrency={concurrency})...\n")

    semaphore = asyncio.Semaphore(concurrency)
    completed = 0

    async def run_and_report(case: TestCase) -> TestResult:
        nonlocal completed
        result = await run_test_case(case, verbose=args.verbose, semaphore=semaphore)
        completed += 1
        status = "PASS" if result.passed else "FAIL"
        print(f"  [{completed}/{len(cases)}] [{status}] {case.id}: {case.query[:60]}")
        if not result.passed and not args.verbose:
            for failure in result.failures:
                print(f"           {failure}")
        return result

    results = await asyncio.gather(*(run_and_report(case) for case in cases))

    print_summary(list(results))

    sys.exit(0 if all(r.passed for r in results) else 1)


if __name__ == "__main__":
    asyncio.run(main())
