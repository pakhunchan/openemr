"""Tools for retrieving patient data from OpenEMR FHIR API."""

import asyncio
import os
import re

import httpx
from langsmith import traceable

from app.auth import token_manager

# TEMPORARY: Mock data for production MVP. Remove once AI agent
# is integrated into OpenEMR UI (users auth via their own tokens).
from app.tools.mock_data import MOCK_PATIENTS
_USE_MOCK = os.environ.get("USE_MOCK_DATA", "").lower() in ("true", "1", "yes")
_MOCK_DEFAULT_ID = next(iter(MOCK_PATIENTS))

FHIR_BASE = os.environ.get(
    "OPENEMR_FHIR_URL", "https://localhost:9300/apis/default/fhir"
)

RXNORM_BASE = "https://rxnav.nlm.nih.gov/REST"


@traceable(run_type="tool", name="resolve_rxcui")
async def _resolve_rxcui(name: str, client: httpx.AsyncClient) -> str:
    """Resolve a medication name to an RxCUI via the RxNorm API.

    Tries exact match first, then approximate match as fallback.
    Returns empty string on any failure — never raises.
    """
    try:
        # Phase 1: exact match
        resp = await client.get(
            f"{RXNORM_BASE}/rxcui.json",
            params={"name": name},
        )
        resp.raise_for_status()
        ids = resp.json().get("idGroup", {}).get("rxnormId", [])
        if ids:
            return ids[0]

        # Phase 2: approximate match
        resp = await client.get(
            f"{RXNORM_BASE}/approximateTerm.json",
            params={"term": name, "maxEntries": 1},
        )
        resp.raise_for_status()
        candidates = resp.json().get("approximateGroup", {}).get("candidate", [])
        if candidates:
            return candidates[0].get("rxcui", "")
    except Exception:
        pass
    return ""


async def get_patient_medications(patient_id: str) -> list[dict]:
    """Retrieve patient's medications from OpenEMR FHIR API.

    Returns a list of dicts with keys: rxcui, name, status, dosage.
    """
    # TEMPORARY: Return mock data in prod until OpenEMR UI integration
    if _USE_MOCK:
        pid = patient_id if patient_id in MOCK_PATIENTS else _MOCK_DEFAULT_ID
        return MOCK_PATIENTS[pid]["medications"]

    headers = await token_manager.get_headers()

    async with httpx.AsyncClient(verify=False) as client:
        resp = await client.get(
            f"{FHIR_BASE}/MedicationRequest",
            params={"patient": patient_id},
            headers=headers,
        )
        resp.raise_for_status()
        bundle = resp.json()

    medications: list[dict] = []
    seen_rxcuis: set[str] = set()

    for entry in bundle.get("entry", []):
        resource = entry.get("resource", {})
        med_concept = resource.get("medicationCodeableConcept", {})

        # Extract RxCUI and name from coding
        rxcui = ""
        name = med_concept.get("text", "")
        for coding in med_concept.get("coding", []):
            system = coding.get("system", "")
            if "rxnorm" in system.lower():
                rxcui = coding.get("code", "")
                name = coding.get("display", "") or name
                break

        # Skip entries with no name at all
        if not name:
            continue

        # Deduplicate: prefer coded entries (which come first), skip text-only dupes
        if rxcui:
            if rxcui in seen_rxcuis:
                continue
            seen_rxcuis.add(rxcui)
        elif name in {m["name"] for m in medications}:
            continue

        # Extract dosage
        dosage = ""
        dosage_instructions = resource.get("dosageInstruction", [])
        if dosage_instructions and isinstance(dosage_instructions[0], dict):
            dosage = dosage_instructions[0].get("text", "")

        medications.append({
            "rxcui": rxcui,
            "name": name,
            "status": resource.get("status", ""),
            "dosage": dosage,
        })

    # Resolve RxCUI for free-text medications via RxNorm API
    meds_needing_rxcui = [m for m in medications if not m["rxcui"] and m["name"]]
    if meds_needing_rxcui:
        async with httpx.AsyncClient() as rxnorm_client:
            results = await asyncio.gather(
                *[_resolve_rxcui(m["name"], rxnorm_client) for m in meds_needing_rxcui],
            )
            for med, rxcui in zip(meds_needing_rxcui, results):
                med["rxcui"] = rxcui

    return medications


