"""Daha önce işlenen konuları saklar, tekrarı önler."""
from __future__ import annotations

import datetime as dt
import json

from . import config


def load() -> list[dict]:
    if config.HISTORY_FILE.exists():
        return json.loads(config.HISTORY_FILE.read_text(encoding="utf-8"))
    return []


def recent_topics() -> list[str]:
    cutoff = dt.date.today() - dt.timedelta(days=config.NO_REPEAT_DAYS)
    return [h["topic"] for h in load() if dt.date.fromisoformat(h["date"]) >= cutoff]


def add(topic: str, title: str, video_id: str | None) -> None:
    data = load()
    data.append(
        {"date": dt.date.today().isoformat(), "topic": topic, "title": title, "video_id": video_id}
    )
    config.HISTORY_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
