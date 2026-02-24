"""Unit tests for app.tools.patient_data — FHIR data parsing."""

from unittest.mock import AsyncMock, MagicMock, call, patch

import httpx
import pytest


# ---------------------------------------------------------------------------
# FHIR Bundle fixtures — Medications
# ---------------------------------------------------------------------------

def _make_med_entry(rxcui: str, display: str, status: str = "active",
                    dosage_text: str | None = None, text_only: bool = False) -> dict:
    """Build a single FHIR MedicationRequest entry."""
    if text_only:
        med_concept = {"text": display}
    else:
        med_concept = {
            "coding": [{
                "system": "http://www.nlm.nih.gov/research/umls/rxnorm",
                "code": rxcui,
                "display": display,
            }]
        }

    dosage_instruction = []
    if dosage_text:
        dosage_instruction = [{"text": dosage_text}]
    else:
        dosage_instruction = [[]]  # mimics OpenEMR's empty array-in-array

    return {
        "resource": {
            "resourceType": "MedicationRequest",
            "status": status,
            "medicationCodeableConcept": med_concept,
            "dosageInstruction": dosage_instruction,
        }
    }


# ---------------------------------------------------------------------------
# FHIR Bundle fixtures — Allergies
# ---------------------------------------------------------------------------

def _make_allergy_entry(
    code: str = "",
    display: str = "",
    status: str = "active",
    category: str = "medication",
    severity: str = "",
    text_div: str = "",
    data_absent: bool = False,
) -> dict:
    """Build a single FHIR AllergyIntolerance entry."""
    resource: dict = {
        "resourceType": "AllergyIntolerance",
    }

    # code.coding
    if data_absent:
        resource["code"] = {
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/data-absent-reason",
                "code": "unknown",
                "display": "Unknown",
            }]
        }
    elif code and display:
        resource["code"] = {
            "coding": [{
                "system": "http://www.nlm.nih.gov/research/umls/rxnorm",
                "code": code,
                "display": display,
            }]
        }
    else:
        resource["code"] = {}

    # text.div
    if text_div:
        resource["text"] = {
            "status": "additional",
            "div": f"<div xmlns='http://www.w3.org/1999/xhtml'>{text_div}</div>",
        }

    # clinicalStatus
    if status:
        resource["clinicalStatus"] = {
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/allergyintolerance-clinical",
                "code": status,
                "display": status.capitalize(),
            }]
        }

    # category
    if category:
        resource["category"] = [category]

    # reaction/severity
    if severity:
        resource["reaction"] = [{
            "manifestation": [{"text": severity}]
        }]

    return {"resource": resource}


# ---------------------------------------------------------------------------
# FHIR Bundle fixtures — Conditions
# ---------------------------------------------------------------------------

def _make_condition_entry(
    name: str,
    status: str = "active",
    onset: str = "",
    abatement: str = "",
) -> dict:
    """Build a single FHIR Condition entry."""
    resource: dict = {
        "resourceType": "Condition",
        "code": {"text": name},
        "clinicalStatus": {
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                "code": status,
                "display": status.capitalize(),
            }]
        },
    }

    if onset:
        resource["onsetDateTime"] = onset
    if abatement:
        resource["abatementDateTime"] = abatement

    return {"resource": resource}


def _make_bundle(entries: list[dict]) -> dict:
    return {
        "resourceType": "Bundle",
        "type": "collection",
        "total": len(entries),
        "entry": entries,
    }


SAMPLE_MED_ENTRIES = [
    _make_med_entry("314076", "lisinopril 10 MG Oral Tablet", "completed"),
    _make_med_entry("308136", "amLODIPine 2.5 MG Oral Tablet", "completed"),
    _make_med_entry("854235", "0.4 ML Enoxaparin sodium 100 MG/ML Prefilled Syringe", "completed"),
    _make_med_entry("198440", "Acetaminophen 500 MG Oral Tablet", "completed"),
    _make_med_entry("1657981", "20 ML tocilizumab 20 MG/ML Injection", "completed"),
]

