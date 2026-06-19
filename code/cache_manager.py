"""Caching layer for VLM responses with persistence and expiration."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional


@dataclass
class CachedResponse:
    """Represents a cached VLM response."""

    claim_id: str
    response: Dict[str, Any]
    timestamp: float
    ttl_seconds: int = 86400  # 24 hours default


class ResponseCache:
    """Persistent cache for VLM responses using SQLite."""

    def __init__(self, cache_dir: Path | None = None):
        """Initialize cache database."""
        self.cache_dir = cache_dir or Path.home() / ".hackerrank_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.cache_dir / "vlm_responses.db"
        self._init_db()

    def _init_db(self) -> None:
        """Create cache table if it doesn't exist."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS responses (
                    claim_hash TEXT PRIMARY KEY,
                    response TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    ttl_seconds INTEGER DEFAULT 86400
                )
                """
            )
            conn.commit()

    def _hash_claim(self, user_id: str, image_paths: str, user_claim: str) -> str:
        """Generate a hash key for a claim."""
        combined = f"{user_id}|{image_paths}|{user_claim}"
        return hashlib.sha256(combined.encode()).hexdigest()

    def get(self, user_id: str, image_paths: str, user_claim: str) -> Optional[Dict[str, Any]]:
        """Retrieve cached response if valid."""
        claim_hash = self._hash_claim(user_id, image_paths, user_claim)
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT response, timestamp, ttl_seconds FROM responses WHERE claim_hash = ?",
                (claim_hash,),
            ).fetchone()
            if row:
                response_json, timestamp, ttl = row
                if time.time() - timestamp < ttl:
                    return json.loads(response_json)
                else:
                    # Expired entry
                    conn.execute("DELETE FROM responses WHERE claim_hash = ?", (claim_hash,))
                    conn.commit()
        return None

    def set(
        self, user_id: str, image_paths: str, user_claim: str, response: Dict[str, Any], ttl_seconds: int = 86400
    ) -> None:
        """Cache a VLM response."""
        claim_hash = self._hash_claim(user_id, image_paths, user_claim)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO responses (claim_hash, response, timestamp, ttl_seconds)
                VALUES (?, ?, ?, ?)
                """,
                (claim_hash, json.dumps(response), time.time(), ttl_seconds),
            )
            conn.commit()

    def clear_expired(self) -> int:
        """Remove expired entries. Returns count of deleted rows."""
        with sqlite3.connect(self.db_path) as conn:
            current_time = time.time()
            cursor = conn.execute(
                """
                DELETE FROM responses
                WHERE timestamp + ttl_seconds < ?
                """,
                (current_time,),
            )
            conn.commit()
            return cursor.rowcount

    def get_stats(self) -> Dict[str, Any]:
        """Return cache statistics."""
        with sqlite3.connect(self.db_path) as conn:
            total = conn.execute("SELECT COUNT(*) FROM responses").fetchone()[0]
            expired = conn.execute(
                "SELECT COUNT(*) FROM responses WHERE timestamp + ttl_seconds < ?", (time.time(),)
            ).fetchone()[0]
            db_size = self.db_path.stat().st_size if self.db_path.exists() else 0
        return {"total_cached": total, "expired_entries": expired, "db_size_bytes": db_size}
