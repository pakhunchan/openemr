"""Unit tests for app.tools.patient_data — FHIR medication parsing."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# FHIR Bundle fixtures
# ---------------------------------------------------------------------------

def _make_entry(rxcui: str, display: str, status: str = "active",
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


def _make_bundle(entries: list[dict]) -> dict:
    return {
        "resourceType": "Bundle",
        "type": "collection",
        "total": len(entries),
        "entry": entries,
    }


SAMPLE_ENTRIES = [
    _make_entry("314076", "lisinopril 10 MG Oral Tablet", "completed"),
    _make_entry("308136", "amLODIPine 2.5 MG Oral Tablet", "completed"),
    _make_entry("854235", "0.4 ML Enoxaparin sodium 100 MG/ML Prefilled Syringe", "completed"),
    _make_entry("198440", "Acetaminophen 500 MG Oral Tablet", "completed"),
    _make_entry("1657981", "20 ML tocilizumab 20 MG/ML Injection", "completed"),
]

SAMPLE_BUNDLE = _make_bundle(SAMPLE_ENTRIES)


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


async def _call_with_bundle(bundle: dict) -> list[dict]:
    """Call get_patient_medications with a mocked FHIR response."""
    mock_client = _make_mock_client(bundle)

    with patch("app.tools.patient_data.token_manager") as mock_tm, \
         patch("app.tools.patient_data.httpx.AsyncClient", return_value=mock_client):
        mock_tm.get_headers = AsyncMock(return_value={"Authorization": "Bearer fake"})

        from app.tools.patient_data import get_patient_medications
        return await get_patient_medications("test-patient-id")


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestGetPatientMedications:
    @pytest.mark.asyncio
    async def test_parses_coded_entries(self):
        meds = await _call_with_bundle(SAMPLE_BUNDLE)
        assert len(meds) == 5
        assert meds[0]["rxcui"] == "314076"
        assert meds[0]["name"] == "lisinopril 10 MG Oral Tablet"
        assert meds[0]["status"] == "completed"

    @pytest.mark.asyncio
    async def test_all_entries_have_required_keys(self):
        meds = await _call_with_bundle(SAMPLE_BUNDLE)
        for med in meds:
            assert "rxcui" in med
            assert "name" in med
            assert "status" in med
            assert "dosage" in med

    @pytest.mark.asyncio
    async def test_empty_bundle(self):
        meds = await _call_with_bundle({"resourceType": "Bundle", "total": 0})
        assert meds == []

    @pytest.mark.asyncio
    async def test_bundle_with_no_entry_key(self):
        meds = await _call_with_bundle({"resourceType": "Bundle"})
        assert meds == []

    @pytest.mark.asyncio
    async def test_deduplicates_coded_entries(self):
        entries = [
            _make_entry("314076", "lisinopril 10 MG Oral Tablet"),
            _make_entry("314076", "lisinopril 10 MG Oral Tablet"),  # duplicate RxCUI
        ]
        meds = await _call_with_bundle(_make_bundle(entries))
        assert len(meds) == 1

    @pytest.mark.asyncio
    async def test_deduplicates_text_only_after_coded(self):
        """Text-only dupes of coded entries should be filtered out."""
        entries = [
            _make_entry("314076", "lisinopril 10 MG Oral Tablet"),
            _make_entry("", "lisinopril 10 MG Oral Tablet", text_only=True),
        ]
        meds = await _call_with_bundle(_make_bundle(entries))
        assert len(meds) == 1
        assert meds[0]["rxcui"] == "314076"  # coded version kept

    @pytest.mark.asyncio
    async def test_text_only_entries_without_coded_dupe(self):
        """Text-only entries should be included if no coded version exists."""
        entries = [
            _make_entry("", "Some Uncoded Drug", text_only=True),
        ]
        meds = await _call_with_bundle(_make_bundle(entries))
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
        meds = await _call_with_bundle(_make_bundle(entries))
        assert meds == []

    @pytest.mark.asyncio
    async def test_extracts_dosage_text(self):
        entries = [
            _make_entry("314076", "lisinopril 10 MG", dosage_text="Take 1 tablet daily"),
        ]
        meds = await _call_with_bundle(_make_bundle(entries))
        assert meds[0]["dosage"] == "Take 1 tablet daily"

    @pytest.mark.asyncio
    async def test_empty_dosage_when_array_in_array(self):
        """OpenEMR returns [[]] for empty dosage — should produce empty string."""
        entries = [
            _make_entry("314076", "lisinopril 10 MG"),  # uses [[]] default
        ]
        meds = await _call_with_bundle(_make_bundle(entries))
        assert meds[0]["dosage"] == ""

    @pytest.mark.asyncio
    async def test_multiple_meds_correct_order(self):
        meds = await _call_with_bundle(SAMPLE_BUNDLE)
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
            _make_entry("111", "Drug A", status="active"),
            _make_entry("222", "Drug B", status="completed"),
            _make_entry("333", "Drug C", status="stopped"),
        ]
        meds = await _call_with_bundle(_make_bundle(entries))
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
