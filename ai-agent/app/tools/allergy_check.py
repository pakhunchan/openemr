"""Tool for checking drug-allergy conflicts via deterministic matching."""

import httpx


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