SAMPLE_MED_BUNDLE = _make_bundle(SAMPLE_MED_ENTRIES)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_mock_client(bundle: dict):
    """Create a mock httpx.AsyncClient that returns the given bundle."""
    mock_response = MagicMock()
    mock_response.json.return_value = bundle

    mock_client = AsyncMock()
    mock_client.get.return_value = mock_response
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = False
    return mock_client


async def _call_meds_with_bundle(bundle: dict) -> list[dict]:
    """Call get_patient_medications with a mocked FHIR response.

    Patches _resolve_rxcui to return "" so existing tests aren't affected
    by the RxNorm enrichment step.
    """
    mock_client = _make_mock_client(bundle)

    with patch("app.tools.patient_data.token_manager") as mock_tm, \
         patch("app.tools.patient_data.httpx.AsyncClient", return_value=mock_client), \
         patch("app.tools.patient_data._resolve_rxcui", new_callable=AsyncMock, return_value=""):
        mock_tm.get_headers = AsyncMock(return_value={"Authorization": "Bearer fake"})

        from app.tools.patient_data import get_patient_medications
        return await get_patient_medications("test-patient-id")


async def _call_allergies_with_bundle(bundle: dict) -> list[dict]:
    """Call get_patient_allergies with a mocked FHIR response."""
    mock_client = _make_mock_client(bundle)

    with patch("app.tools.patient_data.token_manager") as mock_tm, \
         patch("app.tools.patient_data.httpx.AsyncClient", return_value=mock_client):
        mock_tm.get_headers = AsyncMock(return_value={"Authorization": "Bearer fake"})

        from app.tools.patient_data import get_patient_allergies
        return await get_patient_allergies("test-patient-id")


async def _call_conditions_with_bundle(bundle: dict) -> list[dict]:
    """Call get_patient_conditions with a mocked FHIR response."""
    mock_client = _make_mock_client(bundle)

    with patch("app.tools.patient_data.token_manager") as mock_tm, \
         patch("app.tools.patient_data.httpx.AsyncClient", return_value=mock_client):
        mock_tm.get_headers = AsyncMock(return_value={"Authorization": "Bearer fake"})

        from app.tools.patient_data import get_patient_conditions
        return await get_patient_conditions("test-patient-id")


# ---------------------------------------------------------------------------
# Tests — Medications
# ---------------------------------------------------------------------------

