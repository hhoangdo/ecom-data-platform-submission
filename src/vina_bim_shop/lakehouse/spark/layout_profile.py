"""Define the Gold file layouts: the standard one, and one with extra small files to demonstrate compaction."""

from __future__ import annotations


STANDARD_LAYOUT_PROFILE = "standard"
COMPACTION_EVIDENCE_LAYOUT_PROFILE = "compaction-evidence"
COMPACTION_EVIDENCE_BUCKET_COUNT = 2

_COMPACTION_EVIDENCE_TARGETS = {
    "fact_order": ("order_id", "order_date_key"),
    "fact_order_item": ("order_item_id", "order_date_key"),
}


def validate_layout_profile(layout_profile: str) -> str:
    """Return the profile name unchanged, or raise ValueError if it is not supported."""
    if layout_profile not in {STANDARD_LAYOUT_PROFILE, COMPACTION_EVIDENCE_LAYOUT_PROFILE}:
        raise ValueError(f"Unsupported Spark layout profile: {layout_profile!r}")
    return layout_profile


def compaction_evidence_target(table_name: str) -> tuple[str, str] | None:
    """Return the bucketing key and partition column for a table, or None if it keeps the standard layout."""
    return _COMPACTION_EVIDENCE_TARGETS.get(table_name)
