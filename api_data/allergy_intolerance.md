# FHIR AllergyIntolerance Data

Endpoint: `GET /apis/default/fhir/AllergyIntolerance?patient={uuid}`

## Resource Schema

Each AllergyIntolerance resource contains:

| Field | Type | Description |
|-------|------|-------------|
| `id` | string | Unique resource ID (UUID) |
| `text` | Narrative | Human-readable summary (substance name in `.div`) |
| `clinicalStatus` | CodeableConcept | `active` or `inactive` |
| `verificationStatus` | CodeableConcept | `confirmed`, `unconfirmed`, etc. |
| `category` | string[] | `medication`, `food`, `environment`, `biologic` |
| `code` | CodeableConcept | Substance/allergen with optional RxNorm/SNOMED coding |
| `patient` | Reference | Patient reference (`Patient/{uuid}`) |
| `reaction` | BackboneElement[] | Reaction details including severity manifestation |

---

## Phil Belford (demo)

Patient UUID: `a1272164-a85d-4d8f-94ef-74dbd6fe5d18`

1 allergy:

| Allergen | Status | Category | Severity | Code |
|----------|--------|----------|----------|------|
| penicillin | active | medication | - | Unknown (data-absent-reason) |

<details>
<summary>Raw FHIR resource</summary>

```json
{
  "id": "a1272164-a3a0-428e-a4b8-989717fa84fc",
  "meta": {
    "versionId": "1",
    "lastUpdated": "2026-02-24T00:52:40+00:00"
  },
  "resourceType": "AllergyIntolerance",
  "text": {
    "status": "additional",
    "div": "<div xmlns='http://www.w3.org/1999/xhtml'>penicillin</div>"
  },
  "clinicalStatus": {
    "coding": [
      {
        "system": "http://terminology.hl7.org/CodeSystem/allergyintolerance-clinical",
        "code": "active",
        "display": "Active"
      }
    ]
  },
  "verificationStatus": {
    "coding": [
      {
        "system": "http://terminology.hl7.org/CodeSystem/allergyintolerance-verification",
        "code": "unconfirmed",
        "display": "Unconfirmed"
      }
    ]
  },
  "category": [
    "medication"
  ],
  "code": {
    "coding": [
      {
        "system": "http://terminology.hl7.org/CodeSystem/data-absent-reason",
        "code": "unknown",
        "display": "Unknown"
      }
    ]
  },
  "patient": {
    "reference": "Patient/a1272164-a85d-4d8f-94ef-74dbd6fe5d18"
  }
}
```

</details>

---

## Dorthea49 Cremin516 (Synthea)

Patient UUID: `a1272411-556b-45de-9dc6-2424d28e9a95`

10 allergies:

| Allergen | Status | Category | Severity | Code |
|----------|--------|----------|----------|------|
| Allergic disposition (finding) | active | medication | Severe | 609328004 |
| Latex (substance) | active | medication | Mild | 111088007 |
| Mold (organism) | active | medication | Mild | 84489001 |
| Animal dander (substance) | active | medication | Severe | 264287008 |
| Grass pollen (substance) | active | medication | Severe | 256277009 |
| Tree pollen (substance) | active | medication | Severe | 782576004 |
| Aspirin | active | medication | Severe | 1191 |
| Eggs (edible) (substance) | active | medication | Moderate | 102263004 |
| Tree nut (substance) | active | medication | Moderate | 442571000124108 |
| Peanut (substance) | active | medication | Mild | 762952008 |

<details>
<summary>Raw FHIR resource (first allergy)</summary>

