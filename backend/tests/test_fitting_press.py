from random import Random

import pytest

from src.business.algorithm import analyze
from src.business.demo import demo_rows
from src.business.evidence import SLIDING, STOPPED
from src.business.profile import PROFILE
from src.business.press_sheet import press_sheet
from src.utils.csv_data import parse_csv, render_csv

STEP_KPA = (0, 0.6, 4.5, 5.1)


def make_rows(seed=77):
    rng = Random(seed)
    rows = []
    for stage, marker, count in (("训练", "T", 48), ("留出", "H", 16)):
        for index in range(count):
            grade = index % 4
            load = rng.randint(35, 175)
            thickness = round(rng.uniform(0.4, 2.1), 2)
            pressure = 1.0 + 0.025 * load + 0.7 * thickness + STEP_KPA[grade] + rng.gauss(0, 0.1)
            rows.append(history(f"{marker}{index}", stage, grade, load, thickness, round(pressure, 2)))
    candidates = [
        ("P1", 0, 70, 0.9, 20.0),   # 宽裕限值：应可预压
        ("P2", 2, 130, 1.6, 5.0),   # 紧限值：带或点估计超限
        ("P3", 3, 130, 4.8, 20.0),  # 厚度超训练范围
    ]
    for sample_id, grade, load, thickness, limit in candidates:
        rows.append({
            "sample_id": sample_id, "split": "待压", "frame": sample_id,
            "backing_grade": ("裸背", "薄衬", "中衬", "厚衬")[grade],
            "coupon_load_g": load, "fabric_mm": thickness, "surface_limit_kpa": limit,
            "pad_area_cm2": 2.5, "pad_count": 4, "slip_stop_kpa": None,
            "record_type": None, "batch_no": None,
        })
    return rows


def history(sample_id, stage, grade, load, thickness, pressure):
    return {
        "sample_id": sample_id, "split": stage, "frame": f"框-{sample_id}",
        "backing_grade": ("裸背", "薄衬", "中衬", "厚衬")[grade],
        "coupon_load_g": load, "fabric_mm": thickness, "surface_limit_kpa": 15.0,
        "pad_area_cm2": 2.5, "pad_count": 4, "slip_stop_kpa": pressure,
        "record_type": STOPPED, "batch_no": "B0",
    }


def round_trip(rows, allow_duplicates=False):
    keys = [column["key"] for column in PROFILE["columns"]]
    return parse_csv(render_csv(rows, keys), PROFILE["columns"], allow_duplicate_ids=allow_duplicates)


def test_floor_coupon_is_retained_as_strict_lower_bound():
    rows = make_rows()
    # 把一条训练试片改成压痕限值仍滑：停机压强低于其原本会停滑的真值
    target = next(row for row in rows if row["sample_id"] == "T8")
    target["record_type"] = SLIDING
    target["surface_limit_kpa"] = 4.0
    target["slip_stop_kpa"] = 4.0
    result = analyze(round_trip(rows), 0.8)
    floor_metric = next(m for m in result["metrics"] if "压痕限值停机压强为严格下限" in m["label"])
    assert floor_metric["value"] == 1
    training_metric = next(m for m in result["metrics"] if "去重后训练试片数" in m["label"])
    assert training_metric["value"] == 48


def test_duplicate_batch_records_weight_once_per_coupon_and_retry_is_stable():
    rows = make_rows()
    extra = []
    for row in rows:
        if row["split"] == "训练" and row["sample_id"] in {"T1", "T2", "T3"}:
            repeat = dict(row)
            repeat["batch_no"] = "B1"
            extra.append(repeat)
    first = analyze(round_trip(rows + extra, allow_duplicates=True), 0.8)
    # 模拟中断后整批重投：完全相同的记录再次送达
    retried = analyze(round_trip(rows + extra + extra, allow_duplicates=True), 0.8)
    assert first["rows"] == retried["rows"]
    assert first["metrics"] == retried["metrics"]
    weight = next(m for m in first["metrics"] if "权重合计" in m["label"])["value"]
    assert weight == 48 + 3  # 48 个去重试片，其中 3 个覆盖两个批次


def test_conflicting_coupon_blocks_run_with_diagnosis():
    rows = make_rows()
    target = next(row for row in rows if row["sample_id"] == "T5")
    conflict = dict(target)
    conflict["batch_no"] = "B9"
    conflict["slip_stop_kpa"] = target["slip_stop_kpa"] + 2.0
    with pytest.raises(ValueError, match="T5"):
        analyze(round_trip(rows + [conflict], allow_duplicates=True), 0.8)


def test_candidate_routing_keeps_uncertain_in_limit_out_for_retest():
    result = analyze(round_trip(make_rows()), 0.8)
    decisions = {row["sample_id"]: row for row in result["rows"]}
    assert decisions["P1"]["decision"] == "安排样框预压"
    assert decisions["P1"]["trial_force_n"] is not None
    assert decisions["P3"]["decision"] == "补做试片"
    assert decisions["P3"]["trial_force_n"] is None
    assert decisions["P2"]["decision"] in {"转补测", "换背衬或扩大垫面"}
    assert decisions["P2"]["trial_force_n"] is None
    assert decisions["P2"]["evidence_basis"]
    sheet = press_sheet(result["rows"])
    assert sheet["manual_queue"]
    assert "压痕限值" in sheet["stop_when"]


def test_demo_dataset_runs_and_exports_all_result_columns():
    rows = round_trip(demo_rows())
    result = analyze(rows, 0.8)
    keys = [column["key"] for column in PROFILE["result_columns"]]
    for row in result["rows"]:
        assert set(keys).issubset(row)
    sheet = press_sheet(result["rows"])
    assert len(sheet["bench_setup"]) >= 1
    queued = {item["sample_id"] for item in sheet["manual_queue"]}
    assert "BY-P03" in queued  # 超历史范围必入补测队列
