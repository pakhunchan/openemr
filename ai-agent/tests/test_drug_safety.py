"""Unit tests for app.tools.drug_safety — RxNorm + OpenFDA lookups."""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest


# ---------------------------------------------------------------------------
# Response fixtures
# ---------------------------------------------------------------------------

def _rxnorm_ingredients_response(ingredients: list[dict]) -> dict:
    """Build RxNorm related.json response with ingredient concept properties."""
    if not ingredients:
        return {"relatedGroup": {"conceptGroup": [{"tty": "IN"}]}}
    return {
        "relatedGroup": {
            "conceptGroup": [{
                "tty": "IN",
                "conceptProperties": [
                    {"rxcui": i["rxcui"], "name": i["name"]}
                    for i in ingredients
                ],
            }]
        }
    }


def _rxclass_response(classes: list[dict]) -> dict:
    """Build RxClass byRxcui.json response."""
    if not classes:
        return {}
    return {
        "rxclassDrugInfoList": {
            "rxclassDrugInfo": [
                {
                    "rxclassMinConceptItem": {
                        "className": c["class_name"],
                        "classType": c["class_type"],
                    },
                    "rela": c.get("rela", ""),
                }
                for c in classes
            ]
        }
    }


def _fda_label_response(
    drug_interactions: list[str] | None = None,
    contraindications: list[str] | None = None,
    warnings_and_cautions: list[str] | None = None,
    boxed_warning: list[str] | None = None,
) -> dict:
    """Build OpenFDA label.json response."""
    label: dict = {}
    if drug_interactions is not None:
        label["drug_interactions"] = drug_interactions
    if contraindications is not None:
        label["contraindications"] = contraindications
    if warnings_and_cautions is not None:
        label["warnings_and_cautions"] = warnings_and_cautions
    if boxed_warning is not None:
        label["boxed_warning"] = boxed_warning
    return {"results": [label]}


# ---------------------------------------------------------------------------
# Mock helpers
# ---------------------------------------------------------------------------

def _make_mock_response(json_data: dict, status_code: int = 200) -> MagicMock:
    """Create a mock httpx.Response."""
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


def _make_url_dispatcher(url_map: dict[str, MagicMock]):
    """Return an async side_effect that dispatches by URL substring."""
    async def dispatcher(url, **kwargs):
        for pattern, response in url_map.items():
            if pattern in str(url):
                return response
        raise httpx.HTTPError(f"Unexpected URL: {url}")
    return dispatcher


def _make_mock_client(url_map: dict[str, MagicMock]) -> AsyncMock:
    """Create a mock httpx.AsyncClient with URL-based dispatch."""
    client = AsyncMock()
    client.get.side_effect = _make_url_dispatcher(url_map)
    client.__aenter__.return_value = client
    client.__aexit__.return_value = False
    return client


# ---------------------------------------------------------------------------
# Tests — get_drug_safety_info
# ---------------------------------------------------------------------------

