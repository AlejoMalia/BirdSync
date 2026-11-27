"""Sensor history in SQLite."""
import sqlite3
import threading
from pathlib import Path

FIELDS = ["seq", "t", "nest_c", "nest_rh", "out_c", "out_rh", "hpa", "lux", "weight_g",
          "soc_a", "soc_b", "solar_w", "entries", "exits"]


class Storage:
    def __init__(self, path: Path):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        cols = ", ".join(f"{f} REAL" for f in FIELDS[2:])
        with self._lock, self._db:
            # (seq, t) is the key: a reset sequence number never overwrites old data
            self._db.execute(f"CREATE TABLE IF NOT EXISTS samples (seq INTEGER, t INTEGER, "
                             f"{cols}, PRIMARY KEY (seq, t))")
            self._db.execute("CREATE INDEX IF NOT EXISTS by_time ON samples (t)")

    def add(self, rows):
        sql = (f"INSERT OR IGNORE INTO samples ({', '.join(FIELDS)}) "
               f"VALUES ({', '.join('?' * len(FIELDS))})")
        with self._lock, self._db:
            self._db.executemany(sql, [[r.get(f) for f in FIELDS] for r in rows])

    def last_seq(self) -> int:
        """Sequence of the newest sample by time, to resume the download."""
        with self._lock:
            row = self._db.execute(
                "SELECT seq FROM samples ORDER BY t DESC, seq DESC LIMIT 1").fetchone()
        return row[0] if row else 0

    def history(self, since: int, limit: int = 2000):
        with self._lock:
            cur = self._db.execute(
                f"SELECT {', '.join(FIELDS)} FROM samples WHERE t >= ? ORDER BY t", (since,))
            rows = cur.fetchall()
        step = max(1, -(-len(rows) // limit))
        return [dict(zip(FIELDS, r)) for r in rows[::step]]

    def csv(self) -> str:
        lines = [",".join(FIELDS)]
        for r in self.history(0, 10 ** 9):
            lines.append(",".join("" if r[f] is None else f"{r[f]:g}" if isinstance(r[f], float)
                                  else str(r[f]) for f in FIELDS))
        return "\n".join(lines) + "\n"