class TestGetPatientMedications:
    @pytest.mark.asyncio
    async def test_parses_coded_entries(self):
        meds = await _call_meds_with_bundle(SAMPLE_MED_BUNDLE)
        assert len(meds) == 5
        assert meds[0]["rxcui"] == "314076"
        assert meds[0]["name"] == "lisinopril 10 MG Oral Tablet"
        assert meds[0]["status"] == "completed"

    @pytest.mark.asyncio
    async def test_all_entries_have_required_keys(self):
        meds = await _call_meds_with_bundle(SAMPLE_MED_BUNDLE)
        for med in meds:
            assert "rxcui" in med
            assert "name" in med
            assert "status" in med
            assert "dosage" in med

    @pytest.mark.asyncio
    async def test_empty_bundle(self):
        meds = await _call_meds_with_bundle({"resourceType": "Bundle", "total": 0})
        assert meds == []

    @pytest.mark.asyncio
    async def test_bundle_with_no_entry_key(self):
        meds = await _call_meds_with_bundle({"resourceType": "Bundle"})
        assert meds == []

    @pytest.mark.asyncio
    async def test_deduplicates_coded_entries(self):
        entries = [
            _make_med_entry("314076", "lisinopril 10 MG Oral Tablet"),
            _make_med_entry("314076", "lisinopril 10 MG Oral Tablet"),  # duplicate RxCUI
        ]
        meds = await _call_meds_with_bundle(_make_bundle(entries))
        assert len(meds) == 1

    @pytest.mark.asyncio
    async def test_deduplicates_text_only_after_coded(self):
        """Text-only dupes of coded entries should be filtered out."""
        entries = [
            _make_med_entry("314076", "lisinopril 10 MG Oral Tablet"),
            _make_med_entry("", "lisinopril 10 MG Oral Tablet", text_only=True),
        ]
        meds = await _call_meds_with_bundle(_make_bundle(entries))
        assert len(meds) == 1
        assert meds[0]["rxcui"] == "314076"  # coded version kept

    @pytest.mark.asyncio
    async def test_text_only_entries_without_coded_dupe(self):
        """Text-only entries should be included if no coded version exists."""
        entries = [
            _make_med_entry("", "Some Uncoded Drug", text_only=True),
        ]
        meds = await _call_meds_with_bundle(_make_bundle(entries))
        assert len(meds) == 1
        assert meds[0]["name"] == "Some Uncoded Drug"
        assert meds[0]["rxcui"] == ""

    @pytest.mark.asyncio
    async def test_skips_entries_with_no_name(self):
        entries = [
            {"resource": {
                "resourceType": "MedicationRequest",
                "status": "active",
                "medicationCodeableConcept": {},
            }},
        ]
        meds = await _call_meds_with_bundle(_make_bundle(entries))
        assert meds == []

    @pytest.mark.asyncio
    async def test_extracts_dosage_text(self):
        entries = [
            _make_med_entry("314076", "lisinopril 10 MG", dosage_text="Take 1 tablet daily"),
        ]
        meds = await _call_meds_with_bundle(_make_bundle(entries))
        assert meds[0]["dosage"] == "Take 1 tablet daily"

    @pytest.mark.asyncio
    async def test_empty_dosage_when_array_in_array(self):
        """OpenEMR returns [[]] for empty dosage — should produce empty string."""
        entries = [
            _make_med_entry("314076", "lisinopril 10 MG"),  # uses [[]] default
        ]
        meds = await _call_meds_with_bundle(_make_bundle(entries))
        assert meds[0]["dosage"] == ""

    @pytest.mark.asyncio
    async def test_multiple_meds_correct_order(self):
        meds = await _call_meds_with_bundle(SAMPLE_MED_BUNDLE)
        names = [m["name"] for m in meds]
        assert names == [
            "lisinopril 10 MG Oral Tablet",
            "amLODIPine 2.5 MG Oral Tablet",
            "0.4 ML Enoxaparin sodium 100 MG/ML Prefilled Syringe",
            "Acetaminophen 500 MG Oral Tablet",
            "20 ML tocilizumab 20 MG/ML Injection",
        ]

    @pytest.mark.asyncio
    async def test_mixed_statuses(self):
        entries = [
            _make_med_entry("111", "Drug A", status="active"),
            _make_med_entry("222", "Drug B", status="completed"),
            _make_med_entry("333", "Drug C", status="stopped"),
        ]
        meds = await _call_meds_with_bundle(_make_bundle(entries))
        statuses = [m["status"] for m in meds]
        assert statuses == ["active", "completed", "stopped"]


class TestGetPatientMedicationsApiCall:
    @pytest.mark.asyncio
    async def test_passes_patient_id_as_param(self):
        mock_client = _make_mock_client(_make_bundle([]))

        with patch("app.tools.patient_data.token_manager") as mock_tm, \
             patch("app.tools.patient_data.httpx.AsyncClient", return_value=mock_client):
            mock_tm.get_headers = AsyncMock(return_value={"Authorization": "Bearer tok"})

            from app.tools.patient_data import get_patient_medications
            await get_patient_medications("abc-123-def")

        call_kwargs = mock_client.get.call_args
        assert call_kwargs[1]["params"] == {"patient": "abc-123-def"}

    @pytest.mark.asyncio
    async def test_passes_auth_headers(self):
        mock_client = _make_mock_client(_make_bundle([]))

        with patch("app.tools.patient_data.token_manager") as mock_tm, \
             patch("app.tools.patient_data.httpx.AsyncClient", return_value=mock_client):
            mock_tm.get_headers = AsyncMock(return_value={"Authorization": "Bearer my-token"})

            from app.tools.patient_data import get_patient_medications
            await get_patient_medications("any-id")

        call_kwargs = mock_client.get.call_args
        assert call_kwargs[1]["headers"]["Authorization"] == "Bearer my-token"


