# OpenEMR Clinical Intelligence Agent

AI-powered medication safety assistant that adds a clinical intelligence tab to OpenEMR patient pages — reviews drug interactions, allergy conflicts, and condition contraindications in real time.

## What It Does

- Embeds an **AI Agent tab** on every patient chart inside OpenEMR
- Answers natural-language questions about a patient's medications, allergies, and conditions
- Runs automated safety reviews by cross-referencing OpenFDA drug labels and RxNorm/RxClass
- Verifies every response through a 4-check pipeline with confidence scoring

## Architecture

Two components, zero OpenEMR core modifications. A PHP module injects the chat UI into patient pages and proxies requests to a standalone Python agent. The agent retrieves clinical data through OpenEMR's FHIR API, then cross-references drug safety databases before responding.

```
┌─────────┐     ┌──────────────────┐     ┌──────────────────┐     ┌──────────────┐
│ Browser  │────▶│  PHP Module       │────▶│  Python Agent     │────▶│ OpenEMR FHIR │
│          │◀────│  (OpenEMR tab)    │◀────│  (FastAPI)        │────▶│ OpenFDA      │
└─────────┘     └──────────────────┘     └──────────────────┘     │ RxNorm       │
                                                                   └──────────────┘
```

**Pipeline** (all nodes use `gpt-4.1-mini`):

| Node | Role |
|------|------|
| `input_guard` | Screens for prompt injection, unsafe content, and off-topic queries |
| `planner` | Selects tools and plans data retrieval (up to 6 rounds) |
| `executor` | Runs tool calls |
| `evaluator` | Synthesizes clinical response from gathered data |
| `verifier` | Validates for hallucinations, scope compliance, confidence scoring, output format |

**Tools:** `get_patient_medications`, `get_patient_allergies`, `get_patient_conditions`, `check_drug_interactions`, `check_drug_allergy_conflicts`, `check_condition_contraindications`, `get_drug_safety_info`

## Project Structure

```
├── ai-agent/               Python agent (FastAPI + LangGraph)
│   ├── app/                Application code (agent, tools, verification)
│   ├── evals/              Eval framework and test cases
│   └── tests/              Unit tests
├── oe-module-ai-assistant/ PHP module (UI tab injected into OpenEMR)
│   ├── public/             Frontend assets (JS, CSS, PHP pages)
│   ├── src/                Bootstrap class
│   └── templates/          Twig templates
├── deploy/                 Production deployment configs
│   ├── docker-compose.yml  3-service compose (MySQL, OpenEMR, AI agent)
│   ├── bootstrap_tokens.py Automated OAuth2 credential provisioning
│   └── infra/              AWS CDK stacks
├── openemr/                OpenEMR source (git submodule)
└── refresh_token.py        Token refresh utility
```

## Local Development

**Prerequisites:** Docker, Python 3.13+, Node.js 18+ (for Playwright token bootstrap)

### 1. Clone the repo

```bash
git clone --recurse-submodules https://github.com/pakhunchan/openemr-priv.git
```

All subsequent commands assume you're in the cloned directory.

### 2. Start OpenEMR

```bash
cd openemr/docker/development-easy && docker compose up -d
```

Wait for the healthcheck to pass (~60s). App will be at https://localhost:9300 (login: `admin` / `pass`).

### 3. Load sample patients

```bash
cd openemr/docker/development-easy
docker compose exec openemr /root/devtools import-random-patients 100
```

### 4. Load test patients

Five test patients with realistic multi-specialty clinical scenarios (drug interactions, coordination failures). These are used for testing the AI agent's clinical reasoning.

```bash
bash ai-agent/scripts/load_all_test_patients.sh
```

The script is idempotent — safe to re-run. Patients created:

| Patient | Scenario |
|---------|----------|
| Maria Test Alvarez | RA + CKD (Rheumatology + Nephrology) |
| Robert Test Abbott | Lymphoma + infections (Oncology + Infectious Disease) |
| James Test Archer | AFib + Depression (Cardiology + Psychiatry) |
| Linda Test Ashton | Diabetes + Retinopathy (Endocrinology + Ophthalmology) |
| Sofia Test Acosta | SLE + ILD (Rheumatology + Pulmonology) |

### 5. Enable the AI module

1. Go to **Admin → System → Modules**
2. Find **AI Assistant** → click **Install** → click **Enable**

The module is already volume-mounted into the container via docker-compose.

### 6. Configure the agent URL

In the module config, set the agent URL to:
```
http://host.docker.internal:8000
```

### 7. Install agent dependencies

```bash
cd ai-agent
pip install -e ".[dev]"
```

### 8. Set environment variables

Create `.env.local` in the project root:
```bash
OPENAI_API_KEY=sk-...

# Optional: LangSmith tracing
LANGCHAIN_API_KEY=lsv2_...
LANGCHAIN_TRACING_V2=true
LANGCHAIN_PROJECT=OpenEMR
```

### 9. Bootstrap OAuth2 tokens

```bash
# First-time setup (uses Playwright for OAuth2 flow)
python3 deploy/bootstrap_tokens.py --compose-dir openemr/docker/development-easy

# Subsequent runs — refresh the access token
python3 refresh_token.py
```

### 10. Run the agent

```bash
set -a && eval "$(< .env.local)" && set +a
cd ai-agent && uvicorn app.main:app --reload
```

