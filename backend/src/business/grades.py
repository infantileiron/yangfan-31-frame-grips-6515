from collections import Counter

from .evidence import RECORD_TYPES, record_type

GRADES = ("裸背", "薄衬", "中衬", "厚衬")
RANGES = {"coupon_load_g": "挂样载荷", "fabric_mm": "织物厚度"}


def cumulative(level):
    """Each flag records whether the backing reaches a named threshold."""
    index = GRADES.index(level)
    return [int(index >= threshold) for threshold in range(1, len(GRADES))]


def is_evidence(row):
    """带记录类型的行属于补测批次，允许同一试片编号重复出现。"""
    return bool(row.get("record_type"))


def partition(rows):
    stages = {"训练": [], "留出": [], "待压": []}
    for row in rows:
        if row["pad_count"] != int(row["pad_count"]):
            raise ValueError(f"{row['sample_id']} 的防滑垫数量须为整数。")
        if is_evidence(row):
            if record_type(row) not in RECORD_TYPES:
                raise ValueError(f"{row['sample_id']} 的记录类型应为 {' / '.join(RECORD_TYPES)}。")
            if row["split"] not in ("训练", "留出"):
                raise ValueError(f"{row['sample_id']} 的补测记录仅登记训练或留出试片。")
            if record_type(row) == "压痕限值仍滑" and row.get("slip_stop_kpa") is None:
                raise ValueError(f"{row['sample_id']} 标记为压痕限值仍滑，必须填报停机压强。")
            stages[row["split"]].append(row)
            continue
        if (row["split"] == "待压") != (row["slip_stop_kpa"] is None):
            raise ValueError(f"{row['sample_id']} 的停滑压强只应写在历史试样中。")
        stages[row["split"]].append(row)
    training, holdout, candidates = stages.values()
    if not candidates:
        raise ValueError("至少需要 1 个待压展框。")
    _grade_support(training)
    return training, holdout, candidates


def _grade_support(training):
    """按试片编号去重后检查各背衬等级样本量，补测批次不重复计数。"""
    distinct = {}
    for row in training:
        distinct.setdefault(row["sample_id"], row)
    support = Counter(row["backing_grade"] for row in distinct.values())
    sparse = [grade for grade in GRADES if support[grade] < 4]
    if sparse:
        raise ValueError(f"下列背衬等级各需至少 4 个训练试片：{'、'.join(sparse)}。")
    if len(distinct) < 32:
        raise ValueError("至少需要 32 条去重后的训练试片。")
