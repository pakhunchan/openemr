"""Unit tests for app.tools.allergy_check — drug-allergy conflict detection."""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _med(name: str, rxcui: str = "") -> dict:
    return {"name": name, "rxcui": rxcui}


def _allergy(name: str) -> dict:
    return {"name": name}


def _rxclass_response(class_names: list[str]) -> dict:
    """Build RxClass byRxcui.json response with given class names."""
    if not class_names:
        return {}
    return {
        "rxclassDrugInfoList": {
            "rxclassDrugInfo": [
                {
                    "rxclassMinConceptItem": {
                        "className": cn,
                        "classType": "VA",
                    },
                    "rela": "",
                }
                for cn in class_names
            ]
        }
    }


def _make_mock_response(json_data: dict, status_code: int = 200) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data
    if status_code >= 400:
        resp.raise_for_status.side_effect = httpx.HTTPStatusError(
            message=f"HTTP {status_code}",
            request=MagicMock(),
            response=resp,
        )
    else:
        resp.raise_for_status.return_value = None
    return resp


def _make_class_client(rxcui_to_classes: dict[str, list[str]]) -> AsyncMock:
    """Mock client that returns drug classes based on rxcui in params."""
    async def dispatcher(url, **kwargs):
        params = kwargs.get("params", {})
        rxcui = params.get("rxcui", "")
        classes = rxcui_to_classes.get(rxcui, [])
        return _make_mock_response(_rxclass_response(classes))

    client = AsyncMock()
    client.get.side_effect = dispatcher
    client.__aenter__.return_value = client
    client.__aexit__.return_value = False
    return client


# ---------------------------------------------------------------------------
# Tests — Direct name match (Phase 1)
# ---------------------------------------------------------------------------

class TestDirectNameMatch:
    @pytest.mark.asyncio
    async def test_exact_match(self):
        meds = [_med("Aspirin", "1191")]
        allergies = [_allergy("Aspirin")]
        client = _make_class_client({})

        with patch("app.tools.allergy_check.httpx.AsyncClient", return_value=client):
            from app.tools.allergy_check import check_drug_allergy_conflicts
            result = await check_drug_allergy_conflicts(meds, allergies)

        assert result["total_conflicts"] == 1
        assert result["conflicts"][0]["match_type"] == "direct_name"
        assert result["conflicts"][0]["confidence"] == "high"

    @pytest.mark.asyncio
    async def test_case_insensitive(self):
        meds = [_med("ASPIRIN 325 MG Tablet", "1191")]
        allergies = [_allergy("aspirin")]
        client = _make_class_client({})

        with patch("app.tools.allergy_check.httpx.AsyncClient", return_value=client):
            from app.tools.allergy_check import check_drug_allergy_conflicts
            result = await check_drug_allergy_conflicts(meds, allergies)

        assert result["total_conflicts"] == 1

    @pytest.mark.asyncio
    async def test_substring_match(self):
        """Allergy name 'penicillin' should match med 'Amoxicillin (penicillin class)'."""
        meds = [_med("penicillin V potassium 500 MG", "105078")]
        allergies = [_allergy("penicillin")]
        client = _make_class_client({})

        with patch("app.tools.allergy_check.httpx.AsyncClient", return_value=client):
            from app.tools.allergy_check import check_drug_allergy_conflicts
            result = await check_drug_allergy_conflicts(meds, allergies)

        assert result["total_conflicts"] == 1

    @pytest.mark.asyncio
    async def test_no_false_positives(self):
        meds = [_med("lisinopril 10 MG", "314076")]
        allergies = [_allergy("penicillin")]
        client = _make_class_client({"314076": ["ACE INHIBITORS"]})

        with patch("app.tools.allergy_check.httpx.AsyncClient", return_value=client):
            from app.tools.allergy_check import check_drug_allergy_conflicts
            result = await check_drug_allergy_conflicts(meds, allergies)

        assert result["total_conflicts"] == 0

    @pytest.mark.asyncio
    async def test_empty_medications(self):
        client = _make_class_client({})

        with patch("app.tools.allergy_check.httpx.AsyncClient", return_value=client):
            from app.tools.allergy_check import check_drug_allergy_conflicts
            result = await check_drug_allergy_conflicts([], [_allergy("Aspirin")])

        assert result["total_conflicts"] == 0
        assert result["medications_checked"] == 0

    @pytest.mark.asyncio
    async def test_empty_allergies(self):
        client = _make_class_client({})

        with patch("app.tools.allergy_check.httpx.AsyncClient", return_value=client):
            from app.tools.allergy_check import check_drug_allergy_conflicts
            result = await check_drug_allergy_conflicts([_med("Aspirin", "1191")], [])

        assert result["total_conflicts"] == 0
        assert result["allergies_checked"] == 0


