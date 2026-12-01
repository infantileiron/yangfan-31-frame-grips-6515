from random import Random

from .grades import GRADES

STEP_KPA = (0, 0.6, 4.5, 5.1)


def demo_rows():
    rng = Random(291131)
    rows = []
    # 每 9 条安排一个压痕限值仍滑试片：只记录停机压强（严格下限），不臆测真实停滑值。
    floor_every = 9
    for stage, marker, count in (("训练", "T", 104), ("留出", "H", 32)):
        for index in range(count):
            grade = index % 4
            load = 35 if index == 0 else 175 if index == 1 else rng.randint(35, 175)
            thickness = 0.4 if index == 0 else 2.1 if index == 1 else round(rng.uniform(0.4, 2.1), 2)
            pressure = 1.0 + 0.025 * load + 0.7 * thickness + STEP_KPA[grade] + rng.gauss(0, 0.15)
            sliding = index % floor_every == floor_every - 1
            if sliding:
                limit = max(4.0, round(pressure - rng.uniform(0.4, 0.9), 1))
                pressure = round(min(limit, round(pressure - rng.uniform(0.2, 0.5), 2)), 2)
                record_type = "压痕限值仍滑"
            else:
                limit = 15
                pressure = round(pressure, 2)
                record_type = "实测停滑"
            rows.append(sample(f"BY-{marker}{index + 1:03}", stage, f"旧框-{index % 12 + 1:02}",
                               grade, load, thickness, limit, 2.5, 4, pressure, record_type))
    pending = [
        # 编号, 背衬档, 载荷, 厚度, 压痕限值, 单垫面积, 垫数
        ("蓝经标样", 0, 70, 0.9, 7.0, 2.5, 4),
        ("密绒边样", 2, 130, 1.6, 8.0, 3.2, 6),
        ("双层覆样", 3, 130, 2.9, 14.5, 2.0, 4),
        ("浅锦长样", 1, 100, 1.3, 8.5, 3.0, 4),
        ("暗花短样", 3, 68, 1.4, 11.5, 1.5, 6),
    ]
    for index, values in enumerate(pending, 1):
        rows.append(sample(f"BY-P{index:02}", "待压", *values, None, None))
    return rows


def sample(sample_id, stage, frame, grade, load, thickness, limit, pad_area, pad_count, pressure, record_type):
    return {
        "sample_id": sample_id, "split": stage, "frame": frame,
        "backing_grade": GRADES[grade], "coupon_load_g": load, "fabric_mm": thickness,
        "surface_limit_kpa": limit, "pad_area_cm2": pad_area,
        "pad_count": pad_count, "slip_stop_kpa": pressure,
        "record_type": record_type, "batch_no": None,
    }
