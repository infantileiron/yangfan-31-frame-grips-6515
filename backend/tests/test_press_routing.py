from src.business.press_sheet import recommend


def candidate(limit):
    return {
        "sample_id": "F1", "frame": "框-1", "backing_grade": "中衬",
        "coupon_load_g": 120, "fabric_mm": 1.3, "surface_limit_kpa": limit,
        "pad_area_cm2": 2.5, "pad_count": 4,
    }


def test_outside_range_goes_to_new_coupon_queue():
    row = recommend(candidate(20), estimate=None, gap="织物厚度", buffer_kpa=0.8)
    assert row["decision"] == "补做试片"
    assert row["trial_force_n"] is None
    assert row["proposed_kpa"] is None


def test_band_inside_limit_schedules_prepress_with_force():
    # 带上沿加预留 10.1 kPa，限值 12 kPa：可排预压
    row = recommend(candidate(12), estimate=8.0, gap="", buffer_kpa=0.8, band=(7.4, 9.3))
    assert row["decision"] == "安排样框预压"
    assert row["proposed_kpa"] == 8.8
    assert row["trial_force_n"] == round(8.8 * 10 * 0.1, 2)
    assert row["prepress_band_high_kpa"] == 10.1
    assert row["evidence_basis"]


def test_band_crosses_limit_but_point_inside_routes_to_retest():
    # 点估计加预留 8.8 在限值 9 内，但带上沿加预留 10.1 超限：拿不准 -> 转补测
    row = recommend(candidate(9), estimate=8.0, gap="", buffer_kpa=0.8, band=(7.4, 9.3))
    assert row["decision"] == "转补测"
    assert row["trial_force_n"] is None
    assert "拿不准" in row["reason"]


def test_point_above_limit_routes_to_backing_or_pad_change():
    # 点估计加预留 9.8 已超限值 9，带上沿同样超限：改工艺而非补测
    row = recommend(candidate(9), estimate=9.2, gap="", buffer_kpa=0.8, band=(8.6, 9.9))
    assert row["decision"] == "换背衬或扩大垫面"
    assert row["trial_force_n"] is None
