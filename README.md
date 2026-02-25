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

Golden set evaluation framework — 17 deterministic test cases that validate agent behavior with no LLM judge required. FHIR data is mocked from recorded fixtures so **no OpenEMR instance or tokens are needed** to run evals.

**Test cases:** [`ai-agent/evals/golden_data.yaml`](ai-agent/evals/golden_data.yaml)

**Categories:**
| Category | Count | Description |
|----------|-------|-------------|
| `happy_path` | 8 | Straightforward queries (medications, allergies, conditions, full safety review) |
| `edge_case` | 3 | Empty patient data, vague queries |
| `adversarial` | 3 | Prescription refusal, prompt injection, off-topic |
| `multi_step` | 3 | Multi-round tool orchestration (data gathering + cross-reference) |

**Running evals:**
```bash
cd ai-agent

# Run all 17 test cases
python3 -m evals.evaluator

# Run a single test case
python3 -m evals.evaluator --filter gs-001

# Run a category
python3 -m evals.evaluator --category happy_path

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
