"""Tools for checking drug-allergy conflicts and condition contraindications."""

import asyncio

import httpx
from langsmith import traceable


async def check_drug_allergy_conflicts(
    medications: list[dict], allergies: list[dict]
) -> dict:
    """Check for conflicts between medications and allergies.

    Two-phase deterministic check (no LLM):
    1. Direct name match — case-insensitive substring
    2. Drug class match — RxClass API lookup

    Returns dict with conflicts list and summary counts.
    """
    conflicts: list[dict] = []
    # Track (med_name, allergy_name) pairs that already have a direct match
    direct_matched: set[tuple[str, str]] = set()

    # Phase 1: Direct name match
    for med in medications:
        med_name = med.get("name", "")
        if not med_name:
            continue
        for allergy in allergies:
            allergy_name = allergy.get("name", "")
            if not allergy_name:
                continue
            if allergy_name.lower() in med_name.lower():
                conflicts.append({
                    "medication": med_name,
                    "allergy": allergy_name,
                    "match_type": "direct_name",
                    "confidence": "high",
                })
                direct_matched.add((med_name, allergy_name))

    # Phase 2: Drug class match via RxClass API
    async with httpx.AsyncClient() as client:
        for med in medications:
            med_name = med.get("name", "")
            rxcui = med.get("rxcui", "")
            if not rxcui or not med_name:
                continue

            try:
                resp = await client.get(
                    "https://rxnav.nlm.nih.gov/REST/rxclass/class/byRxcui.json",
                    params={"rxcui": rxcui},
                )
                resp.raise_for_status()
                data = resp.json()
            except httpx.HTTPError:
                continue

            class_names: list[str] = []
            for info in data.get("rxclassDrugInfoList", {}).get("rxclassDrugInfo", []):
                concept = info.get("rxclassMinConceptItem", {})
                cn = concept.get("className", "")
                if cn:
                    class_names.append(cn)

            for allergy in allergies:
                allergy_name = allergy.get("name", "")
                if not allergy_name:
                    continue
                # Skip if direct match already found for this pair
                if (med_name, allergy_name) in direct_matched:
                    continue
                for cn in class_names:
                    if allergy_name.lower() in cn.lower():
                        conflicts.append({
                            "medication": med_name,
                            "allergy": allergy_name,
                            "match_type": "drug_class",
                            "confidence": "medium",
                            "matched_class": cn,
                        })
                        break  # One class match per (med, allergy) pair

    return {
        "conflicts": conflicts,
        "total_conflicts": len(conflicts),
        "medications_checked": len(medications),
        "allergies_checked": len(allergies),
    }


@traceable(run_type="tool", name="check_condition_contraindications")
async def check_condition_contraindications(
    medications: list[dict], conditions: list[dict]
) -> dict:
    """Check if patient conditions conflict with medication contraindications.

    For each medication, fetches the FDA label's contraindications section
    and searches for matches against patient condition names.

    Args:
        medications: list of dicts with keys: name, rxcui
        conditions: list of dicts with keys: name

    Returns:
        dict with conflicts list and summary counts.
    """
    conflicts: list[dict] = []

    condition_names = [c.get("name", "") for c in conditions if c.get("name")]
    if not condition_names:
        return {
            "conflicts": [],
            "medications_checked": len(medications),
            "conditions_checked": 0,
        }

    async with httpx.AsyncClient() as client:

        async def _fetch_contraindications(med: dict) -> tuple[str, list[str] | None]:
            name = med.get("name", "")
            rxcui = med.get("rxcui", "")
            if not rxcui:
                return name, None
            try:
                resp = await client.get(
                    "https://api.fda.gov/drug/label.json",
                    params={"search": f"openfda.rxcui:{rxcui}", "limit": "1"},
                )
                resp.raise_for_status()
                results = resp.json().get("results", [])
                if results:
                    return name, results[0].get("contraindications", [])
            except httpx.HTTPError:
                pass
            return name, None

        results = await asyncio.gather(
            *[_fetch_contraindications(m) for m in medications if m.get("name")]
        )

    for med_name, contraindication_texts in results:
        if contraindication_texts is None:
            continue
        full_text = " ".join(contraindication_texts).lower()
        for cond_name in condition_names:
            # Search for condition keywords in contraindication text
            keywords = _condition_keywords(cond_name)
            for keyword in keywords:
                if keyword in full_text:
                    # Extract snippet around the match
                    idx = full_text.find(keyword)
                    start = max(0, idx - 150)
                    end = min(len(full_text), idx + len(keyword) + 150)
                    snippet = full_text[start:end].strip()
                    if start > 0:
                        snippet = "..." + snippet
                    if end < len(full_text):
                        snippet = snippet + "..."
                    conflicts.append({
                        "medication": med_name,
                        "condition": cond_name,
                        "matched_keyword": keyword,
                        "contraindication_text": snippet,
                        "source": "OpenFDA",
                    })
                    break  # One match per (med, condition) pair

    return {
        "conflicts": conflicts,
        "medications_checked": len(medications),
        "conditions_checked": len(conditions),
    }


def _condition_keywords(condition_name: str) -> list[str]:
    """Extract searchable keywords from a condition name.

    Returns the full lowered name plus individual significant words (>3 chars),
    to increase matching against FDA label text.
    """
    full = condition_name.lower()
    words = [w for w in full.split() if len(w) > 3]
    # Full name first, then individual words
    return [full] + words
