from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.business.evidence import merge_coupon_evidence, validate_evidence_rows
from src.business.profile import PROFILE
from src.config.settings import Session
from src.models.evidence import EvidenceBatch
from src.schemas.resources import evidence_batch_view, evidence_merge_view
from src.services.audit import record
from src.utils.csv_data import digest, parse_csv


def _load_batch(db, batch_id):
    batch = db.get(EvidenceBatch, batch_id)
    if batch is None:
        raise HTTPException(404, "补测批次不存在。")
    return batch


def list_batches():
    with Session() as db:
        batches = db.scalars(select(EvidenceBatch).order_by(EvidenceBatch.created_at.desc(), EvidenceBatch.id.desc()))
        return [evidence_batch_view(batch) for batch in batches]


def batch_details(batch_id):
    with Session() as db:
        return evidence_batch_view(_load_batch(db, batch_id), include_rows=True)


def ingest_batch(name, contents, author):
    try:
        rows = parse_csv(contents, PROFILE["evidence_columns"], allow_duplicate_ids=True)
        validate_evidence_rows(rows)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    checksum = digest(rows)
    with Session.begin() as db:
        existing = db.scalar(select(EvidenceBatch).where(EvidenceBatch.checksum == checksum))
        if existing is not None:
            return evidence_batch_view(existing), False
        batch = EvidenceBatch(batch_no=name, checksum=checksum, rows=rows, author=author)
        try:
            with db.begin_nested():
                db.add(batch)
                db.flush()
        except IntegrityError:
            existing = db.scalar(
                select(EvidenceBatch).where(EvidenceBatch.checksum == checksum).with_for_update()
            )
            if existing is None:
                raise
            return evidence_batch_view(existing), False
        record(db, author, "evidence_batch_imported", batch.id)
        return evidence_batch_view(batch), True


def merged(batch_ids=None):
    with Session() as db:
        statement = select(EvidenceBatch).order_by(EvidenceBatch.created_at, EvidenceBatch.id)
        if batch_ids:
            if len(batch_ids) != len(set(batch_ids)):
                raise HTTPException(422, "批次编号包含重复项。")
            statement = statement.where(EvidenceBatch.id.in_(batch_ids))
        batches = list(db.scalars(statement))
        if batch_ids and len(batches) != len(batch_ids):
            raise HTTPException(404, "部分补测批次不存在。")
        if not batches:
            raise HTTPException(422, "没有可归并的补测批次。")
        rows = [row for batch in batches for row in batch.rows]
    evidence, conflicts = merge_coupon_evidence(rows)
    return evidence_merge_view(batches, evidence, conflicts)