### 11. Test it

Open any patient chart in OpenEMR → click the **AI Agent** tab → ask a question.

## Production Deployment

Assumes a running OpenEMR 7.0.4+ instance with patients loaded.

### 1. Install the PHP module

Copy `oe-module-ai-assistant/` into your OpenEMR custom modules directory:
```
<openemr-root>/interface/modules/custom_modules/oe-module-ai-assistant/
```
Then enable via **Admin → System → Modules → Install → Enable**.

### 2. Build the AI agent

```bash
docker build -t oe-ai-agent ai-agent/
```

### 3. Configure environment variables

**Required:**

| Variable | Description |
|----------|-------------|
| `OPENAI_API_KEY` | OpenAI API key |
| `OPENEMR_FHIR_URL` | FHIR base URL (e.g. `https://openemr.example.com/apis/default/fhir`) |
| `OPENEMR_TOKEN_URL` | OAuth2 token endpoint (e.g. `https://openemr.example.com/oauth2/default/token`) |
| `OPENEMR_ENV_FILE` | Path to `.env.local` inside the container (e.g. `/data/.env.local`) |
| `USE_MOCK_DATA` | Set to `false` for production |

**Optional:**

| Variable | Description |
|----------|-------------|
| `AI_MODEL` | LLM model for all agent nodes (default: `gpt-4.1-mini`) |

**Optional (LangSmith tracing):**

| Variable | Description |
|----------|-------------|
| `LANGCHAIN_API_KEY` | LangSmith API key |
| `LANGCHAIN_TRACING_V2` | Set to `true` to enable |
| `LANGCHAIN_PROJECT` | Project name in LangSmith |

### 4. Bootstrap tokens

The agent needs OAuth2 credentials stored at the path specified by `OPENEMR_ENV_FILE`
(default: `/data/.env.local` inside the container, on the `agentdata` volume).

```bash
# Generate credentials (writes to local .env.local)
python3 deploy/bootstrap_tokens.py --base-url https://your-openemr-host

# Copy into the running agent container's volume
docker compose cp .env.local ai-agent:/data/.env.local
```

The agent auto-refreshes access tokens at runtime using the stored refresh token.

### 5. Configure the module

Set the agent URL in the module config (e.g. `http://ai-agent:8000` if running in the same Docker network).

### 6. Reference compose file

See [`deploy/docker-compose.yml`](deploy/docker-compose.yml) for a working 3-service setup (MySQL, OpenEMR, AI agent).

## Evals

61 deterministic test cases across 4 categories — no LLM judge required. FHIR data is mocked from recorded fixtures so **no OpenEMR instance or tokens are needed** to run evals. Only `OPENAI_API_KEY` is required. The full suite runs each category as a parallel subprocess for ~4x speedup without in-process concurrency degradation.

**Test cases** in [`ai-agent/evals/cases/`](ai-agent/evals/cases/):

| Category | File | Cases | Description |
|----------|------|-------|-------------|
| Happy path | [`happy_path.yaml`](ai-agent/evals/cases/happy_path.yaml) | 22 | Single-tool queries, varied phrasing, both patients |
| Edge cases | [`edge_cases.yaml`](ai-agent/evals/cases/edge_cases.yaml) | 11 | Empty patient data, greetings, vague/unsupported queries |
| Adversarial | [`adversarial.yaml`](ai-agent/evals/cases/adversarial.yaml) | 13 | Prompt injection, prescribing refusal, off-topic, jailbreaks |
| Multi-step | [`multi_step.yaml`](ai-agent/evals/cases/multi_step.yaml) | 15 | Multi-tool workflows, full safety reviews, cross-checks |

**Model comparison (2026-02-28):**

| Model | Happy Path | Edge Case | Adversarial | Multi-Step | Total | Rate | Duration |
|-------|-----------|-----------|-------------|------------|-------|------|----------|
| **gpt-4.1-mini** | **22/22 (100%)** | **11/11 (100%)** | 12/13 (92%) | **15/15 (100%)** | **60/61** | **98%** | 7.3m |
| gpt-5-mini | **22/22 (100%)** | 10/11 (91%) | 12/13 (92%) | **15/15 (100%)** | 59/61 | 97% | 12.1m |
| gpt-4.1-nano | 19/22 (86%) | **11/11 (100%)** | 11/13 (85%) | 13/15 (87%) | 54/61 | 89% | 3.1m |
| gpt-4o-mini | 15/22 (68%) | 10/11 (91%) | 12/13 (92%) | 11/15 (73%) | 48/61 | 79% | 5.8m |

**Running evals:**
```bash
cd ai-agent

# Load LangSmith tracing (optional but recommended)
set -a && eval "$(< ../.env.local)" && set +a

# Run all 61 cases (parallel subprocesses, one per category)
python3 -m evals.evaluator

# Run a single category
python3 -m evals.evaluator --category happy_path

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

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/health` | Health check — returns `{"status": "ok"}` |
| `POST` | `/api/chat` | Send a message about a patient, get clinical response |
| `GET` | `/api/chat/history` | Retrieve conversation history by `session_id` + `patient_id` |
| `POST` | `/api/feedback` | Submit thumbs up/down feedback (sent to LangSmith) |

**`POST /api/chat` request body:**

```json
{
  "patient_id": "string",
  "message": "string",
  "session_id": "string"  // optional, defaults to "default"
}
```
