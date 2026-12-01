from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP


def tenth_up(value):
    return float(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_CEILING))


def recommend(row, estimate, gap, buffer_kpa, band=None, evidence_info=None):
    limit = row["surface_limit_kpa"]
    band_lo, band_hi = band if band is not None else (None, None)
    proposed = tenth_up(Decimal(str(estimate)) + Decimal(str(buffer_kpa))) if estimate is not None else None
    upper = tenth_up(Decimal(str(band_hi)) + Decimal(str(buffer_kpa))) if band_hi is not None else None
    lower = tenth_up(Decimal(str(band_lo)) + Decimal(str(buffer_kpa))) if band_lo is not None else None
    info = evidence_info or {}
    if gap:
        decision = "补做试片"
        reason = f"{gap}超历史范围，模型无可靠证据"
        basis = "超出训练证据覆盖的载荷或厚度范围，不做停滑预测。"
    elif upper > limit:
        # 点估计是置信带的中心，带上沿超限时限值内拿不准能否停滑：
        # 点估计本身超限说明必须改工艺，否则转补测在限值附近再取证据。
        if proposed > limit:
            decision = "换背衬或扩大垫面"
            reason = f"点估计加预留 {proposed:g} kPa 已超过压痕限值 {limit:g} kPa"
            basis = (
                f"点估计 {estimate:g} kPa 加预留后 {proposed:g} kPa 高于压痕限值 {limit:g} kPa，"
                "限值内无法给出安全预压力，需降低单位面积压强。"
            )
        else:
            decision = "转补测"
            reason = f"预压置信带上沿 {upper:g} kPa 超过压痕限值 {limit:g} kPa，限值内拿不准能否停滑"
            basis = (
                f"点估计 {estimate:g} kPa，加预留后 {proposed:g} kPa；80% 残差带 {band_lo:g}–{band_hi:g} kPa，"
                f"上沿加预留后 {upper:g} kPa 已高于压痕限值，需在限值附近补测试片确认能否停滑。"
            )
    else:
        decision = "安排样框预压"
        reason = "建议预压及置信带上沿均落在压痕限值内"
        basis = (
            f"点估计 {estimate:g} kPa，加预留后 {proposed:g} kPa；80% 残差带 {band_lo:g}–{band_hi:g} kPa，"
            f"上沿加预留 {upper:g} kPa 不超过压痕限值 {limit:g} kPa。"
        )
    area_cm2 = row["pad_area_cm2"] * int(row["pad_count"])
    # 1 kPa applied to 1 cm² equals 0.1 N.
    force = round(proposed * area_cm2 * 0.1, 2) if decision == "安排样框预压" else None
    return {
        "sample_id": row["sample_id"], "frame": row["frame"], "backing_grade": row["backing_grade"],
        "load_g": row["coupon_load_g"], "surface_limit_kpa": limit,
        "stop_prediction_kpa": round(estimate, 3) if estimate is not None else None,
        "confidence_band_low_kpa": band_lo, "confidence_band_high_kpa": band_hi,
        "prepress_band_low_kpa": lower, "prepress_band_high_kpa": upper,
        "proposed_kpa": proposed, "pad_count": int(row["pad_count"]),
        "total_pad_area_cm2": round(area_cm2, 4),
        "trial_force_n": force, "decision": decision, "reason": reason,
        "evidence_basis": info.get("basis", basis),
    }


def press_sheet(rows):
    rows = sorted(rows, key=lambda row: (row["frame"], row["sample_id"]))
    bench_setup = [
        {
            "sample_id": row["sample_id"], "frame": row["frame"],
            "loads_n": staged_loads(row["trial_force_n"]),
            "hold_seconds_per_step": 8,
            "pad_count": row["pad_count"],
        }
        for row in rows if row["trial_force_n"] is not None
    ]
    return {
        "rows": rows, "bench_setup": bench_setup,
        "manual_queue": [{"sample_id": row["sample_id"], "decision": row["decision"], "reason": row["reason"]}
                         for row in rows if row["trial_force_n"] is None],
        "stop_when": (
            "升压过程中织物起皱或达到压痕限值即停止：若已停滑记录当前档作为实测停滑压强；"
            "若达到压痕限值仍滑动也必须停机，把该停机压强作为严格下限登记，不得继续升压或外推。"
        ),
    }


def staged_loads(total_newtons):
    force = Decimal(str(total_newtons))
    return [
        float((force * step).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        for step in (Decimal("0.5"), Decimal("0.75"), Decimal("1"))
    ]
