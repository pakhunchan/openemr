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

Golden set evaluation framework (Stage 1) — 8 deterministic test cases that define baseline correctness with no LLM judge required. FHIR data is mocked from recorded fixtures so **no OpenEMR instance or tokens are needed** to run evals.

**Test cases:** [`ai-agent/evals/golden_data.yaml`](ai-agent/evals/golden_data.yaml)

The 8 happy-path cases cover single-tool queries (medications, allergies, conditions) and full multi-tool safety reviews across 2 patient fixtures.

**Running evals:**
```bash
cd ai-agent

# Run all 8 golden set cases
python3 -m evals.evaluator

# Run a single test case
python3 -m evals.evaluator --filter gs-001

# Verbose mode (shows response preview + tools called)
python3 -m evals.evaluator -v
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
