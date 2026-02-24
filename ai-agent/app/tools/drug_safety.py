"""Tools for retrieving drug safety information from RxNorm and OpenFDA."""

import httpx
from langsmith import traceable


@traceable(run_type="tool", name="fetch_fda_label")
async def _fetch_fda_label(
    client: httpx.AsyncClient, rxcui: str, medication_name: str
) -> dict | None:
    """Fetch FDA label data, with fallback to generic name search.

    Primary: search by rxcui.
    Fallback: search by generic_name + require drug_interactions field.
    Returns parsed label dict or None if both fail.
    """
    # Primary search by rxcui
    try:
        resp = await client.get(
            "https://api.fda.gov/drug/label.json",
            params={"search": f"openfda.rxcui:{rxcui}", "limit": "1"},
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
        if results:
            label = results[0]
            if label.get("drug_interactions"):
                return label
            # Got a result but no drug_interactions — try fallback
    except httpx.HTTPStatusError as e:
        if e.response.status_code != 404:
            return None
        # 404 means no results — fall through to fallback
    except httpx.HTTPError:
        return None

    # Fallback: search by generic name with drug_interactions required
    try:
        search = (
            f"openfda.generic_name:{medication_name}"
            "+AND+_exists_:drug_interactions"
        )
        resp = await client.get(
            "https://api.fda.gov/drug/label.json",
            params={"search": search, "limit": "1"},
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
        if results:
            return results[0]
    except httpx.HTTPError:
        pass

    return None


async def get_drug_safety_info(medication_name: str, rxcui: str) -> dict:
    """Retrieve drug safety data from RxNorm and OpenFDA.

    Makes three independent API calls:
    1. RxNorm ingredients lookup
    2. RxClass drug class lookup
    3. OpenFDA label lookup (with fallback)

    Never raises — returns dict with empty lists on failure.
    """
    ingredients: list[dict] = []
    drug_classes: list[dict] = []
    fda_label: dict | None = None

    async with httpx.AsyncClient() as client:
        # 1. RxNorm ingredients
        try:
            resp = await client.get(
                f"https://rxnav.nlm.nih.gov/REST/rxcui/{rxcui}/related.json",
                params={"tty": "IN"},
            )
            resp.raise_for_status()
            data = resp.json()
            for group in data.get("relatedGroup", {}).get("conceptGroup", []):
                for prop in group.get("conceptProperties", []):
                    ingredients.append({
                        "rxcui": prop.get("rxcui", ""),
                        "name": prop.get("name", ""),
                    })
        except httpx.HTTPError:
            pass

        # 2. RxClass drug classes
        try:
            resp = await client.get(
                "https://rxnav.nlm.nih.gov/REST/rxclass/class/byRxcui.json",
                params={"rxcui": rxcui},
            )
            resp.raise_for_status()
            data = resp.json()
            for info in data.get("rxclassDrugInfoList", {}).get("rxclassDrugInfo", []):
                concept = info.get("rxclassMinConceptItem", {})
                drug_classes.append({
                    "class_name": concept.get("className", ""),
                    "class_type": concept.get("classType", ""),
                    "rela": info.get("rela", ""),
                })
        except httpx.HTTPError:
            pass

        # 3. OpenFDA label
        try:
            fda_label = await _fetch_fda_label(client, rxcui, medication_name)
        except httpx.HTTPError:
            pass

    return {
        "ingredients": ingredients,
        "drug_classes": drug_classes,
        "drug_interactions": (fda_label or {}).get("drug_interactions", []),
        "contraindications": (fda_label or {}).get("contraindications", []),
        "warnings_and_cautions": (fda_label or {}).get("warnings_and_cautions", []),
        "boxed_warning": (fda_label or {}).get("boxed_warning", []),
    }
