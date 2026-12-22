"""Reference subset of IRDAI non-payable items and sample PPN package tariffs.

Note: Reference demo data only. Production hospital deployments must import the
hospital's signed insurer PPN/GIPSA rate sheet and current IRDAI schedule.
"""

from __future__ import annotations

from dataclasses import dataclass

from claimshield.models import LineCategory

# Representative IRDAI Guidelines on Standardization (List I — optional/non-medical items)
NON_PAYABLE_KEYWORDS: dict[str, tuple[str, bool]] = {
    # keyword -> (clause_ref, recoverable_if_consumables_rider)
    "toiletries": ("IRDAI List-I #16", True),
    "toothbrush": ("IRDAI List-I #16", True),
    "baby food": ("IRDAI List-I #2", False),
    "attendant food": ("IRDAI List-I #1", False),
    "guest meal": ("IRDAI List-I #1", False),
    "mineral water": ("IRDAI List-I #22", False),
    "registration fee": ("IRDAI List-I #55", False),
    "admission charge": ("IRDAI List-I #55", False),
    "file charge": ("IRDAI List-I #56", False),
    "documentation fee": ("IRDAI List-I #56", False),
    "medical record": ("IRDAI List-I #56", False),
    "thermometer": ("IRDAI List-I #45", True),
    "diaper": ("IRDAI List-I #19", True),
    "sanitary pad": ("IRDAI List-I #19", True),
    "tissue box": ("IRDAI List-I #21", True),
    "hand sanitizer": ("IRDAI List-I #34", True),
    "ppe kit": ("IRDAI List-I #39", True),
    "gown": ("IRDAI List-I #18", True),
    "bedsheet": ("IRDAI List-I #18", True),
    "slippers": ("IRDAI List-I #20", False),
    "hot water bag": ("IRDAI List-I #44", False),
    "luxury surcharge": ("Policy Tariff Exclusion", False),
    "telephone": ("IRDAI List-I #50", False),
    "tv charge": ("IRDAI List-I #50", False),
}


@dataclass(frozen=True)
class PPNPackageRule:
    code: str
    display_name: str
    ceiling_inr: float
    bundled_categories: frozenset[LineCategory]


# Sample PPN/GIPSA reference package ceilings (Tier-2 city illustrative figures)
PPN_PACKAGES: dict[str, PPNPackageRule] = {
    "PPN-TKR-UNI": PPNPackageRule(
        code="PPN-TKR-UNI",
        display_name="Unilateral Total Knee Replacement",
        ceiling_inr=195_000.0,
        bundled_categories=frozenset(
            {LineCategory.SURGEON, LineCategory.ANESTHESIA, LineCategory.OT, LineCategory.NURSING}
        ),
    ),
    "PPN-CABG": PPNPackageRule(
        code="PPN-CABG",
        display_name="Coronary Artery Bypass Graft",
        ceiling_inr=285_000.0,
        bundled_categories=frozenset(
            {LineCategory.SURGEON, LineCategory.ANESTHESIA, LineCategory.OT, LineCategory.NURSING}
        ),
    ),
    "PPN-LAP-CHOL": PPNPackageRule(
        code="PPN-LAP-CHOL",
        display_name="Laparoscopic Cholecystectomy",
        ceiling_inr=62_000.0,
        bundled_categories=frozenset(
            {LineCategory.SURGEON, LineCategory.ANESTHESIA, LineCategory.OT, LineCategory.NURSING}
        ),
    ),
    "PPN-CATARACT": PPNPackageRule(
        code="PPN-CATARACT",
        display_name="Phaco Cataract with IOL",
        ceiling_inr=28_000.0,
        bundled_categories=frozenset(
            {LineCategory.SURGEON, LineCategory.ANESTHESIA, LineCategory.OT, LineCategory.NURSING}
        ),
    ),
    "PPN-ANGIOPLASTY": PPNPackageRule(
        code="PPN-ANGIOPLASTY",
        display_name="PTCA Single-Stent Angioplasty (excl. stent)",
        ceiling_inr=135_000.0,
        bundled_categories=frozenset(
            {LineCategory.SURGEON, LineCategory.ANESTHESIA, LineCategory.OT, LineCategory.NURSING}
        ),
    ),
}

# Associate medical expenses affected by room-rent proportionate deduction.
# Explicitly EXCLUDES pharmacy, consumables, fixed-MRP implants/stents, and ICU.
ASSOCIATE_PROP_CATEGORIES: frozenset[LineCategory] = frozenset(
    {
        LineCategory.SURGEON,
        LineCategory.ANESTHESIA,
        LineCategory.OT,
        LineCategory.NURSING,
        LineCategory.DIAGNOSTICS,
    }
)
