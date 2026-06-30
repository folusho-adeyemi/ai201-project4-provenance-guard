import json
import os
from datetime import datetime, timezone
from typing import Any

from config import LOG_FILE


def _ensure_log_dir() -> None:
    log_dir = os.path.dirname(LOG_FILE)
    if log_dir:
        os.makedirs(log_dir, exist_ok=True)


def append_audit_entry(entry: dict[str, Any]) -> None:
    _ensure_log_dir()
    if "timestamp" not in entry:
        entry["timestamp"] = datetime.now(timezone.utc).isoformat()
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def get_audit_log(limit: int = 50) -> list[dict[str, Any]]:
    if not os.path.exists(LOG_FILE):
        return []
    with open(LOG_FILE, encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]
    entries = [json.loads(line) for line in lines]
    return entries[-limit:]