# ---------------------------------------------------------------------------
# Tests — Allergies
# ---------------------------------------------------------------------------

class TestGetPatientAllergies:
    @pytest.mark.asyncio
    async def test_parses_coded_entries(self):
        """Coded allergy with SNOMED/RxNorm code and display name."""
        entries = [
            _make_allergy_entry(
                code="1191", display="Aspirin",
                status="active", category="medication", severity="Severe",
            ),
        ]
        allergies = await _call_allergies_with_bundle(_make_bundle(entries))
        assert len(allergies) == 1
        assert allergies[0]["name"] == "Aspirin"
        assert allergies[0]["code"] == "1191"
        assert allergies[0]["status"] == "active"
        assert allergies[0]["category"] == "medication"
        assert allergies[0]["severity"] == "Severe"

    @pytest.mark.asyncio
    async def test_parses_text_only_entries(self):
        """Phil Belford pattern: data-absent-reason code, name only in text.div."""
        entries = [
            _make_allergy_entry(
                data_absent=True, text_div="penicillin",
                status="active", category="medication",
            ),
        ]
        allergies = await _call_allergies_with_bundle(_make_bundle(entries))
        assert len(allergies) == 1
        assert allergies[0]["name"] == "penicillin"
        assert allergies[0]["code"] == ""

    @pytest.mark.asyncio
    async def test_extracts_severity(self):
        entries = [
            _make_allergy_entry(
                code="111088007", display="Latex (substance)",
                severity="Mild",
            ),
        ]
        allergies = await _call_allergies_with_bundle(_make_bundle(entries))
        assert allergies[0]["severity"] == "Mild"

    @pytest.mark.asyncio
    async def test_missing_severity_defaults_to_empty(self):
        entries = [
            _make_allergy_entry(
                code="1191", display="Aspirin",
                severity="",  # no reaction block
            ),
        ]
        allergies = await _call_allergies_with_bundle(_make_bundle(entries))
        assert allergies[0]["severity"] == ""

    @pytest.mark.asyncio
    async def test_missing_category_defaults_to_empty(self):
        entries = [
            _make_allergy_entry(
                code="1191", display="Aspirin",
                category="",  # no category
            ),
        ]
        allergies = await _call_allergies_with_bundle(_make_bundle(entries))
        assert allergies[0]["category"] == ""

    @pytest.mark.asyncio
    async def test_empty_bundle(self):
        allergies = await _call_allergies_with_bundle(
            {"resourceType": "Bundle", "total": 0}
        )
        assert allergies == []

    @pytest.mark.asyncio
    async def test_bundle_with_no_entry_key(self):
        allergies = await _call_allergies_with_bundle({"resourceType": "Bundle"})
        assert allergies == []

    @pytest.mark.asyncio
    async def test_all_entries_have_required_keys(self):
        entries = [
            _make_allergy_entry(code="1191", display="Aspirin", severity="Severe"),
            _make_allergy_entry(data_absent=True, text_div="penicillin"),
        ]
        allergies = await _call_allergies_with_bundle(_make_bundle(entries))
        for allergy in allergies:
            assert "name" in allergy
            assert "category" in allergy
            assert "status" in allergy
            assert "severity" in allergy
            assert "code" in allergy

    @pytest.mark.asyncio
    async def test_multiple_allergies_correct_order(self):
        entries = [
            _make_allergy_entry(code="1191", display="Aspirin"),
            _make_allergy_entry(code="111088007", display="Latex (substance)"),
            _make_allergy_entry(code="84489001", display="Mold (organism)"),
        ]
        allergies = await _call_allergies_with_bundle(_make_bundle(entries))
        names = [a["name"] for a in allergies]
        assert names == ["Aspirin", "Latex (substance)", "Mold (organism)"]

    @pytest.mark.asyncio
    async def test_skips_entries_with_no_name(self):
        """Entry with no coding display and no text.div should be skipped."""
        entries = [
            {"resource": {
                "resourceType": "AllergyIntolerance",
                "code": {},
            }},
        ]
        allergies = await _call_allergies_with_bundle(_make_bundle(entries))
        assert allergies == []