class TestGetDrugSafetyInfo:
    @pytest.mark.asyncio
    async def test_parses_ingredients(self):
        url_map = {
            "related.json": _make_mock_response(
                _rxnorm_ingredients_response([
                    {"rxcui": "29046", "name": "lisinopril"},
                ])
            ),
            "byRxcui.json": _make_mock_response(_rxclass_response([])),
            "api.fda.gov": _make_mock_response(
                _fda_label_response(drug_interactions=["some text"])
            ),
        }
        client = _make_mock_client(url_map)

        with patch("app.tools.drug_safety.httpx.AsyncClient", return_value=client):
            from app.tools.drug_safety import get_drug_safety_info
            result = await get_drug_safety_info("lisinopril", "314076")

        assert result["ingredients"] == [{"rxcui": "29046", "name": "lisinopril"}]

    @pytest.mark.asyncio
    async def test_parses_drug_classes(self):
        url_map = {
            "related.json": _make_mock_response(_rxnorm_ingredients_response([])),
            "byRxcui.json": _make_mock_response(_rxclass_response([
                {"class_name": "ACE INHIBITORS", "class_type": "VA", "rela": "has_VAClass"},
            ])),
            "api.fda.gov": _make_mock_response(
                _fda_label_response(drug_interactions=["text"])
            ),
        }
        client = _make_mock_client(url_map)

        with patch("app.tools.drug_safety.httpx.AsyncClient", return_value=client):
            from app.tools.drug_safety import get_drug_safety_info
            result = await get_drug_safety_info("lisinopril", "314076")

        assert len(result["drug_classes"]) == 1
        assert result["drug_classes"][0]["class_name"] == "ACE INHIBITORS"
        assert result["drug_classes"][0]["class_type"] == "VA"

    @pytest.mark.asyncio
    async def test_parses_all_fda_fields(self):
        url_map = {
            "related.json": _make_mock_response(_rxnorm_ingredients_response([])),
            "byRxcui.json": _make_mock_response(_rxclass_response([])),
            "api.fda.gov": _make_mock_response(_fda_label_response(
                drug_interactions=["Diuretics: increased risk"],
                contraindications=["Angioedema"],
                warnings_and_cautions=["Monitor renal function"],
                boxed_warning=["WARNING: FETAL TOXICITY"],
            )),
        }
        client = _make_mock_client(url_map)

        with patch("app.tools.drug_safety.httpx.AsyncClient", return_value=client):
            from app.tools.drug_safety import get_drug_safety_info
            result = await get_drug_safety_info("lisinopril", "314076")

        assert result["drug_interactions"] == ["Diuretics: increased risk"]
        assert result["contraindications"] == ["Angioedema"]
        assert result["warnings_and_cautions"] == ["Monitor renal function"]
        assert result["boxed_warning"] == ["WARNING: FETAL TOXICITY"]

    @pytest.mark.asyncio
    async def test_fda_fallback_on_missing_interactions(self):
        """Primary returns label without drug_interactions → fallback fires."""
        call_count = 0

        async def fda_dispatcher(url, **kwargs):
            nonlocal call_count
            if "api.fda.gov" in str(url):
                call_count += 1
                if call_count == 1:
                    # Primary: no drug_interactions
                    return _make_mock_response({"results": [{"contraindications": ["X"]}]})
                else:
                    # Fallback: has drug_interactions
                    return _make_mock_response(_fda_label_response(
                        drug_interactions=["Fallback interaction"],
                    ))
            elif "related.json" in str(url):
                return _make_mock_response(_rxnorm_ingredients_response([]))
            elif "byRxcui.json" in str(url):
                return _make_mock_response(_rxclass_response([]))
            raise httpx.HTTPError(f"Unexpected: {url}")

        client = AsyncMock()
        client.get.side_effect = fda_dispatcher
        client.__aenter__.return_value = client
        client.__aexit__.return_value = False

        with patch("app.tools.drug_safety.httpx.AsyncClient", return_value=client):
            from app.tools.drug_safety import get_drug_safety_info
            result = await get_drug_safety_info("lisinopril", "314076")

        assert call_count == 2
        assert result["drug_interactions"] == ["Fallback interaction"]

    @pytest.mark.asyncio
    async def test_fda_fallback_on_404(self):
        """Primary returns 404 → fallback fires."""
        call_count = 0

        async def fda_dispatcher(url, **kwargs):
            nonlocal call_count
            if "api.fda.gov" in str(url):
                call_count += 1
                if call_count == 1:
                    return _make_mock_response({}, status_code=404)
                else:
                    return _make_mock_response(_fda_label_response(
                        drug_interactions=["Found via fallback"],
                    ))
            elif "related.json" in str(url):
                return _make_mock_response(_rxnorm_ingredients_response([]))
            elif "byRxcui.json" in str(url):
                return _make_mock_response(_rxclass_response([]))
            raise httpx.HTTPError(f"Unexpected: {url}")

        client = AsyncMock()
        client.get.side_effect = fda_dispatcher
        client.__aenter__.return_value = client
        client.__aexit__.return_value = False

        with patch("app.tools.drug_safety.httpx.AsyncClient", return_value=client):
            from app.tools.drug_safety import get_drug_safety_info
            result = await get_drug_safety_info("lisinopril", "314076")

        assert call_count == 2
        assert result["drug_interactions"] == ["Found via fallback"]

    @pytest.mark.asyncio
    async def test_invalid_rxcui_returns_empties(self):
        """Invalid rxcui: RxNorm returns empty groups, OpenFDA 404s."""
        async def all_empty(url, **kwargs):
            if "related.json" in str(url):
                return _make_mock_response(
                    _rxnorm_ingredients_response([])
                )
            elif "byRxcui.json" in str(url):
                return _make_mock_response({})
            elif "api.fda.gov" in str(url):
                return _make_mock_response({}, status_code=404)
            raise httpx.HTTPError(f"Unexpected: {url}")

        client = AsyncMock()
        client.get.side_effect = all_empty
        client.__aenter__.return_value = client
        client.__aexit__.return_value = False

        with patch("app.tools.drug_safety.httpx.AsyncClient", return_value=client):
            from app.tools.drug_safety import get_drug_safety_info
            result = await get_drug_safety_info("fakedrug", "0000000")

        assert result["ingredients"] == []
        assert result["drug_classes"] == []
        assert result["drug_interactions"] == []
        assert result["contraindications"] == []
        assert result["warnings_and_cautions"] == []
        assert result["boxed_warning"] == []

    @pytest.mark.asyncio
    async def test_partial_failure_rxnorm_down(self):
        """RxNorm fails but OpenFDA succeeds."""
        async def rxnorm_fails(url, **kwargs):
            if "rxnav.nlm.nih.gov" in str(url):
                raise httpx.ConnectError("Connection refused")
            elif "api.fda.gov" in str(url):
                return _make_mock_response(_fda_label_response(
                    drug_interactions=["Still works"],
                ))
            raise httpx.HTTPError(f"Unexpected: {url}")

        client = AsyncMock()
        client.get.side_effect = rxnorm_fails
        client.__aenter__.return_value = client
        client.__aexit__.return_value = False

        with patch("app.tools.drug_safety.httpx.AsyncClient", return_value=client):
            from app.tools.drug_safety import get_drug_safety_info
            result = await get_drug_safety_info("lisinopril", "314076")

        assert result["ingredients"] == []
        assert result["drug_classes"] == []
        assert result["drug_interactions"] == ["Still works"]

    @pytest.mark.asyncio
    async def test_partial_failure_fda_down(self):
        """OpenFDA fails but RxNorm succeeds."""
        async def fda_fails(url, **kwargs):
            if "related.json" in str(url):
                return _make_mock_response(
                    _rxnorm_ingredients_response([{"rxcui": "29046", "name": "lisinopril"}])
                )
            elif "byRxcui.json" in str(url):
                return _make_mock_response(_rxclass_response([
                    {"class_name": "ACE INHIBITORS", "class_type": "VA"},
                ]))
            elif "api.fda.gov" in str(url):
                raise httpx.ConnectError("Connection refused")
            raise httpx.HTTPError(f"Unexpected: {url}")

        client = AsyncMock()
        client.get.side_effect = fda_fails
        client.__aenter__.return_value = client
        client.__aexit__.return_value = False

        with patch("app.tools.drug_safety.httpx.AsyncClient", return_value=client):
            from app.tools.drug_safety import get_drug_safety_info
            result = await get_drug_safety_info("lisinopril", "314076")

        assert len(result["ingredients"]) == 1
        assert len(result["drug_classes"]) == 1
        assert result["drug_interactions"] == []

    @pytest.mark.asyncio
    async def test_return_shape_has_all_keys(self):
        url_map = {
            "related.json": _make_mock_response(_rxnorm_ingredients_response([])),
            "byRxcui.json": _make_mock_response(_rxclass_response([])),
            "api.fda.gov": _make_mock_response({"results": [{}]}),
        }
        client = _make_mock_client(url_map)

        with patch("app.tools.drug_safety.httpx.AsyncClient", return_value=client):
            from app.tools.drug_safety import get_drug_safety_info
            result = await get_drug_safety_info("test", "12345")

        expected_keys = {
            "ingredients", "drug_classes", "drug_interactions",
            "contraindications", "warnings_and_cautions", "boxed_warning",
        }
        assert set(result.keys()) == expected_keys


