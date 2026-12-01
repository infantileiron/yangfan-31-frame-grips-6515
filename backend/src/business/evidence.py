"""同一试片多批补测记录的归并。

补测记录按批（``batch_no``）乱序送达，归并与送达顺序无关：

* ``实测停滑`` 记录给出确定的停滑压强；
* ``压痕限值仍滑`` 记录只给出严格下限——升压到该压强（即压痕限值）仍未停滑，
  真实停滑压强严格大于该停机压强；
* 各次记录都支持的压强范围取交集：下限取所有“仍滑”停机压强的最大值，
  上限取实测停滑压强；交集为空或多份实测互不一致时，试片列入矛盾待查。

归并对完全相同的记录去重，因此中断后重投同一批数据不会改变试片权重。
"""
from collections import defaultdict

STOPPED = "实测停滑"
SLIDING = "压痕限值仍滑"
RECORD_TYPES = (STOPPED, SLIDING)

# 同试片各批必须保持一致的属性字段
_IDENTITY_FIELDS = (
    "frame", "backing_grade", "coupon_load_g", "fabric_mm",
    "pad_area_cm2", "pad_count", "surface_limit_kpa",
)


def record_type(row):
    return row.get("record_type") or STOPPED


def batch_no(row):
    return row.get("batch_no") or "默认批"


def _rounded(value):
    return None if value is None else round(float(value), 6)


def merge_coupon_evidence(rows):
    """把可能重复、乱序的试片记录归并为每试片一条证据。

    返回 ``(evidence, conflicts)``：

    * ``evidence``：以 ``sample_id`` 为键，含归并目标压强、严格下限、
      支持压强范围、涉及批次与权重（= 不同批次数）；
    * ``conflicts``：交集为空或记录互相矛盾的试片及其原因，须单独待查，
      不参与训练。
    """
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["sample_id"]].append(row)

    evidence = {}
    conflicts = []
    for sample_id, records in grouped.items():
        deduped = _deduplicate(records)
        identity_conflicts = _identity_mismatches(deduped)
        observed = sorted({
            _rounded(row["slip_stop_kpa"])
            for row in deduped
            if record_type(row) == STOPPED and row.get("slip_stop_kpa") is not None
        })
        sliding_pressures = sorted({
            _rounded(row["slip_stop_kpa"])
            for row in deduped
            if record_type(row) == SLIDING and row.get("slip_stop_kpa") is not None
        })
        missing_pressure = any(
            record_type(row) == SLIDING and row.get("slip_stop_kpa") is None
            for row in deduped
        )
        floor = max(sliding_pressures, default=None)
        batches = sorted({batch_no(row) for row in deduped})

        reasons = list(identity_conflicts)
        if missing_pressure:
            reasons.append("压痕限值仍滑记录缺少停机压强。")
        if len(observed) > 1:
            reasons.append(f"多批实测停滑压强不一致：{'、'.join(_fmt(p) for p in observed)} kPa。")
        if observed and floor is not None and observed[0] <= floor:
            reasons.append(
                f"实测停滑 {_fmt(observed[0])} kPa 不高于限值仍滑停机压强 "
                f"{_fmt(floor)} kPa，支持范围交集为空。"
            )

        if reasons:
            conflicts.append({"sample_id": sample_id, "batches": batches, "reasons": reasons})
            continue
        if not observed and floor is None:
            conflicts.append({
                "sample_id": sample_id, "batches": batches,
                "reasons": ["没有可用的实测停滑压强或限值仍滑停机压强。"],
            })
            continue

        base = dict(deduped[0])
        if observed:
            status = "observed"
            target = observed[-1]
            range_upper = target
        else:
            status = "floor"
            target = floor
            range_upper = None
        base["slip_stop_kpa"] = target
        evidence[sample_id] = {
            "sample_id": sample_id,
            "row": base,
            "status": status,
            "status_label": "实测停滑" if status == "observed" else "停机压强严格下限",
            "target_kpa": target,
            "observed_kpa": observed[-1] if observed else None,
            "floor_kpa": floor,
            "supported_range_kpa": [floor if floor is not None else 0.0, range_upper],
            "batches": batches,
            "weight": len(batches),
            "record_count": len(deduped),
        }
    return evidence, conflicts


def _deduplicate(records):
    """完全相同的记录（含批次号）只保留一条，中断重试不重复计数。"""
    unique = {}
    for row in records:
        key = (
            batch_no(row), record_type(row),
            _rounded(row.get("slip_stop_kpa")),
            _rounded(row["surface_limit_kpa"]),
        )
        unique.setdefault(key, row)
    return list(unique.values())


def _identity_mismatches(records):
    reasons = []
    first = records[0]
    for field in _IDENTITY_FIELDS:
        values = {_rounded(row[field]) if isinstance(row[field], (int, float)) else row[field]
                  for row in records}
        if len(values) > 1:
            reasons.append(f"各批试片属性「{field}」不一致。")
    return reasons


def validate_evidence_rows(rows):
    """补测批次 CSV 的口径校验，归并接口与计算入口共用。"""
    for row in rows:
        kind = record_type(row)
        if kind not in RECORD_TYPES:
            raise ValueError(f"{row['sample_id']} 的记录类型应为 {' / '.join(RECORD_TYPES)}。")
        if row["split"] not in ("训练", "留出"):
            raise ValueError(f"{row['sample_id']} 的补测记录仅登记训练或留出试片。")
        if kind == SLIDING and row.get("slip_stop_kpa") is None:
            raise ValueError(f"{row['sample_id']} 标记为压痕限值仍滑，必须填报停机压强。")
        if kind == SLIDING and row["slip_stop_kpa"] > row["surface_limit_kpa"]:
            raise ValueError(f"{row['sample_id']} 的停机压强不得高于其压痕限值。")


def _fmt(value):
    return f"{value:g}"
