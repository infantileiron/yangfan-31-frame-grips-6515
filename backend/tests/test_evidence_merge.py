import pytest

from src.business.evidence import SLIDING, STOPPED, merge_coupon_evidence, validate_evidence_rows


def row(sample_id, split="训练", pressure=5.0, kind=STOPPED, batch="B1", limit=10.0):
    return {
        "sample_id": sample_id, "split": split, "frame": "旧框-01", "backing_grade": "中衬",
        "coupon_load_g": 100, "fabric_mm": 1.2, "surface_limit_kpa": limit,
        "pad_area_cm2": 2.5, "pad_count": 4, "slip_stop_kpa": pressure,
        "record_type": kind, "batch_no": batch,
    }


def test_observed_coupon_uses_measured_value_single_record():
    evidence, conflicts = merge_coupon_evidence([row("C1", pressure=6.4)])
    assert not conflicts
    entry = evidence["C1"]
    assert entry["status"] == "observed"
    assert entry["target_kpa"] == 6.4
    assert entry["weight"] == 1
    assert entry["supported_range_kpa"] == [0.0, 6.4]


def test_sliding_coupon_keeps_strict_floor_without_inventing_observed_value():
    evidence, conflicts = merge_coupon_evidence([row("C2", pressure=7.0, kind=SLIDING, limit=7.0)])
    entry = evidence["C2"]
    assert entry["status"] == "floor"
    assert entry["floor_kpa"] == 7.0
    assert entry["observed_kpa"] is None
    assert entry["target_kpa"] == 7.0
    assert entry["supported_range_kpa"] == [7.0, None]


def test_out_of_order_batches_intersect_supported_ranges():
    records = [
        row("C3", pressure=6.0, kind=SLIDING, batch="B3"),
        row("C3", pressure=8.2, kind=STOPPED, batch="B1"),
        row("C3", pressure=7.1, kind=SLIDING, batch="B2"),
    ]
    evidence, conflicts = merge_coupon_evidence(list(reversed(records)))
    entry = evidence["C3"]
    assert entry["floor_kpa"] == 7.1
    assert entry["target_kpa"] == 8.2
    assert entry["supported_range_kpa"] == [7.1, 8.2]
    assert entry["weight"] == 3


def test_observed_at_or_below_floor_is_an_empty_intersection_conflict():
    records = [
        row("C4", pressure=7.5, kind=SLIDING, batch="B1", limit=7.5),
        row("C4", pressure=7.5, kind=STOPPED, batch="B2", limit=7.5),
    ]
    evidence, conflicts = merge_coupon_evidence(records)
    assert "C4" not in evidence
    assert conflicts[0]["sample_id"] == "C4"
    assert any("交集为空" in reason for reason in conflicts[0]["reasons"])


def test_two_distinct_observed_values_conflict():
    records = [row("C5", pressure=6.0, batch="B1"), row("C5", pressure=6.8, batch="B2")]
    evidence, conflicts = merge_coupon_evidence(records)
    assert "C5" not in evidence
    assert "不一致" in conflicts[0]["reasons"][0]


def test_retry_of_same_batch_does_not_increase_weight():
    once = [row("C6", pressure=5.5, kind=SLIDING, batch="B1"),
            row("C6", pressure=6.2, kind=STOPPED, batch="B2")]
    retried = once + once + [dict(once[0])]
    evidence_first, conflicts_first = merge_coupon_evidence(once)
    evidence_retry, conflicts_retry = merge_coupon_evidence(retried)
    assert not conflicts_first and not conflicts_retry
    assert evidence_retry["C6"] == evidence_first["C6"]
    assert evidence_retry["C6"]["weight"] == 2
    assert evidence_retry["C6"]["record_count"] == 2


def test_identity_mismatch_across_batches_is_flagged():
    bad = row("C7", batch="B2")
    bad["fabric_mm"] = 2.4
    evidence, conflicts = merge_coupon_evidence([row("C7", batch="B1"), bad])
    assert "C7" not in evidence
    assert any("不一致" in reason for reason in conflicts[0]["reasons"])


def test_validate_rejects_missing_pressure_on_sliding_record():
    bad = row("C8", pressure=None, kind=SLIDING)
    with pytest.raises(ValueError, match="停机压强"):
        validate_evidence_rows([bad])


def test_validate_rejects_pressure_above_surface_limit():
    bad = row("C9", pressure=9.5, kind=SLIDING, limit=8.0)
    with pytest.raises(ValueError, match="压痕限值"):
        validate_evidence_rows([bad])


def test_validate_rejects_pending_split_evidence():
    bad = row("C10", split="待压")
    with pytest.raises(ValueError, match="训练或留出"):
        validate_evidence_rows([bad])