class TestGetPatientAllergiesApiCall:
    @pytest.mark.asyncio
    async def test_passes_patient_id_as_param(self):
        mock_client = _make_mock_client(_make_bundle([]))

        with patch("app.tools.patient_data.token_manager") as mock_tm, \
             patch("app.tools.patient_data.httpx.AsyncClient", return_value=mock_client):
            mock_tm.get_headers = AsyncMock(return_value={"Authorization": "Bearer tok"})

            from app.tools.patient_data import get_patient_allergies
            await get_patient_allergies("abc-123-def")

        call_kwargs = mock_client.get.call_args
        assert call_kwargs[1]["params"] == {"patient": "abc-123-def"}


# ---------------------------------------------------------------------------
# Tests — Conditions
# ---------------------------------------------------------------------------

class TestGetPatientConditions:
    @pytest.mark.asyncio
    async def test_parses_entries_with_dates(self):
        entries = [
            _make_condition_entry(
                "Prediabetes (finding)", status="active",
                onset="2014-09-05T00:00:00+00:00",
            ),
        ]
        conditions = await _call_conditions_with_bundle(_make_bundle(entries))
        assert len(conditions) == 1
        assert conditions[0]["name"] == "Prediabetes (finding)"
        assert conditions[0]["status"] == "active"
        assert conditions[0]["onset_date"] == "2014-09-05T00:00:00+00:00"
        assert conditions[0]["abatement_date"] == ""

    @pytest.mark.asyncio
    async def test_parses_entries_without_dates(self):
        """Phil Belford pattern: no onset or abatement dates."""
        entries = [
            _make_condition_entry("HTN", status="active"),
        ]
        conditions = await _call_conditions_with_bundle(_make_bundle(entries))
        assert conditions[0]["onset_date"] == ""
        assert conditions[0]["abatement_date"] == ""

    @pytest.mark.asyncio
    async def test_handles_active_status(self):
        entries = [_make_condition_entry("HTN", status="active")]
        conditions = await _call_conditions_with_bundle(_make_bundle(entries))
        assert conditions[0]["status"] == "active"

    @pytest.mark.asyncio
    async def test_handles_inactive_status(self):
        entries = [
            _make_condition_entry(
                "Acute viral pharyngitis (disorder)", status="inactive",
                onset="2025-01-15T00:00:00+00:00",
                abatement="2025-01-28T00:00:00+00:00",
            ),
        ]
        conditions = await _call_conditions_with_bundle(_make_bundle(entries))
        assert conditions[0]["status"] == "inactive"

    @pytest.mark.asyncio
    async def test_handles_abatement_dates(self):
        entries = [
            _make_condition_entry(
                "Otitis media (disorder)", status="inactive",
                onset="2023-08-15T00:00:00+00:00",
                abatement="2024-01-26T00:00:00+00:00",
            ),
        ]
        conditions = await _call_conditions_with_bundle(_make_bundle(entries))
        assert conditions[0]["abatement_date"] == "2024-01-26T00:00:00+00:00"

    @pytest.mark.asyncio
    async def test_empty_bundle(self):
        conditions = await _call_conditions_with_bundle(
            {"resourceType": "Bundle", "total": 0}
        )
        assert conditions == []

    @pytest.mark.asyncio
    async def test_bundle_with_no_entry_key(self):
        conditions = await _call_conditions_with_bundle({"resourceType": "Bundle"})
        assert conditions == []

    @pytest.mark.asyncio
    async def test_all_entries_have_required_keys(self):
        entries = [
            _make_condition_entry("HTN"),
            _make_condition_entry(
                "Prediabetes", onset="2014-09-05T00:00:00+00:00",
            ),
        ]
        conditions = await _call_conditions_with_bundle(_make_bundle(entries))
        for cond in conditions:
            assert "name" in cond
            assert "status" in cond
            assert "onset_date" in cond
            assert "abatement_date" in cond

    @pytest.mark.asyncio
    async def test_multiple_conditions_correct_order(self):
        entries = [
            _make_condition_entry("HTN"),
            _make_condition_entry("Chronic Renal Insuficiency"),
            _make_condition_entry("Prediabetes (finding)"),
        ]
        conditions = await _call_conditions_with_bundle(_make_bundle(entries))
        names = [c["name"] for c in conditions]
        assert names == ["HTN", "Chronic Renal Insuficiency", "Prediabetes (finding)"]

    @pytest.mark.asyncio
    async def test_skips_entries_with_no_name(self):
        entries = [
            {"resource": {
                "resourceType": "Condition",
                "code": {},
            }},
        ]
        conditions = await _call_conditions_with_bundle(_make_bundle(entries))
        assert conditions == []


