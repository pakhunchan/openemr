#!/usr/bin/env python3
"""Seed OpenEMR with test patients and clinical data via the FHIR API."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

import httpx

# ---------------------------------------------------------------------------
# Env-file loader (same approach as ai-agent/app/auth.py)
# ---------------------------------------------------------------------------


def _load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            env[key] = value
    return env


# ---------------------------------------------------------------------------
# FHIR helpers
# ---------------------------------------------------------------------------

FHIR_PATH = "/apis/default/fhir"


def _fhir_url(base_url: str, resource_type: str) -> str:
    return f"{base_url}{FHIR_PATH}/{resource_type}"


def _extract_patient_id(response: httpx.Response) -> str | None:
    """Extract the patient UUID from a POST Patient response.

    OpenEMR returns ``{"pid": 1, "uuid": "..."}`` for Patient creation.
    Also checks the Location header and standard FHIR ``id`` field as fallbacks.
    """
    try:
        body = response.json()
        # OpenEMR-specific: returns {"pid": ..., "uuid": "..."}
        if body.get("uuid"):
            return body["uuid"]
        if body.get("id"):
            return body["id"]
    except Exception:
        pass

    # Fallback: Location header (e.g. <base>/fhir/Patient/<uuid>)
    location = response.headers.get("Location", "")
    if location:
        return location.rstrip("/").split("/")[-1]

    return None


# ---------------------------------------------------------------------------
# Resource builders
# ---------------------------------------------------------------------------


def _condition(
    patient_id: str,
    text: str,
    onset: str | None = None,
) -> dict:
    resource: dict = {
        "resourceType": "Condition",
        "clinicalStatus": {
            "coding": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                    "code": "active",
                }
            ]
        },
        "verificationStatus": {
            "coding": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/condition-ver-status",
                    "code": "confirmed",
                }
            ]
        },
        "category": [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/condition-category",
                        "code": "problem-list-item",
                    }
                ]
            }
        ],
        "code": {"text": text},
        "subject": {"reference": f"Patient/{patient_id}"},
    }
    if onset:
        resource["onsetDateTime"] = onset
    return resource


def _allergy(
    patient_id: str,
    code: str,
    display: str,
    system: str = "http://www.nlm.nih.gov/research/umls/rxnorm",
    category: str = "medication",
    severity: str | None = None,
) -> dict:
    resource: dict = {
        "resourceType": "AllergyIntolerance",
        "clinicalStatus": {
            "coding": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/allergyintolerance-clinical",
                    "code": "active",
                }
            ]
        },
        "verificationStatus": {
            "coding": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/allergyintolerance-verification",
                    "code": "confirmed",
                }
            ]
        },
        "category": [category],
        "code": {
            "coding": [{"system": system, "code": code, "display": display}]
        },
        "patient": {"reference": f"Patient/{patient_id}"},
    }
    if severity:
        resource["reaction"] = [{"manifestation": [{"text": severity}]}]
    return resource


def _med_request(
    patient_id: str,
    rxnorm_code: str,
    display: str,
    dosage_text: str,
) -> dict:
    return {
        "resourceType": "MedicationRequest",
        "status": "active",
        "intent": "order",
        "medicationCodeableConcept": {
            "coding": [
                {
                    "system": "http://www.nlm.nih.gov/research/umls/rxnorm",
                    "code": rxnorm_code,
                    "display": display,
                }
            ]
        },
        "subject": {"reference": f"Patient/{patient_id}"},
        "dosageInstruction": [{"text": dosage_text}],
    }


# ---------------------------------------------------------------------------
# Test-data definitions
# ---------------------------------------------------------------------------

PATIENTS: list[dict] = [
    {
        "patient": {
            "resourceType": "Patient",
            "name": [{"use": "official", "family": "Belford", "given": ["Phil"]}],
            "gender": "male",
            "birthDate": "1960-03-15",
        },
        "label": "Phil Belford",
        "conditions": [
            {"text": "Hypertension"},
            {"text": "Chronic Renal Insufficiency"},
        ],
        "allergies": [
            {"code": "7980", "display": "Penicillin"},
        ],
        "medications": [
            {
                "rxnorm_code": "314076",
                "display": "lisinopril 10 MG Oral Tablet",
                "dosage_text": "10mg daily",
            },
            {
                "rxnorm_code": "861007",
                "display": "metFORMIN hydrochloride 500 MG Oral Tablet",
                "dosage_text": "500mg twice daily",
            },
        ],
    },
    {
        "patient": {
            "resourceType": "Patient",
            "name": [{"use": "official", "family": "Durgan499", "given": ["Alfred550"]}],
            "gender": "male",
            "birthDate": "1983-11-16",
        },
        "label": "Alfred550 Durgan499",
        "conditions": [
            {"text": "Essential hypertension", "onset": "2014-12-05T00:00:00+00:00"},
            {"text": "Prediabetes", "onset": "2014-09-05T00:00:00+00:00"},
            {
                "text": "Body mass index 30+ - obesity",
                "onset": "2014-09-05T00:00:00+00:00",
            },
        ],
        "allergies": [],
        "medications": [
            {
                "rxnorm_code": "310798",
                "display": "hydrochlorothiazide 25 MG Oral Tablet",
                "dosage_text": "25mg daily",
            },
            {
                "rxnorm_code": "308135",
                "display": "amLODIPine 5 MG Oral Tablet",
                "dosage_text": "5mg daily",
            },
        ],
    },
    {
        "patient": {
            "resourceType": "Patient",
            "name": [{"use": "official", "family": "Cremin516", "given": ["Dorthea49"]}],
            "gender": "female",
            "birthDate": "1950-07-22",
        },
        "label": "Dorthea49 Cremin516",
        "conditions": [],
        "allergies": [
            {
                "code": "1191",
                "display": "Aspirin",
                "severity": "Severe",
            },
            {
                "code": "762952008",
                "display": "Peanut",
                "system": "http://snomed.info/sct",
                "severity": "Mild",
            },
        ],
        "medications": [
            {
                "rxnorm_code": "855332",
                "display": "warfarin sodium 5 MG Oral Tablet",
                "dosage_text": "5mg daily",
            },
            {
                "rxnorm_code": "312961",
                "display": "simvastatin 20 MG Oral Tablet",
                "dosage_text": "20mg daily",
            },
        ],
    },
]


# ---------------------------------------------------------------------------
# POST helper
# ---------------------------------------------------------------------------


async def _post_resource(
    client: httpx.AsyncClient,
    base_url: str,
    resource_type: str,
    body: dict,
    label: str,
    headers: dict[str, str],
) -> httpx.Response | None:
    """POST a single FHIR resource, printing progress. Returns the response or
    None on failure."""
    url = _fhir_url(base_url, resource_type)
    try:
        resp = await client.post(url, json=body, headers=headers)
        if resp.status_code in (200, 201):
            print(f"  [OK]   {label}")
            return resp
        else:
            print(f"  [FAIL] {label} -- HTTP {resp.status_code}: {resp.text[:300]}")
            return None
    except Exception as exc:
        print(f"  [ERR]  {label} -- {exc}")
        return None


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


async def _load_data(base_url: str, access_token: str) -> None:
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/fhir+json",
    }

    created: list[dict[str, str]] = []  # {"label": ..., "uuid": ...}
    errors: list[str] = []

    async with httpx.AsyncClient(verify=False) as client:
        for pdef in PATIENTS:
            label: str = pdef["label"]
            print(f"\n--- Creating patient: {label} ---")

            # 1. Create Patient
            resp = await _post_resource(
                client, base_url, "Patient", pdef["patient"], f"Patient ({label})", headers
            )
            if resp is None:
                errors.append(f"Patient creation failed for {label}")
                continue

            patient_id = _extract_patient_id(resp)
            if not patient_id:
                errors.append(f"Could not extract patient ID for {label}")
                continue

            created.append({"label": label, "uuid": patient_id})
            print(f"  -> Patient UUID: {patient_id}")

            # 2. Conditions
            for cdef in pdef.get("conditions", []):
                body = _condition(
                    patient_id,
                    text=cdef["text"],
                    onset=cdef.get("onset"),
                )
                result = await _post_resource(
                    client,
                    base_url,
                    "Condition",
                    body,
                    f"Condition: {cdef['text']}",
                    headers,
                )
                if result is None:
                    errors.append(f"Condition '{cdef['text']}' for {label}")

            # 3. Allergies
            for adef in pdef.get("allergies", []):
                body = _allergy(
                    patient_id,
                    code=adef["code"],
                    display=adef["display"],
                    system=adef.get("system", "http://www.nlm.nih.gov/research/umls/rxnorm"),
                    severity=adef.get("severity"),
                )
                result = await _post_resource(
                    client,
                    base_url,
                    "AllergyIntolerance",
                    body,
                    f"Allergy: {adef['display']}",
                    headers,
                )
                if result is None:
                    errors.append(f"Allergy '{adef['display']}' for {label}")

            # 4. Medications
            for mdef in pdef.get("medications", []):
                body = _med_request(
                    patient_id,
                    rxnorm_code=mdef["rxnorm_code"],
                    display=mdef["display"],
                    dosage_text=mdef["dosage_text"],
                )
                result = await _post_resource(
                    client,
                    base_url,
                    "MedicationRequest",
                    body,
                    f"MedicationRequest: {mdef['display']}",
                    headers,
                )
                if result is None:
                    errors.append(f"MedicationRequest '{mdef['display']}' for {label}")

    # Summary
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    if created:
        print(f"\nCreated {len(created)} patient(s):")
        for entry in created:
            print(f"  {entry['label']:30s}  UUID: {entry['uuid']}")
    else:
        print("\nNo patients were created.")

    if errors:
        print(f"\n{len(errors)} error(s):")
        for err in errors:
            print(f"  - {err}")
    else:
        print("\nAll resources created successfully.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed OpenEMR with test patients and clinical data via FHIR."
    )
    parser.add_argument(
        "--base-url",
        default="https://localhost:9300",
        help="OpenEMR base URL (default: https://localhost:9300)",
    )
    parser.add_argument(
        "--env-file",
        default=".env.local",
        help="Path to env file containing OPENEMR_ACCESS_TOKEN (default: .env.local)",
    )
    args = parser.parse_args()

    env_path = Path(args.env_file)
    if not env_path.exists():
        print(f"Error: env file not found: {env_path}", file=sys.stderr)
        sys.exit(1)

    env = _load_env(env_path)
    access_token = env.get("OPENEMR_ACCESS_TOKEN", "")
    if not access_token:
        print(
            "Error: OPENEMR_ACCESS_TOKEN not found in env file.",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"Base URL:  {args.base_url}")
    print(f"Env file:  {env_path}")
    print("Loading test data...")

    asyncio.run(_load_data(args.base_url, access_token))


if __name__ == "__main__":
    main()
