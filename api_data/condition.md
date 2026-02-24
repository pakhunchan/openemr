# FHIR Condition Data

Endpoint: `GET /apis/default/fhir/Condition?patient={uuid}`

## Resource Schema

Each Condition resource contains:

| Field | Type | Description |
|-------|------|-------------|
| `id` | string | Unique resource ID (UUID) |
| `clinicalStatus` | CodeableConcept | `active` or `inactive` |
| `verificationStatus` | CodeableConcept | `confirmed`, `unconfirmed`, etc. |
| `category` | CodeableConcept[] | Usually `problem-list-item` |
| `code` | CodeableConcept | Condition name (`.text`) and optional SNOMED coding |
| `subject` | Reference | Patient reference (`Patient/{uuid}`) |
| `onsetDateTime` | datetime | When the condition started |
| `abatementDateTime` | datetime | When the condition resolved (if inactive) |

---

## Phil Belford (demo)

Patient UUID: `a1272164-a85d-4d8f-94ef-74dbd6fe5d18`

2 condition(s):

| Condition | Status | Onset | Abatement |
|-----------|--------|-------|-----------|
| HTN | active |  |  |
| Chronic Renal Insuficiency | active |  |  |

<details>
<summary>Raw FHIR resource (first condition)</summary>

```json
{
  "id": "a1272164-a39a-4cf5-8475-32146f503d2d",
  "meta": {
    "versionId": "1",
    "lastUpdated": "2026-02-24T00:52:40+00:00",
    "profile": [
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition",
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition|3.1.1",
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns",
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns|3.1.1",
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns|6.1.0",
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns|7.0.0",
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns|8.0.0"
    ]
  },
  "resourceType": "Condition",
  "clinicalStatus": {
    "coding": [
      {
        "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
        "code": "active",
        "display": "Active"
      }
    ]
  },
  "verificationStatus": {
    "coding": [
      {
        "system": "http://terminology.hl7.org/CodeSystem/condition-ver-status",
        "code": "unconfirmed",
        "display": "Unconfirmed"
      }
    ]
  },
  "category": [
    {
      "coding": [
        {
          "system": "http://terminology.hl7.org/CodeSystem/condition-category",
          "code": "problem-list-item",
          "display": "Problem List Item"
        }
      ],
      "text": "Problem List Item"
    }
  ],
  "code": {
    "text": "HTN"
  },
  "subject": {
    "reference": "Patient/a1272164-a85d-4d8f-94ef-74dbd6fe5d18"
  }
}
```

</details>

---

## Agatha2 Schulist381 (Synthea)

Patient UUID: `a12723d9-c260-4fb7-a1b5-85313f180455`

10 condition(s):

| Condition | Status | Onset | Abatement |
|-----------|--------|-------|-----------|
| Medication review due (situation) | inactive | 2021-10-01 | 2021-10-01 |
| Medication review due (situation) | inactive | 2021-11-05 | 2022-01-07 |
| Medication review due (situation) | inactive | 2022-03-11 | 2022-09-09 |
| Medication review due (situation) | inactive | 2022-12-09 | 2022-12-09 |
| Medication review due (situation) | inactive | 2023-03-10 | 2023-03-10 |
| Medication review due (situation) | inactive | 2023-09-08 | 2023-09-08 |
| Medication review due (situation) | inactive | 2024-03-08 | 2024-09-06 |
| Acute viral pharyngitis (disorder) | inactive | 2025-01-15 | 2025-01-28 |
| Medication review due (situation) | inactive | 2025-03-07 | 2025-09-05 |
| Otitis media (disorder) | inactive | 2025-04-13 | 2025-09-05 |

<details>
<summary>Raw FHIR resource (first condition)</summary>

```json
{
  "id": "a1272436-ca0c-4261-ac7c-72e48fc5cfb1",
  "meta": {
    "versionId": "1",
    "lastUpdated": "2026-02-24T01:00:33+00:00",
    "profile": [
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition",
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition|3.1.1",
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns",
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns|3.1.1",
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns|6.1.0",
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns|7.0.0",
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns|8.0.0"
    ]
  },
  "resourceType": "Condition",
  "clinicalStatus": {
    "coding": [
      {
        "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
        "code": "inactive",
        "display": "Inactive"
      }
    ]
  },
  "verificationStatus": {
    "coding": [
      {
        "system": "http://terminology.hl7.org/CodeSystem/condition-ver-status",
        "code": "unconfirmed",
        "display": "Unconfirmed"
      }
    ]
  },
  "category": [
    {
      "coding": [
        {
          "system": "http://terminology.hl7.org/CodeSystem/condition-category",
          "code": "problem-list-item",
          "display": "Problem List Item"
        }
      ],
      "text": "Problem List Item"
    }
  ],
  "code": {
    "text": "Medication review due (situation)"
  },
  "subject": {
    "reference": "Patient/a12723d9-c260-4fb7-a1b5-85313f180455"
  },
  "onsetDateTime": "2021-10-01T00:24:44+00:00",
  "abatementDateTime": "2021-10-01T00:24:44+00:00",
  "recordedDate": "2021-10-01T00:24:44+00:00"
}
```

</details>

---

