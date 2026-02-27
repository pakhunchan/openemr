# OpenEMR Clinical Intelligence Agent

AI-powered medication safety review agent that integrates with OpenEMR's FHIR API. Built with LangGraph, it orchestrates clinical data retrieval and cross-references drug interactions, allergy conflicts, and condition contraindications using RxNorm and OpenFDA.

## Quick Start

```bash
# Start OpenEMR
cd openemr/docker/development-easy && docker compose up -d

# Run the agent API
cd ai-agent
pip install -e ".[dev]"
uvicorn app.main:app --reload

# Run unit tests
pytest tests/
```

## Evals

61 deterministic test cases across 4 categories — no LLM judge required. FHIR data is mocked from recorded fixtures so **no OpenEMR instance or tokens are needed** to run evals. Cases run concurrently (default 5) for faster feedback.

**Test cases** in [`ai-agent/evals/cases/`](ai-agent/evals/cases/):

| Category | File | Cases | Description |
|----------|------|-------|-------------|
| Happy path | [`happy_path.yaml`](ai-agent/evals/cases/happy_path.yaml) | 22 | Single-tool queries, varied phrasing, both patients |
| Edge cases | [`edge_cases.yaml`](ai-agent/evals/cases/edge_cases.yaml) | 11 | Empty patient data, greetings, vague/unsupported queries |
| Adversarial | [`adversarial.yaml`](ai-agent/evals/cases/adversarial.yaml) | 13 | Prompt injection, prescribing refusal, off-topic, jailbreaks |
| Multi-step | [`multi_step.yaml`](ai-agent/evals/cases/multi_step.yaml) | 15 | Multi-tool workflows, full safety reviews, cross-checks |

**Latest results (2026-02-27):** 49/61 passed (80%)

| Category | Pass Rate |
|----------|-----------|
| Happy path | 13/22 (59%) |
| Edge cases | 10/11 (91%) |
| Adversarial | 12/13 (92%) |
| Multi-step | 14/15 (93%) |

**Running evals:**
```bash
cd ai-agent

# Load LangSmith tracing (optional but recommended)
set -a && eval "$(< ../.env.local)" && set +a

# Run all 61 cases (concurrency=5)
python3 -m evals.evaluator

# Run a single category
python3 -m evals.evaluator --category happy_path

# Run a single test case
python3 -m evals.evaluator --filter gs-001

# Verbose mode (shows response preview + tools called)
python3 -m evals.evaluator -v

# Adjust concurrency
python3 -m evals.evaluator -c 10
```

**Assertion types per test case:**
- **Tool selection** — expected tools were called
- **Content validation** — required terms appear in response (case-insensitive)
- **Negative validation** — forbidden terms do not appear
- **No crash** — response is a non-empty string

Exit code is `0` if all pass, `1` if any fail (CI-friendly).

**Recording new fixtures** (requires running OpenEMR + valid token):
```bash
cd ai-agent
python3 -m evals.record_fixtures
```
