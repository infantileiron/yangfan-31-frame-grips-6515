from datetime import datetime, timezone


def utc(value: datetime | None):
    return value.replace(tzinfo=timezone.utc).isoformat() if value else None


def dataset_view(dataset, include_rows=False):
    item = {
        "id": dataset.id, "name": dataset.name, "count": len(dataset.rows),
        "checksum": dataset.checksum, "author": dataset.author, "created_at": utc(dataset.created_at),
    }
    if include_rows:
        item["rows"] = dataset.rows
    return item


def run_view(run, include_result=False):
    item = {
        "id": run.id, "dataset_id": run.dataset_id, "label": run.label, "parameter": run.parameter,
        "status": run.status, "error": run.error, "actor": run.actor,
        "created_at": utc(run.created_at), "started_at": utc(run.started_at),
        "finished_at": utc(run.finished_at),
    }
    if include_result:
        item["result"] = run.result
    return item


def review_view(review):
    return {
        "id": review.id, "run_id": review.run_id, "decision": review.decision,
        "samples": review.samples, "note": review.note, "reviewer": review.reviewer,
        "created_at": utc(review.created_at),
    }


def audit_view(event):
    return {"actor": event.actor, "action": event.action, "subject": event.subject, "created_at": utc(event.created_at)}


def evidence_batch_view(batch, include_rows=False):
    item = {
        "id": batch.id, "batch_no": batch.batch_no, "checksum": batch.checksum,
        "record_count": len(batch.rows), "author": batch.author, "created_at": utc(batch.created_at),
    }
    if include_rows:
        item["rows"] = batch.rows
    return item


def evidence_merge_view(batches, evidence, conflicts):
    return {
        "batch_ids": [batch.id for batch in batches],
        "batch_count": len(batches),
        "record_count": sum(len(batch.rows) for batch in batches),
        "coupon_count": len(evidence),
        "floor_coupon_count": sum(1 for entry in evidence.values() if entry["status"] == "floor"),
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
        "evidence": [
            {
                "sample_id": entry["sample_id"],
                "status": entry["status"],
                "status_label": entry["status_label"],
                "target_kpa": entry["target_kpa"],
                "observed_kpa": entry["observed_kpa"],
                "floor_kpa": entry["floor_kpa"],
                "supported_range_kpa": entry["supported_range_kpa"],
                "batches": entry["batches"],
                "weight": entry["weight"],
                "record_count": entry["record_count"],
                "row": entry["row"],
            }
            for entry in sorted(evidence.values(), key=lambda item: item["sample_id"])
        ],
    }
