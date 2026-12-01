from .evidence import STOPPED, merge_coupon_evidence
from .fitting import PressureModel
from .grades import is_evidence, partition
from .press_sheet import press_sheet, recommend


def analyze(rows, parameter):
    training_rows, holdout_rows, candidates = partition(rows)
    train_evidence, train_conflicts = _collect(training_rows)
    hold_evidence, hold_conflicts = _collect(holdout_rows)
    conflicts = train_conflicts + hold_conflicts
    if conflicts:
        listed = "；".join(
            f"{item['sample_id']}（{'；'.join(item['reasons'])}）" for item in conflicts
        )
        raise ValueError(f"以下试片的补测记录相互矛盾，已单独待查，解决前不得重训：{listed}。")

    model = PressureModel(train_evidence)
    metrics = model.evaluate(list(hold_evidence.values()))
    output = []
    for row in candidates:
        gap = model.outside(row)
        if gap:
            output.append(recommend(row, None, gap, parameter))
        else:
            output.append(recommend(row, model.predict(row), "", parameter, band=model.band(row)))
    sheet = press_sheet(output)
    routed = {decision: sum(1 for row in output if row["decision"] == decision)
              for decision in ("安排样框预压", "转补测", "换背衬或扩大垫面", "补做试片")}
    return {
        "summary": (
            f"{len(output)} 个待压展框：{routed['安排样框预压']} 个可排台架预压，"
            f"{routed['转补测']} 个转补测，{routed['换背衬或扩大垫面']} 个需换背衬或扩大垫面，"
            f"{routed['补做试片']} 个超历史范围。"
        ),
        "rows": sheet["rows"], "metrics": metrics + [
            {"label": "训练中以压痕限值停机压强为严格下限的试片", "value": model.floor_coupons},
        ],
        "conflicts": conflicts,
        "notes": [
            "补测记录按批乱序归并：各次记录支持的压强范围取交集，交集为空或实测互不一致的试片单独待查；"
            "相同记录去重，中断后重投同一批次不会重复加权。",
            "压痕限值仍滑的试片保留在训练中，停机压强作为严格下限；已停滑试片仍采用实测停滑压强。",
            "岭回归按试片去重后以覆盖批次数加权；点估计加预留并向上取 0.1 kPa，残差 80% 置信带上沿超出"
            "压痕限值的样框转补测，分流依据逐行写明。",
            "力值用于样框台架，按垫片有效接触面积计算，展件装框由人工复验。",
        ],
    }


def _collect(split_rows):
    """合并同一 split 的补测批次与历史行，历史行按单批实测证据处理。"""
    normalized = []
    for row in split_rows:
        if is_evidence(row):
            normalized.append(row)
        elif row.get("slip_stop_kpa") is not None:
            normalized.append({**row, "record_type": STOPPED, "batch_no": row.get("batch_no") or "历史记录"})
    return merge_coupon_evidence(normalized)
