"""In-memory content store for submissions and appeal status."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class ContentRecord:
    content_id: str
    creator_id: str
    text: str
    attribution: str
    confidence: float
    llm_score: float
    stylometric_score: float
    stylometric_detail: dict
    llm_reason: str
    label: str
    status: str = "classified"
    appeal_reasoning: str | None = None
    appealed_at: str | None = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


_content: dict[str, ContentRecord] = {}


def save_content(record: ContentRecord) -> None:
    _content[record.content_id] = record


def get_content(content_id: str) -> ContentRecord | None:
    return _content.get(content_id)


def update_appeal(content_id: str, creator_reasoning: str) -> ContentRecord | None:
    record = _content.get(content_id)
    if not record:
        return None
    record.status = "under_review"
    record.appeal_reasoning = creator_reasoning
    record.appealed_at = datetime.now(timezone.utc).isoformat()
    return record


def content_to_dict(record: ContentRecord) -> dict[str, Any]:
    return {
        "content_id": record.content_id,
        "creator_id": record.creator_id,
        "attribution": record.attribution,
        "confidence": record.confidence,
        "llm_score": record.llm_score,
        "stylometric_score": record.stylometric_score,
        "label": record.label,
        "status": record.status,
        "created_at": record.created_at,
        "appeal_reasoning": record.appeal_reasoning,
        "appealed_at": record.appealed_at,
    }
