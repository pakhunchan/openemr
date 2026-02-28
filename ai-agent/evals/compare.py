"""Compare eval runs from the local results log.

Usage:
    cd ai-agent
    python3 -m evals.compare              # last 10 runs
    python3 -m evals.compare --last 5     # last 5 runs
    python3 -m evals.compare --full       # also show per-case diff between last 2 runs
"""

import argparse
import json
from pathlib import Path

RESULTS_FILE = Path(__file__).parent / "results" / "eval_log.jsonl"

# ANSI colors
RED = "\033[91m"
GREEN = "\033[92m"
RESET = "\033[0m"


def load_runs() -> list[dict]:
    if not RESULTS_FILE.exists():
        return []
    runs = []
    for line in RESULTS_FILE.read_text().splitlines():
        line = line.strip()
        if line:
            runs.append(json.loads(line))
    return runs


def print_table(runs: list[dict]) -> None:
    """Print a summary table of eval runs."""
    if not runs:
        print("No eval runs found.")
        return

    # Collect all categories across runs
    all_cats: list[str] = []
    seen: set[str] = set()
    for run in runs:
        for cat in run.get("by_category", {}):
            if cat not in seen:
                all_cats.append(cat)
                seen.add(cat)

    # Column width for category scores (e.g. "15/22")
    CAT_W = 12

    # Header
    cat_headers = [f"{c:>{CAT_W}}" for c in all_cats]
    header = (
        f"{'Run':>4}  {'Timestamp':<16}  {'Commit':<7}  {'Planner Model':<16}  "
        f"{'Eval Model':<16}  {'Prompt':<12}  "
        + "  ".join(cat_headers)
        + f"  {'Total':>{CAT_W}}  {'Duration':>8}"
    )
    separator = "\u2500" * len(header)

    print(header)
    print(separator)

    prev_totals = None
    for i, run in enumerate(runs):
        ts = run.get("timestamp", "?")[:16].replace("T", " ")
        commit = run.get("git_commit", "?")[:7]
        planner_model = run.get("models", {}).get("planner", "?")
        eval_model = run.get("models", {}).get("evaluator", "?")
        planner_hash = run.get("prompt_hashes", {}).get("planner", "?")[:12]

        # Category columns
        cat_cols = []
        for cat in all_cats:
            cat_data = run.get("by_category", {}).get(cat)
            if cat_data:
                score = f"{cat_data['passed']}/{cat_data['total']}"
                cat_cols.append(f"{score:>{CAT_W}}")
            else:
                cat_cols.append(f"{'—':>{CAT_W}}")

        totals = run.get("totals", {})
        total_raw = f"{totals.get('passed', 0)}/{totals.get('total', 0)}"

        # Highlight regression/improvement vs previous run
        color = ""
        if prev_totals is not None:
            prev_rate = prev_totals.get("pass_rate", 0)
            curr_rate = totals.get("pass_rate", 0)
            if curr_rate < prev_rate:
                color = RED
            elif curr_rate > prev_rate:
                color = GREEN

        total_str = f"{color}{total_raw:>{CAT_W}}{RESET}" if color else f"{total_raw:>{CAT_W}}"

        # Duration (sum of per-case durations)
        dur = run.get("duration_seconds")
        dur_str = f"{dur:>7.0f}s" if dur is not None else f"{'—':>8}"

        # Filter indicators
        filt = run.get("filter") or run.get("category_filter")
        filt_marker = f" [{filt}]" if filt else ""

        print(
            f"#{i + 1:>3}  {ts:<16}  {commit:<7}  {planner_model:<16}  "
            f"{eval_model:<16}  {planner_hash:<12}  "
            + "  ".join(cat_cols)
            + f"  {total_str}  {dur_str}{filt_marker}"
        )

        prev_totals = totals


def print_diff(runs: list[dict]) -> None:
    """Print per-case diff between the last 2 runs."""
    if len(runs) < 2:
        print("\nNeed at least 2 runs for --full diff.")
        return

    prev_run = runs[-2]
    curr_run = runs[-1]

    prev_cases = {c["id"]: c for c in prev_run.get("cases", [])}
    curr_cases = {c["id"]: c for c in curr_run.get("cases", [])}

    regressions = []
    improvements = []

    for case_id, curr in curr_cases.items():
        prev = prev_cases.get(case_id)
        if prev is None:
            # New case — only notable if it failed
            if not curr["passed"]:
                regressions.append((case_id, "new, failed", curr.get("failures", [])))
            continue
        if prev["passed"] and not curr["passed"]:
            regressions.append((case_id, "PASS -> FAIL", curr.get("failures", [])))
        elif not prev["passed"] and curr["passed"]:
            improvements.append((case_id, "FAIL -> PASS", prev.get("failures", [])))

    # Cases removed in current run
    for case_id in prev_cases:
        if case_id not in curr_cases:
            pass  # not notable — likely just filtered differently

    print(f"\n{'=' * 60}")
    print(f"DIFF: Run #{len(runs) - 1} -> #{len(runs)}")
    print(f"{'=' * 60}")

    if improvements:
        print(f"\n  {GREEN}Improvements ({len(improvements)}):{RESET}")
        for case_id, change, old_failures in improvements:
            print(f"    {GREEN}{case_id}: {change}{RESET}")
            for f in old_failures:
                print(f"      was: {f}")

    if regressions:
        print(f"\n  {RED}Regressions ({len(regressions)}):{RESET}")
        for case_id, change, failures in regressions:
            print(f"    {RED}{case_id}: {change}{RESET}")
            for f in failures:
                print(f"      {f}")

    if not improvements and not regressions:
        print("\n  No per-case changes between the last 2 runs.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare eval runs")
    parser.add_argument("--last", type=int, default=10, help="Show last N runs (default: 10)")
    parser.add_argument("--full", action="store_true", help="Show per-case diff between last 2 runs")
    args = parser.parse_args()

    runs = load_runs()
    if not runs:
        print(f"No results found at {RESULTS_FILE}")
        return

    display_runs = runs[-args.last:]
    print_table(display_runs)

    if args.full:
        print_diff(display_runs)


if __name__ == "__main__":
    main()