# ---------------------------------------------------------------------------
# Tests — Drug class match (Phase 2)
# ---------------------------------------------------------------------------

class TestDrugClassMatch:
    @pytest.mark.asyncio
    async def test_class_match(self):
        """Allergy to 'ACE Inhibitor' matches med in ACE INHIBITORS class."""
        meds = [_med("lisinopril 10 MG", "314076")]
        allergies = [_allergy("ACE Inhibitor")]
        client = _make_class_client({"314076": ["ACE INHIBITORS"]})

        with patch("app.tools.allergy_check.httpx.AsyncClient", return_value=client):
            from app.tools.allergy_check import check_drug_allergy_conflicts
            result = await check_drug_allergy_conflicts(meds, allergies)

        assert result["total_conflicts"] == 1
        conflict = result["conflicts"][0]
        assert conflict["match_type"] == "drug_class"
        assert conflict["confidence"] == "medium"
        assert conflict["matched_class"] == "ACE INHIBITORS"

    @pytest.mark.asyncio
    async def test_deduplication_skips_class_when_direct_exists(self):
        """If direct match exists, don't add a drug_class match for same pair."""
        meds = [_med("Aspirin 325 MG Tablet", "1191")]
        allergies = [_allergy("Aspirin")]
        # Even though drug class would also match, direct match takes priority
        client = _make_class_client({"1191": ["Aspirin-containing products"]})

        with patch("app.tools.allergy_check.httpx.AsyncClient", return_value=client):
            from app.tools.allergy_check import check_drug_allergy_conflicts
            result = await check_drug_allergy_conflicts(meds, allergies)

        assert result["total_conflicts"] == 1
        assert result["conflicts"][0]["match_type"] == "direct_name"

    @pytest.mark.asyncio
    async def test_skips_med_without_rxcui(self):
        """Meds without rxcui should be skipped in Phase 2."""
        meds = [_med("Some Unknown Drug")]  # no rxcui
        allergies = [_allergy("Sulfa")]
        client = _make_class_client({})

        with patch("app.tools.allergy_check.httpx.AsyncClient", return_value=client):
            from app.tools.allergy_check import check_drug_allergy_conflicts
            result = await check_drug_allergy_conflicts(meds, allergies)

        # No API call should have been made
        client.get.assert_not_called()
        assert result["total_conflicts"] == 0

    @pytest.mark.asyncio
    async def test_handles_api_failure_gracefully(self):
        """API failure for one med shouldn't prevent checking others."""
        meds = [
            _med("lisinopril 10 MG", "314076"),
            _med("Aspirin 325 MG", "1191"),
        ]
        allergies = [_allergy("Aspirin")]

        call_count = 0

        async def failing_dispatcher(url, **kwargs):
            nonlocal call_count
            call_count += 1
            params = kwargs.get("params", {})
            rxcui = params.get("rxcui", "")
            if rxcui == "314076":
                raise httpx.ConnectError("Connection refused")
            return _make_mock_response(_rxclass_response([]))

        client = AsyncMock()
        client.get.side_effect = failing_dispatcher
        client.__aenter__.return_value = client
        client.__aexit__.return_value = False

        with patch("app.tools.allergy_check.httpx.AsyncClient", return_value=client):
            from app.tools.allergy_check import check_drug_allergy_conflicts
            result = await check_drug_allergy_conflicts(meds, allergies)

        # Direct match for Aspirin still found
        assert result["total_conflicts"] == 1
        assert result["conflicts"][0]["match_type"] == "direct_name"

    @pytest.mark.asyncio
    async def test_medium_confidence_for_class_match(self):
        meds = [_med("lisinopril 10 MG", "314076")]
        allergies = [_allergy("ACE Inhibitor")]
        client = _make_class_client({"314076": ["ACE INHIBITORS"]})

        with patch("app.tools.allergy_check.httpx.AsyncClient", return_value=client):
            from app.tools.allergy_check import check_drug_allergy_conflicts
            result = await check_drug_allergy_conflicts(meds, allergies)

        assert result["conflicts"][0]["confidence"] == "medium"


