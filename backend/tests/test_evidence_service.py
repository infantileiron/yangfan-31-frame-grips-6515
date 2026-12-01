import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from migrations.bootstrap import migrate
from src.business.profile import PROFILE
from src.models.evidence import EvidenceBatch
from src.services import audit, evidence
from src.utils.csv_data import render_csv

_COLUMNS = PROFILE["evidence_columns"]


def _csv(records):
    return render_csv(records, [column["key"] for column in _COLUMNS])


def _record(sample_id, pressure, kind, batch):
    return {
        "sample_id": sample_id, "split": "训练", "frame": "旧框-01", "backing_grade": "中衬",
        "coupon_load_g": 100, "fabric_mm": 1.2, "surface_limit_kpa": 10.0,
        "pad_area_cm2": 2.5, "pad_count": 4, "slip_stop_kpa": pressure,
        "record_type": kind, "batch_no": batch,
    }


@pytest.fixture()
def sqlite_session(monkeypatch):
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    migrate(engine)
    Session = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(evidence, "Session", Session)
    monkeypatch.setattr(audit, "Session", Session)
    return Session


def test_batch_import_is_idempotent_and_merge_intersects_ranges(sqlite_session):
    first_csv = _csv([
        _record("C1", 6.0, "压痕限值仍滑", "B1"),
        _record("C2", 5.5, "实测停滑", "B1"),
    ])
    view, created = evidence.ingest_batch("补测-01", first_csv, "analyst@demo.local")
    assert created is True
    # 中断后重投同一内容：按哈希去重，不产生新批次、不重复加权
    again, created_again = evidence.ingest_batch("补测-01", first_csv, "analyst@demo.local")
    assert created_again is False
    assert again["id"] == view["id"]

    second_csv = _csv([_record("C1", 7.2, "实测停滑", "B2")])
    view2, created2 = evidence.ingest_batch("补测-02", second_csv, "analyst@demo.local")
    assert created2 is True

    merged = evidence.merged()
    assert merged["batch_count"] == 2
    assert merged["coupon_count"] == 2
    entry = next(item for item in merged["evidence"] if item["sample_id"] == "C1")
    assert entry["floor_kpa"] == 6.0
    assert entry["target_kpa"] == 7.2
    assert entry["weight"] == 2
    assert entry["supported_range_kpa"] == [6.0, 7.2]
    assert merged["conflicts"] == []


def test_merge_reports_conflicting_coupon_separately(sqlite_session):
    evidence.ingest_batch("B1", _csv([_record("C9", 6.0, "实测停滑", "B1")]), "a@demo.local")
    evidence.ingest_batch("B2", _csv([_record("C9", 7.4, "实测停滑", "B2")]), "a@demo.local")
    merged = evidence.merged()
    assert merged["coupon_count"] == 0
    assert merged["conflict_count"] == 1
    assert merged["conflicts"][0]["sample_id"] == "C9"


def test_merge_with_unknown_batch_id_404(sqlite_session):
    with pytest.raises(HTTPException) as exc:
        evidence.merged(["0" * 36])
    assert exc.value.status_code == 404


def test_empty_merge_rejected(sqlite_session):
    with pytest.raises(HTTPException) as exc:
        evidence.merged()
    assert exc.value.status_code == 422
    with sqlite_session() as db:
        assert db.query(EvidenceBatch).count() == 0
