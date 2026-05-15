from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from dataclasses import asdict

HISTORY_FILE = ".guardian/history.json"
MAX_HISTORY = 100


def history_path(root: Path) -> Path:
    return root / HISTORY_FILE


def load_history(root: Path) -> list[dict]:
    path = history_path(root)
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []


def save_entry(root: Path, scorecard, commit: str) -> None:
    from .scorer import ScoreCard
    path = history_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)

    history = load_history(root)

    entry = {
        "commit": commit,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total": scorecard.total,
        "dimensions": {
            "test_coverage": scorecard.test_coverage,
            "documentation": scorecard.documentation,
            "file_health": scorecard.file_health,
            "dependency_hygiene": scorecard.dependency_hygiene,
        },
        "details": scorecard.details,
    }
    if scorecard.architecture is not None:
        entry["dimensions"]["architecture"] = scorecard.architecture

    history.append(entry)
    history = history[-MAX_HISTORY:]
    path.write_text(json.dumps(history, indent=2), encoding="utf-8")


def get_last_entry(root: Path) -> dict | None:
    history = load_history(root)
    return history[-1] if history else None


def get_trend(root: Path, n: int = 10) -> list[dict]:
    history = load_history(root)
    return history[-n:]