def _strip_html(html: str) -> str:
    """Strip HTML tags and return plain text."""
    return re.sub(r"<[^>]+>", "", html).strip()


async def get_patient_allergies(patient_id: str) -> list[dict]:
    """Retrieve patient's allergies from OpenEMR FHIR API.

    Returns a list of dicts with keys: name, category, status, severity, code.
    """
    # TEMPORARY: Return mock data in prod until OpenEMR UI integration
    if _USE_MOCK:
        pid = patient_id if patient_id in MOCK_PATIENTS else _MOCK_DEFAULT_ID
        return MOCK_PATIENTS[pid]["allergies"]

    headers = await token_manager.get_headers()

    async with httpx.AsyncClient(verify=False) as client:
        resp = await client.get(
            f"{FHIR_BASE}/AllergyIntolerance",
            params={"patient": patient_id},
            headers=headers,
        )
        resp.raise_for_status()
        bundle = resp.json()

    allergies: list[dict] = []

    for entry in bundle.get("entry", []):
        resource = entry.get("resource", {})
        code_concept = resource.get("code", {})

        # Extract name: prefer coding[].display, fall back to text.div
        name = ""
        code = ""
        for coding in code_concept.get("coding", []):
            system = coding.get("system", "")
            if "data-absent-reason" in system:
                continue
            name = coding.get("display", "")
            code = coding.get("code", "")
            break

        if not name:
            text_div = resource.get("text", {}).get("div", "")
            if text_div:
                name = _strip_html(text_div)

        if not name:
            continue

        # Extract category
        categories = resource.get("category", [])
        category = categories[0] if categories else ""

        # Extract clinical status
        status_coding = resource.get("clinicalStatus", {}).get("coding", [])
        status = status_coding[0].get("code", "") if status_coding else ""

        # Extract severity from reaction[0].manifestation[0].text
        severity = ""
        reactions = resource.get("reaction", [])
        if reactions and isinstance(reactions[0], dict):
            manifestations = reactions[0].get("manifestation", [])
            if manifestations and isinstance(manifestations[0], dict):
                severity = manifestations[0].get("text", "")

        allergies.append({
            "name": name,
            "category": category,
            "status": status,
            "severity": severity,
            "code": code,
        })

    return allergies


async def get_patient_conditions(patient_id: str) -> list[dict]:
    """Retrieve patient's conditions from OpenEMR FHIR API.

    Returns a list of dicts with keys: name, status, onset_date, abatement_date.
    """
    # TEMPORARY: Return mock data in prod until OpenEMR UI integration
    if _USE_MOCK:
        pid = patient_id if patient_id in MOCK_PATIENTS else _MOCK_DEFAULT_ID
        return MOCK_PATIENTS[pid]["conditions"]

    headers = await token_manager.get_headers()

    async with httpx.AsyncClient(verify=False) as client:
        resp = await client.get(
            f"{FHIR_BASE}/Condition",
            params={"patient": patient_id},
            headers=headers,
        )
        resp.raise_for_status()
        bundle = resp.json()

    conditions: list[dict] = []

    for entry in bundle.get("entry", []):
        resource = entry.get("resource", {})

        name = resource.get("code", {}).get("text", "")
        if not name:
            continue

        status_coding = resource.get("clinicalStatus", {}).get("coding", [])
        status = status_coding[0].get("code", "") if status_coding else ""

        conditions.append({
            "name": name,
            "status": status,
            "onset_date": resource.get("onsetDateTime", ""),
            "abatement_date": resource.get("abatementDateTime", ""),
        })

    return conditions
