# OpenEMR AI Assistant

AI-powered clinical intelligence that adds an assistant tab to OpenEMR patient charts — reviews drug interactions, allergy conflicts, condition contraindications, and clinical notes across all specialties.

```
┌─────────┐     ┌──────────────────┐     ┌──────────────────┐     ┌──────────────┐
│ Browser  │────▶│  PHP Module       │────▶│  Python Agent     │────▶│ OpenEMR FHIR │
│          │◀────│  (OpenEMR tab)    │◀────│  (FastAPI)        │────▶│ OpenFDA      │
└─────────┘     └──────────────────┘     └──────────────────┘     │ RxNorm       │
                                                                   └──────────────┘
```

Two components, zero OpenEMR core modifications. A PHP module injects the chat UI into patient pages and proxies requests to a standalone Python agent. The agent retrieves clinical data through OpenEMR's FHIR API, then cross-references drug safety databases before responding.

**Live demo:** [openemr.pakhunchan.com](https://openemr.pakhunchan.com) — contact PakHun.Chan@gmail.com for login credentials

## Prerequisites

- **OpenEMR 7.0.4+** with the FHIR API enabled
- **Docker** (to run the AI agent container)
- **Python 3.8+** (for the one-time credential setup script)
- **OpenAI API key**

## Quick Start

### Step 1: Install the PHP Module

Copy the `oe-module-ai-assistant/` directory into your OpenEMR custom modules directory:

```bash
cp -r oe-module-ai-assistant/ /path/to/openemr/interface/modules/custom_modules/
```

Then enable it in the admin panel: **Admin > System > Modules > Install > Enable**.

See [`oe-module-ai-assistant/README.md`](oe-module-ai-assistant/README.md) for detailed module installation instructions.

### Step 2: Enable FHIR API & Password Grant

In the OpenEMR admin panel:

1. **Admin > Config > Connectors** — set **Enable FHIR API** to on
2. **Admin > Config > Connectors** — set **OAuth2 Password Grant** to "on (all users)"

These settings allow the agent to authenticate and read patient data via the FHIR API.

### Step 3: Clone & Start the AI Agent

```bash
git clone https://github.com/pakhunchan/openemr-ai-assistant.git
cd openemr-ai-assistant/ai-agent

cp .env.example .env
# Edit .env — set OPENAI_API_KEY and your OpenEMR URLs
```

Start the agent:

```bash
docker compose up -d
```

### Step 4: Set Up OAuth2 Credentials

The agent needs OAuth2 credentials to access the FHIR API. The setup script handles client registration and token generation with zero external dependencies (Python stdlib only):

```bash
python3 scripts/setup_credentials.py --base-url https://your-openemr-host
```

If your OpenEMR runs in Docker and you can access the MySQL container:

```bash
python3 scripts/setup_credentials.py \
  --base-url https://your-openemr-host \
  --docker-exec mysql \
  --compose-dir /path/to/your/docker-compose-dir
```

The script writes credentials to `.env.local`, which the agent container reads from its data volume. Copy it into the running container:

```bash
docker compose cp .env.local ai-agent:/data/.env.local
docker compose restart ai-agent
```

### Step 5: Configure the Module

In OpenEMR, go to the AI Assistant module config and set the **Agent URL** to point to the running agent:

| Deployment | Agent URL |
|-----------|-----------|
| Agent on same machine | `http://localhost:8000` |
| Agent in same Docker network | `http://ai-agent:8000` |
| Agent on remote host | `http://agent-host:8000` |
| OpenEMR in Docker, agent on host | `http://host.docker.internal:8000` |

### Step 6: Verify

```bash
# Check agent health
curl http://localhost:8000/api/health
```

Open any patient chart in OpenEMR — the **AI Assistant** tab should appear. Ask a question about the patient's medications.

## Optional: Load Demo Patients

Five test patients with realistic multi-specialty clinical scenarios:

```bash
bash ai-agent/scripts/load_all_test_patients.sh
```

| Patient | Scenario |
|---------|----------|
| Maria Test Alvarez | RA + CKD (Rheumatology + Nephrology) |
| Robert Test Abbott | Lymphoma + infections (Oncology + Infectious Disease) |
| James Test Archer | AFib + Depression (Cardiology + Psychiatry) |
| Linda Test Ashton | Diabetes + Retinopathy (Endocrinology + Ophthalmology) |
| Sofia Test Acosta | SLE + ILD (Rheumatology + Pulmonology) |

## Architecture

**Pipeline** (all nodes use `gpt-4.1-mini` by default):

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
├── ai-agent/                Python agent (FastAPI + LangGraph)
│   ├── app/                 Application code (agent, tools, verification)
│   ├── docker-compose.yml   Standalone agent compose (for Quick Start)
│   ├── scripts/             Setup scripts and test data
│   ├── evals/               Eval framework and test cases
│   └── tests/               Unit tests
├── oe-module-ai-assistant/  PHP module (UI tab injected into OpenEMR)
│   ├── public/              Frontend assets (JS, CSS, PHP pages)
│   ├── src/                 Bootstrap class
│   └── templates/           Twig templates
└── deploy/                  Full-stack deployment configs
    ├── docker-compose.yml   3-service compose (MySQL, OpenEMR, AI agent)
    ├── bootstrap_tokens.py  OAuth2 credential provisioning (Playwright)
    └── infra/               AWS CDK stacks
```

## Development Setup

For contributors or users who want to run OpenEMR locally from source.

**Prerequisites:** Docker, Python 3.13+, Node.js 18+ (for Playwright token bootstrap)

### 1. Clone with submodules

```bash
git clone --recurse-submodules https://github.com/pakhunchan/openemr-ai-assistant.git
cd openemr-ai-assistant
```

### 2. Start OpenEMR

```bash
cd openemr/docker/development-easy && docker compose up -d
```

Wait for the healthcheck to pass (~60s). App at https://localhost:9300 (login: `admin` / `pass`).

### 3. Load sample patients

```bash
cd openemr/docker/development-easy
docker compose exec openemr /root/devtools import-random-patients 100
```

### 4. Enable the AI module

1. Go to **Admin > System > Modules**
2. Find **AI Assistant** > click **Install** > click **Enable**

The module is volume-mounted into the container via docker-compose.

### 5. Configure the agent URL

In the module config, set the agent URL to `http://host.docker.internal:8000`.

### 6. Install agent dependencies

```bash
cd ai-agent
pip install -e ".[dev]"
```

### 7. Set environment variables

Create `.env.local` in the project root:

```bash
OPENAI_API_KEY=sk-...

# Optional: LangSmith tracing
LANGCHAIN_API_KEY=lsv2_...
LANGCHAIN_TRACING_V2=true
LANGCHAIN_PROJECT=OpenEMR
```

### 8. Bootstrap OAuth2 tokens

```bash
python3 deploy/bootstrap_tokens.py --compose-dir openemr/docker/development-easy
```

### 9. Run the agent

```bash
set -a && eval "$(< .env.local)" && set +a
cd ai-agent && uvicorn app.main:app --reload
```

### 10. Test it

Open any patient chart > click the **AI Assistant** tab > ask a question.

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
  "session_id": "string"
}
```
