"""Quick manual test: run get_patient_medications against live OpenEMR."""

import asyncio

from app.tools.patient_data import get_patient_medications


async def main():
    # Alfred550 Durgan499 - has medications with RxNorm codes
    patient_id = "a12723da-773a-46b5-81dd-09280dfeebb1"

    print(f"Fetching medications for patient {patient_id}...")
    meds = await get_patient_medications(patient_id)

    print(f"\nFound {len(meds)} medications:")
    for med in meds:
        print(f"  - {med['name']} (RxCUI: {med['rxcui']}, status: {med['status']})")
        if med["dosage"]:
            print(f"    Dosage: {med['dosage']}")


asyncio.run(main())