## Alfred550 Durgan499 (Synthea)

Patient UUID: `a12723da-773a-46b5-81dd-09280dfeebb1`

41 condition(s):

| Condition | Status | Onset | Abatement |
|-----------|--------|-------|-----------|
| Educated to high school level (finding) | active | 2001-11-16 |  |
| Social isolation (finding) | inactive | 2002-11-22 | 2020-01-03 |
| Medication review due (situation) | inactive | 2008-11-28 | 2016-12-16 |
| Limited social contact (finding) | inactive | 2008-11-28 | 2017-12-22 |
| Prediabetes (finding) | active | 2014-09-05 |  |
| Body mass index 30+ - obesity (finding) | active | 2014-09-05 |  |
| Essential hypertension (disorder) | active | 2014-12-05 |  |
| Metabolic syndrome X (disorder) | active | 2014-12-05 |  |
| Anemia (disorder) | active | 2014-12-05 |  |
| Full-time employment (finding) | inactive | 2014-12-05 | 2017-12-22 |
| Stress (finding) | inactive | 2015-12-11 | 2016-12-16 |
| Medication review due (situation) | inactive | 2017-12-22 | 2020-01-03 |
| Not in labor force (finding) | inactive | 2017-12-22 | 2018-12-28 |
| Stress (finding) | inactive | 2017-12-22 | 2022-01-14 |
| Part-time employment (finding) | inactive | 2018-12-28 | 2020-01-03 |
| Full-time employment (finding) | inactive | 2020-01-03 | 2023-01-20 |
| Acute bacterial sinusitis (disorder) | inactive | 2020-04-21 | 2020-06-11 |
| Chronic sinusitis (disorder) | active | 2020-05-07 |  |
| Suspected disease caused by Severe acute respiratory coronavirus 2 (situation) | inactive | 2021-01-02 | 2021-01-15 |
| Medication review due (situation) | inactive | 2021-01-08 | 2022-01-14 |
| Victim of intimate partner abuse (finding) | inactive | 2021-01-08 | 2023-01-20 |
| Gingivitis (disorder) | inactive | 2021-01-08 | 2021-01-29 |
| Cough (finding) | inactive | 2021-01-15 | 2021-01-26 |
| Fatigue (finding) | inactive | 2021-01-15 | 2021-01-26 |
| Fever (finding) | inactive | 2021-01-15 | 2021-01-26 |
| Disease caused by severe acute respiratory syndrome coronavirus 2 (disorder) | inactive | 2021-01-15 | 2021-01-26 |
| Pneumonia (disorder) | inactive | 2021-01-15 | 2021-01-26 |
| Hypoxemia (disorder) | inactive | 2021-01-15 | 2021-01-26 |
| Respiratory distress (finding) | inactive | 2021-01-15 | 2021-01-26 |
| Acute respiratory failure (disorder) | inactive | 2021-01-15 | 2021-01-26 |
| Medication review due (situation) | inactive | 2023-01-20 | 2023-01-20 |
| Part-time employment (finding) | inactive | 2023-01-20 | 2024-01-26 |
| Stress (finding) | active | 2023-01-20 |  |
| Otitis media (disorder) | inactive | 2023-08-15 | 2024-01-26 |
| Medication review due (situation) | inactive | 2024-01-26 | 2024-01-26 |
| Full-time employment (finding) | inactive | 2024-01-26 | 2025-01-31 |
| Acute bacterial sinusitis (disorder) | inactive | 2024-06-28 | 2024-11-01 |
| Medication review due (situation) | active | 2025-01-31 |  |
| Part-time employment (finding) | inactive | 2025-01-31 | 2026-02-06 |
| Full-time employment (finding) | active | 2026-02-06 |  |
| Social isolation (finding) | active | 2026-02-06 |  |

<details>
<summary>Raw FHIR resource (first condition)</summary>

```json
{
  "id": "a1272436-ca2a-42a3-a93e-04c807483c26",
  "meta": {
    "versionId": "1",
    "lastUpdated": "2026-02-24T01:00:33+00:00",
    "profile": [
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition",
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition|3.1.1",
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns",
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns|3.1.1",
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns|6.1.0",
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns|7.0.0",
      "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns|8.0.0"
    ]
  },
  "resourceType": "Condition",
  "clinicalStatus": {
    "coding": [
      {
        "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
        "code": "active",
        "display": "Active"
      }
    ]
  },
  "verificationStatus": {
    "coding": [
      {
        "system": "http://terminology.hl7.org/CodeSystem/condition-ver-status",
        "code": "unconfirmed",
        "display": "Unconfirmed"
      }
    ]
  },
  "category": [
    {
      "coding": [
        {
          "system": "http://terminology.hl7.org/CodeSystem/condition-category",
          "code": "problem-list-item",
          "display": "Problem List Item"
        }
      ],
      "text": "Problem List Item"
    }
  ],
  "code": {
    "text": "Educated to high school level (finding)"
  },
  "subject": {
    "reference": "Patient/a12723da-773a-46b5-81dd-09280dfeebb1"
  },
  "onsetDateTime": "2001-11-16T16:18:56+00:00",
  "recordedDate": "2001-11-16T16:18:56+00:00"
}
```

</details>

---