# ---------------------------------------------------------------------------
# Tests — Return shape
# ---------------------------------------------------------------------------

class TestReturnShape:
    @pytest.mark.asyncio
    async def test_all_keys_present(self):
        client = _make_class_client({})

        with patch("app.tools.allergy_check.httpx.AsyncClient", return_value=client):
            from app.tools.allergy_check import check_drug_allergy_conflicts
            result = await check_drug_allergy_conflicts([], [])

        assert set(result.keys()) == {
            "conflicts", "total_conflicts",
            "medications_checked", "allergies_checked",
        }

    @pytest.mark.asyncio
    async def test_counts_correct(self):
        meds = [_med("Drug A", "111"), _med("Drug B", "222")]
        allergies = [_allergy("Allergy X"), _allergy("Allergy Y"), _allergy("Allergy Z")]
        client = _make_class_client({})

        with patch("app.tools.allergy_check.httpx.AsyncClient", return_value=client):
            from app.tools.allergy_check import check_drug_allergy_conflicts
            result = await check_drug_allergy_conflicts(meds, allergies)

        assert result["medications_checked"] == 2
        assert result["allergies_checked"] == 3


# ---------------------------------------------------------------------------
# Tests — Integration scenarios
# ---------------------------------------------------------------------------

class TestIntegration:
    @pytest.mark.asyncio
    async def test_mixed_direct_and_class_matches(self):
        meds = [
            _med("Aspirin 325 MG", "1191"),
            _med("lisinopril 10 MG", "314076"),
        ]
        allergies = [
            _allergy("Aspirin"),
            _allergy("ACE Inhibitor"),
        ]
        client = _make_class_client({
            "1191": ["Salicylates"],
            "314076": ["ACE INHIBITORS"],
        })

        with patch("app.tools.allergy_check.httpx.AsyncClient", return_value=client):
            from app.tools.allergy_check import check_drug_allergy_conflicts
            result = await check_drug_allergy_conflicts(meds, allergies)

        assert result["total_conflicts"] == 2
        types = {c["match_type"] for c in result["conflicts"]}
        assert "direct_name" in types
        assert "drug_class" in types

    @pytest.mark.asyncio
    async def test_no_conflicts_scenario(self):
        meds = [
            _med("lisinopril 10 MG", "314076"),
            _med("metformin 500 MG", "861007"),
        ]
        allergies = [
            _allergy("penicillin"),
            _allergy("Sulfa"),
        ]
        client = _make_class_client({
            "314076": ["ACE INHIBITORS"],
            "861007": ["BIGUANIDES"],
        })

        with patch("app.tools.allergy_check.httpx.AsyncClient", return_value=client):
            from app.tools.allergy_check import check_drug_allergy_conflicts
            result = await check_drug_allergy_conflicts(meds, allergies)

        assert result["total_conflicts"] == 0
        assert result["conflicts"] == []