class TestGetPatientConditionsApiCall:
    @pytest.mark.asyncio
    async def test_passes_patient_id_as_param(self):
        mock_client = _make_mock_client(_make_bundle([]))

        with patch("app.tools.patient_data.token_manager") as mock_tm, \
             patch("app.tools.patient_data.httpx.AsyncClient", return_value=mock_client):
            mock_tm.get_headers = AsyncMock(return_value={"Authorization": "Bearer tok"})

            from app.tools.patient_data import get_patient_conditions
            await get_patient_conditions("abc-123-def")

        call_kwargs = mock_client.get.call_args
        assert call_kwargs[1]["params"] == {"patient": "abc-123-def"}


# ---------------------------------------------------------------------------
# Tests — _resolve_rxcui
# ---------------------------------------------------------------------------

def _make_rxnorm_response(json_data: dict):
    """Create a mock httpx response with given JSON data."""
    resp = MagicMock()
    resp.json.return_value = json_data
    return resp


class TestResolveRxcui:
    @pytest.mark.asyncio
    async def test_exact_match_found(self):
        """Returns first RxCUI from exact match."""
        from app.tools.patient_data import _resolve_rxcui

        mock_client = AsyncMock()
        mock_client.get.return_value = _make_rxnorm_response(
            {"idGroup": {"rxnormId": ["29046"]}}
        )

        result = await _resolve_rxcui("Norvasc", mock_client)
        assert result == "29046"
        # Should only make one call (exact match succeeded)
        assert mock_client.get.call_count == 1

    @pytest.mark.asyncio
    async def test_exact_miss_approximate_hit(self):
        """Falls back to approximate match when exact returns nothing."""
        from app.tools.patient_data import _resolve_rxcui

        exact_resp = _make_rxnorm_response({"idGroup": {}})
        approx_resp = _make_rxnorm_response(
            {"approximateGroup": {"candidate": [{"rxcui": "17767"}]}}
        )

        mock_client = AsyncMock()
        mock_client.get.side_effect = [exact_resp, approx_resp]

        result = await _resolve_rxcui("Norvascc", mock_client)
        assert result == "17767"
        assert mock_client.get.call_count == 2

    @pytest.mark.asyncio
    async def test_both_miss(self):
        """Returns empty string when neither match finds results."""
        from app.tools.patient_data import _resolve_rxcui

        exact_resp = _make_rxnorm_response({"idGroup": {}})
        approx_resp = _make_rxnorm_response({"approximateGroup": {}})

        mock_client = AsyncMock()
        mock_client.get.side_effect = [exact_resp, approx_resp]

        result = await _resolve_rxcui("xyznotadrug", mock_client)
        assert result == ""

    @pytest.mark.asyncio
    async def test_api_error_returns_empty(self):
        """Returns empty string on network/API error — never raises."""
        from app.tools.patient_data import _resolve_rxcui

        mock_client = AsyncMock()
        mock_client.get.side_effect = httpx.ConnectError("connection refused")

        result = await _resolve_rxcui("Norvasc", mock_client)
        assert result == ""

    @pytest.mark.asyncio
    async def test_exact_match_uses_correct_url(self):
        """Exact match hits /REST/rxcui.json with name param."""
        from app.tools.patient_data import _resolve_rxcui, RXNORM_BASE

        mock_client = AsyncMock()
        mock_client.get.return_value = _make_rxnorm_response(
            {"idGroup": {"rxnormId": ["12345"]}}
        )

        await _resolve_rxcui("aspirin", mock_client)
        mock_client.get.assert_called_once_with(
            f"{RXNORM_BASE}/rxcui.json",
            params={"name": "aspirin"},
        )


