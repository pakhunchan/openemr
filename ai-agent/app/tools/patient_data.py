"""Tools for retrieving patient data from OpenEMR FHIR API."""

import os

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