```json
{
  "id": "a1272436-d05b-45a7-be0e-eb1c0518b716",
  "meta": {
    "versionId": "1",
    "lastUpdated": "2026-02-24T01:00:33+00:00"
  },
  "resourceType": "AllergyIntolerance",
  "text": {
    "status": "additional",
    "div": "<div xmlns='http://www.w3.org/1999/xhtml'>Allergic disposition (finding)</div>"
  },
  "clinicalStatus": {
    "coding": [
      {
        "system": "http://terminology.hl7.org/CodeSystem/allergyintolerance-clinical",
        "code": "active",
        "display": "Active"
      }
    ]
  },
  "verificationStatus": {
    "coding": [
      {
        "system": "http://terminology.hl7.org/CodeSystem/allergyintolerance-verification",
        "code": "unconfirmed",
        "display": "Unconfirmed"
      }
    ]
  },
  "category": [
    "medication"
  ],
  "criticality": null,
  "code": {
    "coding": [
      {
        "system": "http://www.nlm.nih.gov/research/umls/rxnorm",
        "code": "609328004",
        "display": "Allergic disposition (finding)"
      }
    ]
  },
  "patient": {
    "reference": "Patient/a1272411-556b-45de-9dc6-2424d28e9a95"
  },
  "reaction": [
    {
      "manifestation": [
        {
          "text": "Severe"
        }
      ]
    }
  ]
}
```

</details>

---

## Francis500 Huel628 (Synthea)

Patient UUID: `a127241a-4a4f-4722-aaca-5a06af329b70`

10 allergies:

| Allergen | Status | Category | Severity | Code |
|----------|--------|----------|----------|------|
| Allergic disposition (finding) | active | medication | Severe | 609328004 |
| Bee venom (substance) | active | medication | Severe | 288328004 |
| Mold (organism) | active | medication | Severe | 84489001 |
| House dust mite (organism) | active | medication | Severe | 260147004 |
| Animal dander (substance) | active | medication | Mild | 264287008 |
| Grass pollen (substance) | active | medication | Severe | 256277009 |
| Tree pollen (substance) | active | medication | Severe | 782576004 |
| Lisinopril | active | medication | Moderate | 29046 |
| Cow's milk (substance) | active | medication | Severe | 3718001 |
| Tree nut (substance) | active | medication | Moderate | 442571000124108 |

<details>
<summary>Raw FHIR resource (Lisinopril allergy)</summary>

```json
{
  "id": "a1272436-d0aa-4dff-a45e-c1b84b7ae8a2",
  "meta": {
    "versionId": "1",
    "lastUpdated": "2026-02-24T01:00:33+00:00"
  },
  "resourceType": "AllergyIntolerance",
  "text": {
    "status": "additional",
    "div": "<div xmlns='http://www.w3.org/1999/xhtml'>Lisinopril</div>"
  },
  "clinicalStatus": {
    "coding": [
      {
        "system": "http://terminology.hl7.org/CodeSystem/allergyintolerance-clinical",
        "code": "active",
        "display": "Active"
      }
    ]
  },
  "verificationStatus": {
    "coding": [
      {
        "system": "http://terminology.hl7.org/CodeSystem/allergyintolerance-verification",
        "code": "unconfirmed",
        "display": "Unconfirmed"
      }
    ]
  },
  "category": [
    "medication"
  ],
  "criticality": null,
  "code": {
    "coding": [
      {
        "system": "http://www.nlm.nih.gov/research/umls/rxnorm",
        "code": "29046",
        "display": "Lisinopril"
      }
    ]
  },
  "patient": {
    "reference": "Patient/a127241a-4a4f-4722-aaca-5a06af329b70"
  },
  "reaction": [
    {
      "manifestation": [
        {
          "text": "Moderate"
        }
      ]
    }
  ]
}
```

</details>

---

## Notes

- The demo patient (Phil Belford) has a manually-entered allergy with no coded substance (uses `data-absent-reason: unknown`)
- Synthea patients have coded allergies using SNOMED CT codes (mapped through RxNorm system in OpenEMR)
- All allergies in the dataset are `active` with `unconfirmed` verification status
- The `category` field is always `medication` even for environmental/food allergens (appears to be an OpenEMR mapping behavior)
- Severity is stored in `reaction[].manifestation[].text` as "Mild", "Moderate", or "Severe"
- Many Synthea patients have no allergies at all (e.g., Agatha2 Schulist381, Alfred550 Durgan499)
