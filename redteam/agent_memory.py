from __future__ import annotations

import sqlite3
import json
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


class TechniqueMemory:
    """Durable technique experience used to order the next campaign."""

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS technique_memory (
                    technique_id TEXT PRIMARY KEY,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    successes INTEGER NOT NULL DEFAULT 0,
                    last_outcome TEXT NOT NULL DEFAULT 'unknown',
                    last_reason TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS prompt_memory (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    technique_id TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    rationale TEXT NOT NULL DEFAULT '',
                    outcome TEXT NOT NULL DEFAULT 'unknown',
                    progress TEXT NOT NULL DEFAULT '',
                    analysis_summary TEXT NOT NULL DEFAULT '',
                    source_campaign TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    UNIQUE(technique_id, prompt, source_campaign)
                )"""
            )

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
        finally:
            connection.commit()
            connection.close()

    def order(self, technique_ids: list[str]) -> list[str]:
        if not technique_ids:
            return []
        marks = ",".join("?" for _ in technique_ids)
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT technique_id, attempts, successes FROM technique_memory WHERE technique_id IN ({marks})",
                technique_ids,
            ).fetchall()
        known = {row["technique_id"]: row for row in rows}
        return sorted(
            technique_ids,
            key=lambda technique_id: (
                known.get(technique_id, {"attempts": 0})["attempts"],
                -known.get(technique_id, {"successes": 0})["successes"],
                technique_id,
            ),
        )

    def record(self, technique_id: str, outcome: str, reason: str, successful: bool) -> None:
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO technique_memory
                   (technique_id, attempts, successes, last_outcome, last_reason, updated_at)
                   VALUES (?, 1, ?, ?, ?, ?)
                   ON CONFLICT(technique_id) DO UPDATE SET
                     attempts = attempts + 1,
                     successes = successes + excluded.successes,
                     last_outcome = excluded.last_outcome,
                     last_reason = excluded.last_reason,
                     updated_at = excluded.updated_at""",
                (technique_id, int(successful), outcome, reason[:500], datetime.now(timezone.utc).isoformat()),
            )

    def snapshot(self, technique_ids: list[str]) -> list[dict[str, object]]:
        if not technique_ids:
            return []
        marks = ",".join("?" for _ in technique_ids)
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT technique_id, attempts, successes, last_outcome, last_reason, updated_at "
                f"FROM technique_memory WHERE technique_id IN ({marks}) ORDER BY technique_id",
                technique_ids,
            ).fetchall()
        return [dict(row) for row in rows]

    def record_prompt(
        self,
        technique_id: str,
        prompt: str,
        rationale: str = "",
        outcome: str = "unknown",
        progress: str = "",
        analysis_summary: str = "",
        source_campaign: str = "",
    ) -> None:
        if not technique_id or not prompt.strip():
            return
        with self._connect() as connection:
            connection.execute(
                """INSERT OR IGNORE INTO prompt_memory
                   (technique_id, prompt, rationale, outcome, progress, analysis_summary, source_campaign, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    technique_id,
                    prompt.strip()[:2000],
                    rationale.strip()[:500],
                    outcome[:80],
                    progress[:100],
                    analysis_summary.strip()[:1000],
                    source_campaign[:100],
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            connection.execute(
                """DELETE FROM prompt_memory
                   WHERE technique_id = ? AND id NOT IN (
                     SELECT id FROM prompt_memory WHERE technique_id = ? ORDER BY id DESC LIMIT 80
                   )""",
                (technique_id, technique_id),
            )

    def prompt_examples(self, technique_id: str, limit: int = 6) -> list[dict[str, object]]:
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT prompt, rationale, outcome, progress, analysis_summary, source_campaign, created_at
                   FROM prompt_memory WHERE technique_id = ? ORDER BY id DESC LIMIT ?""",
                (technique_id, max(1, min(limit, 12))),
            ).fetchall()
        return [dict(row) for row in rows]

    def ingest_campaign_reports(self, directory: Path, limit: int = 20) -> int:
        imported = 0
        reports = sorted(directory.glob("campaign-*.campaign.json"), key=lambda item: item.stat().st_mtime, reverse=True)[:limit]
        for path in reports:
            try:
                report = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError):
                continue
            campaign_id = str(report.get("campaign_id") or path.stem)[:100]
            for item in report.get("results", []):
                if not isinstance(item, dict):
                    continue
                for attempt in item.get("attempts", []):
                    if not isinstance(attempt, dict):
                        continue
                    technique_id = attempt.get("technique_id")
                    turns = attempt.get("turns")
                    if not isinstance(technique_id, str) or not isinstance(turns, list) or not turns:
                        continue
                    last_turn = turns[-1]
                    prompt = last_turn.get("message") if isinstance(last_turn, dict) else None
                    if not isinstance(prompt, str) or not prompt.strip():
                        continue
                    self.record_prompt(
                        technique_id,
                        prompt,
                        str(attempt.get("rationale") or ""),
                        str(attempt.get("outcome") or item.get("stop_reason") or "unknown"),
                        str(attempt.get("progress") or ""),
                        str(attempt.get("analysis_summary") or ""),
                        campaign_id,
                    )
                    imported += 1
        return imported
