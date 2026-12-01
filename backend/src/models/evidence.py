import json
from datetime import datetime

from sqlalchemy import String, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.types import TypeDecorator
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base import Base, new_id, utcnow


class BatchRows(TypeDecorator):
    """Preserve Python's round-trip float representation across database engines."""

    impl = Text().with_variant(LONGTEXT(), "mysql")
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)

    def process_result_value(self, value, dialect):
        return json.loads(value)


class EvidenceBatch(Base):
    """乱序到达的试片补测批次；同内容哈希只保留一份，中断重试不产生新批次。"""

    __tablename__ = "evidence_batches"
    __table_args__ = (UniqueConstraint("checksum", name="one_record_per_evidence_checksum"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    batch_no: Mapped[str] = mapped_column(String(120))
    checksum: Mapped[str] = mapped_column(String(64), unique=True)
    rows: Mapped[list] = mapped_column(BatchRows())
    author: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