# ---------------------------------------------------------------------------
# Tests — Medication RxCUI enrichment
# ---------------------------------------------------------------------------

class TestMedicationRxcuiEnrichment:
    @pytest.mark.asyncio
    async def test_enriches_free_text_meds(self):
        """Med with empty rxcui gets resolved via RxNorm."""
        entries = [
            _make_med_entry("", "Norvasc", text_only=True),
        ]
        mock_fhir_client = _make_mock_client(_make_bundle(entries))

        with patch("app.tools.patient_data.token_manager") as mock_tm, \
             patch("app.tools.patient_data.httpx.AsyncClient", return_value=mock_fhir_client), \
             patch("app.tools.patient_data._resolve_rxcui", new_callable=AsyncMock, return_value="17767"):
            mock_tm.get_headers = AsyncMock(return_value={"Authorization": "Bearer fake"})

            from app.tools.patient_data import get_patient_medications
            meds = await get_patient_medications("test-patient-id")

        assert len(meds) == 1
        assert meds[0]["rxcui"] == "17767"
        assert meds[0]["name"] == "Norvasc"

    @pytest.mark.asyncio
    async def test_skips_already_coded_meds(self):
        """Meds with existing rxcui should not trigger _resolve_rxcui."""
        entries = [
            _make_med_entry("314076", "lisinopril 10 MG Oral Tablet"),
        ]
        mock_fhir_client = _make_mock_client(_make_bundle(entries))

        with patch("app.tools.patient_data.token_manager") as mock_tm, \
             patch("app.tools.patient_data.httpx.AsyncClient", return_value=mock_fhir_client), \
             patch("app.tools.patient_data._resolve_rxcui", new_callable=AsyncMock) as mock_resolve:
            mock_tm.get_headers = AsyncMock(return_value={"Authorization": "Bearer fake"})

            from app.tools.patient_data import get_patient_medications
            meds = await get_patient_medications("test-patient-id")

        assert meds[0]["rxcui"] == "314076"
        mock_resolve.assert_not_called()

    @pytest.mark.asyncio
    async def test_handles_mixed_coded_and_free_text(self):
        """Only free-text meds get resolved; coded meds are untouched."""
        entries = [
            _make_med_entry("314076", "lisinopril 10 MG Oral Tablet"),
            _make_med_entry("", "Norvasc", text_only=True),
            _make_med_entry("198440", "Acetaminophen 500 MG Oral Tablet"),
        ]
        mock_fhir_client = _make_mock_client(_make_bundle(entries))

        with patch("app.tools.patient_data.token_manager") as mock_tm, \
             patch("app.tools.patient_data.httpx.AsyncClient", return_value=mock_fhir_client), \
             patch("app.tools.patient_data._resolve_rxcui", new_callable=AsyncMock, return_value="17767") as mock_resolve:
            mock_tm.get_headers = AsyncMock(return_value={"Authorization": "Bearer fake"})

            from app.tools.patient_data import get_patient_medications
            meds = await get_patient_medications("test-patient-id")

        assert len(meds) == 3
        # Coded meds unchanged
        assert meds[0]["rxcui"] == "314076"
        assert meds[2]["rxcui"] == "198440"
        # Free-text med enriched
        assert meds[1]["rxcui"] == "17767"
        # _resolve_rxcui called exactly once (only for Norvasc)
        assert mock_resolve.call_count == 1
