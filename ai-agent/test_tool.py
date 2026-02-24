"""Quick manual test: run all patient data tools against live OpenEMR."""

import asyncio

from app.tools.patient_data import (
    get_patient_allergies,
    get_patient_conditions,
    get_patient_medications,
)

TEST_PATIENTS = [
    ("Alfred550 Durgan499", "a12723da-773a-46b5-81dd-09280dfeebb1"),
    ("Dorthea49 Cremin516", "a1272411-556b-45de-9dc6-2424d28e9a95"),
    ("Phil Belford", "a1272164-a85d-4d8f-94ef-74dbd6fe5d18"),
]


async def main():
    for name, patient_id in TEST_PATIENTS:
        print(f"\n{'='*60}")
        print(f"Patient: {name} ({patient_id})")
        print(f"{'='*60}")

        # Medications
        print(f"\n--- Medications ---")
        meds = await get_patient_medications(patient_id)
        print(f"Found {len(meds)} medications:")
        for med in meds:
            print(f"  - {med['name']} (RxCUI: {med['rxcui']}, status: {med['status']})")
            if med["dosage"]:
                print(f"    Dosage: {med['dosage']}")

        # Allergies
        print(f"\n--- Allergies ---")
        allergies = await get_patient_allergies(patient_id)
        print(f"Found {len(allergies)} allergies:")
        for allergy in allergies:
            sev = f", severity: {allergy['severity']}" if allergy["severity"] else ""
            print(f"  - {allergy['name']} (code: {allergy['code']}, "
                  f"status: {allergy['status']}, category: {allergy['category']}{sev})")

        # Conditions
        print(f"\n--- Conditions ---")
        conditions = await get_patient_conditions(patient_id)
        print(f"Found {len(conditions)} conditions:")
        for cond in conditions:
            onset = f", onset: {cond['onset_date']}" if cond["onset_date"] else ""
            abate = f", abated: {cond['abatement_date']}" if cond["abatement_date"] else ""
            print(f"  - {cond['name']} (status: {cond['status']}{onset}{abate})")


asyncio.run(main())
