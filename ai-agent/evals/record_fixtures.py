"""One-time script to record FHIR fixtures from a running OpenEMR instance.

Queries patient data tools for each patient and saves the parsed results
as JSON files under evals/fixtures/<patient_id>/.

Requirements:
  - Running OpenEMR Docker instance
  - Valid OAuth2 token in .env.local

Usage:
    cd ai-agent
    python3 -m evals.record_fixtures
"""

import asyncio
import json
import sys
from pathlib import Path

from app.tools.patient_data import (
    get_patient_allergies,
    get_patient_conditions,
    get_patient_medications,
)

# Patients to record fixtures for (alias → FHIR UUID)
PATIENTS = {
    "patient_A": "a1272411-556b-45de-9dc6-2424d28e9a95",  # Dorthea49 Cremin516
    "patient_B": "a127241a-4a4f-4722-aaca-5a06af329b70",  # Francis500 Huel628
}

FIXTURES_DIR = Path(__file__).parent / "fixtures"

RESOURCES = {
    "medications": get_patient_medications,
    "allergies": get_patient_allergies,
    "conditions": get_patient_conditions,
}


async def record_patient(alias: str, patient_id: str) -> None:
    """Record all FHIR resources for one patient."""
    patient_dir = FIXTURES_DIR / alias
    patient_dir.mkdir(parents=True, exist_ok=True)

    for resource_name, fetch_fn in RESOURCES.items():
        print(f"  {resource_name}...", end=" ", flush=True)
        try:
            data = await fetch_fn(patient_id)
            out_path = patient_dir / f"{resource_name}.json"
            out_path.write_text(json.dumps(data, indent=2) + "\n")
            print(f"OK ({len(data)} entries)")
        except Exception as e:
            print(f"FAILED: {e}")
            sys.exit(1)


async def main() -> None:
    print("Recording FHIR fixtures from OpenEMR...\n")
    for alias, patient_id in PATIENTS.items():
        print(f"{alias} ({patient_id}):")
        await record_patient(alias, patient_id)
        print()
    print("Done. Fixtures saved to:", FIXTURES_DIR)


if __name__ == "__main__":
    asyncio.run(main())
