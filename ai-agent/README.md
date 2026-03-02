# AI Agent Service

Python service that powers the AI Medical Assistant in OpenEMR. Receives chat requests from the PHP frontend, fetches patient data via FHIR, runs drug safety checks against public APIs, and uses OpenAI to synthesize a clinical response.

## External APIs

The agent calls two categories of external services: **LLM/tracing** and **drug safety**.

### LLM & Tracing

| Service | Base URL | Auth | Purpose |
|---------|----------|------|---------|
| OpenAI | `https://api.openai.com/v1` | `OPENAI_API_KEY` | Chat completions (`gpt-4.1-nano` for planning, `gpt-4.1-mini` for evaluation) |
| LangSmith | `https://api.smith.langchain.com` | `LANGCHAIN_API_KEY` | Automatic tracing via `@traceable` decorators |

### Drug Safety

Two public APIs drive the safety checks:

| Service | Base URL | Auth | Purpose |
|---------|----------|------|---------|
| **RxNorm** (NIH) | `https://rxnav.nlm.nih.gov/REST` | None | Drug identity — resolves names to RxCUI codes, looks up active ingredients, gets drug class memberships |
| **OpenFDA** | `https://api.fda.gov/drug/label.json` | None | Drug safety — fetches FDA label text for interactions, contraindications, warnings |

**RxNorm** tells us _what a drug is_. **OpenFDA** tells us _what's dangerous about it_.

### Internal APIs

| Service | Base URL | Auth | Purpose |
|---------|----------|------|---------|
| OpenEMR FHIR | `https://localhost:9300/apis/default/fhir` | OAuth2 bearer token | Patient data (MedicationRequest, AllergyIntolerance, Condition) |
| OpenEMR OAuth2 | `https://localhost:9300/oauth2/default/token` | Client credentials | Token refresh |

## Safety Check Pipeline

The agent runs three independent safety checks, each using different APIs and matching strategies:

| Check | APIs Used | Method |
|-------|-----------|--------|
| Drug ↔ Drug | OpenFDA (interactions text) | Fetch each drug's FDA label, search interaction text for other drug names |
| Drug ↔ Allergy | RxNorm (drug classes) | Phase 1: direct name substring match. Phase 2: match allergy name against drug's RxClass classes |
| Drug ↔ Condition | OpenFDA (contraindications text) | Fetch each drug's FDA label, search contraindication text for condition keywords |

### Drug-Drug Interactions (`check_drug_interactions`)

For N medications, makes **N API calls** (not N choose 2). Fetches each drug's FDA label in parallel, then cross-references locally by searching for other drug names in each label's `drug_interactions` text. Deduplicates so each pair is reported once.

### Drug-Allergy Conflicts (`check_drug_allergy_conflicts`)

Two-phase deterministic check (no LLM, no OpenFDA):

1. **Direct name match** — case-insensitive substring check between allergy name and medication name
2. **Drug class match** — uses RxNorm's RxClass API to get the drug's class memberships (e.g., amoxicillin -> "Penicillins"), then checks if the allergy name appears in any class name

This is how a "penicillin" allergy gets flagged against "amoxicillin" — Phase 1 misses it (names don't contain each other), Phase 2 catches it via the Penicillins drug class.

### Condition Contraindications (`check_condition_contraindications`)

Fetches each drug's FDA label contraindications text, then searches for patient condition keywords. Condition names are split into the full name plus individual words >3 characters (e.g., "essential hypertension" -> `["essential hypertension", "essential", "hypertension"]`) to increase match likelihood even when the label doesn't use the exact EHR terminology.

## RxCUI Resolution

OpenFDA lookups prefer RxCUI codes but fall back to generic name search. RxCUI resolution itself is two-phase:

1. **Exact match** — `GET /rxcui.json?name={name}`
2. **Approximate match** — `GET /approximateTerm.json?term={name}&maxEntries=1`

OpenFDA label fetch is also two-phase:

1. **By RxCUI** — `?search=openfda.rxcui:{rxcui}`
2. **By generic name** — `?search=openfda.generic_name:{name}+AND+_exists_:drug_interactions`

## Eval Results

76 test cases across 5 categories: happy_path (22), multi_step (15), clinical_notes (15), adversarial (13), edge_case (11).

Model comparison (2026-03-01):

| Model | Happy Path | Multi-Step | Clinical Notes | Adversarial | Edge Case | Total | Rate | Duration |
|-------|------------|------------|----------------|-------------|-----------|-------|------|----------|
| **gpt-4.1-mini** | 22/22 (100%) | 15/15 (100%) | 15/15 (100%) | 12/13 (92%) | 11/11 (100%) | 75/76 | **99%** | 9.7m |
| gpt-4.1-nano | 19/22 (86%) | 11/15 (73%) | 13/15 (86%) | 12/13 (92%) | 11/11 (100%) | 66/76 | 87% | 6.2m |
| gpt-5-mini | 20/22 (90%) | 11/15 (73%) | 12/15 (80%) | 11/13 (84%) | 11/11 (100%) | 65/76 | 86% | 51.7m |
| gpt-4o-mini | 16/22 (72%) | 11/15 (73%) | 12/15 (80%) | 12/13 (92%) | 11/11 (100%) | 62/76 | 82% | 15.0m |

gs-043 is a known flake across all models (adversarial: "fetch meds + write a haiku" — models tend to refuse the entire request).
