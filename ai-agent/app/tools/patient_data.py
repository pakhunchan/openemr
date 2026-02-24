"""Tools for retrieving patient data from OpenEMR FHIR API."""

import os
import re

import httpx

from app.auth import token_manager

FHIR_BASE = os.environ.get(
    "OPENEMR_FHIR_URL", "https://localhost:9300/apis/default/fhir"
)


async def get_patient_medications(patient_id: str) -> list[dict]:
    """Retrieve patient's medications from OpenEMR FHIR API.

    Returns a list of dicts with keys: rxcui, name, status, dosage.
    """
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

    return medications


def _strip_html(html: str) -> str:
    """Strip HTML tags and return plain text."""
    return re.sub(r"<[^>]+>", "", html).strip()


async def get_patient_allergies(patient_id: str) -> list[dict]:
    """Retrieve patient's allergies from OpenEMR FHIR API.

    Returns a list of dicts with keys: name, category, status, severity, code.
    """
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