# ---------------------------------------------------------------------------
# Tests — _fetch_fda_label
# ---------------------------------------------------------------------------

class TestFetchFdaLabel:
    @pytest.mark.asyncio
    async def test_primary_hit(self):
        """Primary search returns label with drug_interactions."""
        client = AsyncMock()
        client.get.return_value = _make_mock_response(_fda_label_response(
            drug_interactions=["Primary result"],
        ))

        from app.tools.drug_safety import _fetch_fda_label
        result = await _fetch_fda_label(client, "314076", "lisinopril")

        assert result is not None
        assert result["drug_interactions"] == ["Primary result"]
        # Should only make one call (primary hit, no fallback)
        assert client.get.call_count == 1

    @pytest.mark.asyncio
    async def test_fallback_triggers(self):
        """Primary returns no drug_interactions → fallback called."""
        call_count = 0

        async def side_effect(url, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return _make_mock_response({"results": [{"contraindications": ["X"]}]})
            else:
                return _make_mock_response(_fda_label_response(
                    drug_interactions=["Fallback hit"],
                ))

        client = AsyncMock()
        client.get.side_effect = side_effect

        from app.tools.drug_safety import _fetch_fda_label
        result = await _fetch_fda_label(client, "314076", "lisinopril")

        assert result is not None
        assert result["drug_interactions"] == ["Fallback hit"]
        assert call_count == 2

    @pytest.mark.asyncio
    async def test_both_fail(self):
        """Both primary and fallback return 404."""
        resp_404 = _make_mock_response({}, status_code=404)
        client = AsyncMock()
        client.get.return_value = resp_404

        from app.tools.drug_safety import _fetch_fda_label
        result = await _fetch_fda_label(client, "0000000", "fakedrug")

        assert result is None


# ---------------------------------------------------------------------------
# Tests — API call URLs
# ---------------------------------------------------------------------------

class TestGetDrugSafetyInfoApiCalls:
    @pytest.mark.asyncio
    async def test_rxnorm_ingredients_url(self):
        url_map = {
            "related.json": _make_mock_response(_rxnorm_ingredients_response([])),
            "byRxcui.json": _make_mock_response(_rxclass_response([])),
            "api.fda.gov": _make_mock_response(
                _fda_label_response(drug_interactions=["x"])
            ),
        }
        client = _make_mock_client(url_map)

        with patch("app.tools.drug_safety.httpx.AsyncClient", return_value=client):
            from app.tools.drug_safety import get_drug_safety_info
            await get_drug_safety_info("lisinopril", "314076")

        # Find the RxNorm ingredients call
        calls = client.get.call_args_list
        ingredients_call = [c for c in calls if "related.json" in str(c)]
        assert len(ingredients_call) == 1
        url = str(ingredients_call[0])
        assert "314076" in url

    @pytest.mark.asyncio
    async def test_rxclass_url(self):
        url_map = {
            "related.json": _make_mock_response(_rxnorm_ingredients_response([])),
            "byRxcui.json": _make_mock_response(_rxclass_response([])),
            "api.fda.gov": _make_mock_response(
                _fda_label_response(drug_interactions=["x"])
            ),
        }
        client = _make_mock_client(url_map)

        with patch("app.tools.drug_safety.httpx.AsyncClient", return_value=client):
            from app.tools.drug_safety import get_drug_safety_info
            await get_drug_safety_info("lisinopril", "314076")

        calls = client.get.call_args_list
        class_call = [c for c in calls if "byRxcui" in str(c)]
        assert len(class_call) == 1
        assert "314076" in str(class_call[0])

    @pytest.mark.asyncio
    async def test_fda_primary_url(self):
        url_map = {
            "related.json": _make_mock_response(_rxnorm_ingredients_response([])),
            "byRxcui.json": _make_mock_response(_rxclass_response([])),
            "api.fda.gov": _make_mock_response(
                _fda_label_response(drug_interactions=["x"])
            ),
        }
        client = _make_mock_client(url_map)

        with patch("app.tools.drug_safety.httpx.AsyncClient", return_value=client):
            from app.tools.drug_safety import get_drug_safety_info
            await get_drug_safety_info("lisinopril", "314076")

        calls = client.get.call_args_list
        fda_call = [c for c in calls if "api.fda.gov" in str(c)]
        assert len(fda_call) >= 1
        assert "314076" in str(fda_call[0])
