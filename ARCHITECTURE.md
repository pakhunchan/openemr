# OpenEMR AI Agent — Architecture & Integration Decision

## Decision: OpenEMR Custom Module + Python Sidecar

The AI agent will be packaged as an **OpenEMR custom module** (PHP) that communicates with a **Python AI agent sidecar** (Docker). This approach:

- Requires **zero modifications** to the `./openemr` core directory
- Uses OpenEMR's official module extension system
- Survives upstream OpenEMR updates
- Follows the same pattern as existing modules (Weno, DORN, ClaimRev)
- Distributable via Composer / OpenEMR Marketplace

---

## Why Custom Module?

OpenEMR has a mature module system at `interface/modules/custom_modules/`:

- **Official extension path.** Documented, skeleton repo exists ([oe-module-custom-skeleton](https://github.com/adunsulag/oe-module-custom-skeleton)), multiple production modules as references.
- **Event-driven UI integration.** Modules inject cards, menus, and settings into OpenEMR's UI via Symfony EventDispatcher — no core file modifications.
- **Standard distribution.** Publish to Packagist as Composer package (type: `"openemr-module"`).
- **Familiar to OpenEMR admins.** Admin → Modules → Manage Modules → Register → Install → Enable.

## Why Python Sidecar?

The AI agent uses Python (LangChain, LangGraph, OpenAI SDK). Rather than rewriting in PHP:

- Python agent runs as a **Docker container alongside OpenEMR** (same as their existing MySQL container).
- PHP module communicates with Python agent via HTTP — identical to how Weno/DORN/ClaimRev modules talk to their external services.
- OpenEMR already runs in Docker. Adding one more service is natural.

---

## OpenEMR Module System (Research Findings)

### Required Module Structure

```
oe-module-{name}/
├── openemr.bootstrap.php       # Entry point — receives $classLoader + $eventDispatcher
├── ModuleManagerListener.php   # Lifecycle hooks (install, enable, disable)
├── moduleConfig.php            # Admin config UI (runs in iframe)
├── composer.json               # type: "openemr-module"
├── version.php
├── src/
│   └── Bootstrap.php           # Event subscriptions (card, menu, settings)
├── templates/                  # Twig 3.x templates
├── public/                     # Web-accessible files (JS, CSS, routes)
└── sql/                        # Database schema
```

### Key Event Hooks

| Event | Purpose |
|-------|---------|
| `MenuEvent::MENU_UPDATE` | Add navigation menu items |
| `SectionEvent::EVENT_HANDLE` | Add cards to patient summary page |
| `CardRenderEvent::EVENT_HANDLE` | Inject content into existing cards |
| `RenderEvent::EVENT_SECTION_LIST_RENDER_AFTER` | Content after card sections |
| `GlobalsInitializedEvent::EVENT_HANDLE` | Register global settings |

### Patient Summary Card System

The patient demographics page (`demographics.php`) supports custom cards via `CardInterface`:

- Cards have: title, identifier, ACL permissions, collapse state, Twig template
- Rendered in primary/secondary sections
- Our AI chat interface will be a card on this page

### Module Lifecycle

`ModuleManagerListener` handles: `install()`, `enable()`, `disable()`, `unregister()`
- Database migrations via `install_sql()` / `upgrade_sql()`
- Pre-enable validation via `preenable()`

### Reference Modules

| Module | Path | Relevance |
|--------|------|-----------|
| `oe-module-weno` | `openemr/interface/modules/custom_modules/oe-module-weno/` | Full event pattern, external service calls (424-line Bootstrap.php) |
| `oe-module-dorn` | `openemr/interface/modules/custom_modules/oe-module-dorn/` | Route pages, API integration |
| `oe-module-claimrev-connect` | `openemr/interface/modules/custom_modules/oe-module-claimrev-connect/` | External service communication |

---

## Two-Component Architecture

### Component 1: PHP Custom Module (`oe-module-ai-assistant/`)

Integrates with OpenEMR UI:
- Registers an AI Assistant **card** on the patient summary page
- Adds **menu items** for AI features
- Provides **admin configuration** (API keys, model selection, enable/disable)
- Proxies chat requests from the browser to the Python agent
- Stores conversation history in OpenEMR's database

### Component 2: Python AI Agent (`ai-agent/`)

Runs as a Docker sidecar:
- FastAPI server with `/api/chat` endpoint
- LangGraph 3-node agent (planner → executor → evaluator)
- 7 tools: patient data retrieval (FHIR), drug safety lookups (RxNorm/OpenFDA), deterministic checks
- LangSmith tracing for observability
- Communicates with OpenEMR's FHIR API for patient data

### Communication Flow

```
Browser → OpenEMR PHP (card UI) → PHP module AJAX endpoint → Python agent (Docker) → OpenEMR FHIR API
                                                                    ↓
                                                          RxNorm / OpenFDA APIs
```

---

## End-User Install Flow

1. `composer require your-org/oe-module-ai-assistant` — installs PHP module into `openemr/interface/modules/custom_modules/`
2. Add AI agent Docker service to their Compose setup (`docker pull your-org/oe-ai-agent`)
3. Admin → Modules → Register → Install → Enable → Configure (agent URL, OpenAI key)

---

## Project Restructure

| Current | New | Reason |
|---------|-----|--------|
| `frontend/` | Removed | Replaced by Twig templates in `oe-module-ai-assistant/` |
| `deploy/` | `infra/` | Clearer name, stays at root (deploys whole system) |
| `ai-agent/evals/` | `evals/` | Promoted to top level, independent of agent code |
| — | `oe-module-ai-assistant/` | New PHP module for OpenEMR integration |

### Target Development Structure

```
OpenEMR/
├── openemr/                      ← Submodule (NEVER modified)
├── oe-module-ai-assistant/       ← PHP custom module (NEW)
│   ├── openemr.bootstrap.php
│   ├── ModuleManagerListener.php
│   ├── moduleConfig.php
│   ├── composer.json             # type: "openemr-module"
│   ├── version.php
│   ├── src/
│   │   ├── Bootstrap.php         # Event subscriptions (card, menu, settings)
│   │   ├── Patient/Cards/
│   │   │   └── AiAssistantCard.php
│   │   └── Api/
│   │       └── AgentClient.php   # HTTP client to Python agent
│   ├── templates/
│   │   └── ai_chat.html.twig
│   ├── public/
│   │   ├── assets/               # chat.js, chat.css
│   │   └── api/
│   │       └── chat.php          # AJAX endpoint → proxies to Python agent
│   └── sql/
│       └── install.sql
├── ai-agent/                     ← Python agent (Docker service)
├── evals/                        ← Evaluation framework
├── infra/                        ← AWS CDK (renamed from deploy/)
└── docker-compose.yml            ← Dev compose: OpenEMR + MySQL + AI Agent
```

### Dev-Time Module Wiring

`oe-module-ai-assistant/` is mounted as a Docker volume into `openemr/interface/modules/custom_modules/`. No files copied, no symlinks — just a volume mount in `docker-compose.yml`.

### Distribution

| Component | Registry | Install command |
|-----------|----------|----------------|
| PHP module | Packagist | `composer require your-org/oe-module-ai-assistant` |
| Python agent | Docker Hub | `docker pull your-org/oe-ai-agent` |

---

## Key Resources

- [OpenEMR Creating Modules Wiki](https://www.open-emr.org/wiki/index.php/Creating_Modules)
- [Custom Module Skeleton](https://github.com/adunsulag/oe-module-custom-skeleton)
- [OpenEMR Marketplace](https://extensions.openemrmarketplace.com/)
- [OpenEMR Contribution Guidelines](https://github.com/openemr/openemr/blob/master/CONTRIBUTING.md)
- Weno Bootstrap.php: `openemr/interface/modules/custom_modules/oe-module-weno/src/Bootstrap.php`
- Card Interface: `openemr/src/Events/Patient/Summary/Card/CardInterface.php`
- Patient Summary Page: `openemr/interface/patient_file/summary/demographics.php`
