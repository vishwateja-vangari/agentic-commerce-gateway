"""Versioned discovery. A feature release can change without restarting the gateway."""

import argparse
import csv
import sqlite3
import time
from http.server import HTTPServer
from pathlib import Path
from threading import RLock
from types import MappingProxyType

from .gateway import LOOKS, PAIRS, database, fabric_matches
from .location import MARKET
from .server import Gateway, Handler

BASE = Path(__file__).resolve().parents[1]
PROFILES = ("guest", "member", "standard", "linen")
CODES = ("A", "B", "C", "D", "E", "at80", "at95", "below", "below95", "cotton")


def local_store(path=None):
    """Seed once for the local server. Tests use isolated in-memory stores."""
    if path is None:
        return seed_store()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    try:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table'").fetchone():
            fixture = seed_store()
            try:
                fixture.execute("PRAGMA user_version=1")
                fixture.backup(db)
            finally:
                fixture.close()
        if db.execute("PRAGMA user_version").fetchone()[0] != 1:
            raise ValueError("Unexpected demo database format")
        return db
    except Exception:
        db.close()
        raise


def seed_store():
    db = database()
    # Store 34 has only the wool outfit. Both looks share the bow tie.
    for store in MARKET:
        for sku, amount in [("T5-34x32", 15500), ("S4-M", 8900)]:
            db.execute("INSERT INTO price VALUES(?,?,?)", (store, sku, amount))
            db.execute(
                "INSERT INTO stock VALUES(?,?,?)", (store, sku, int(store in (2, 3)))
            )
        for sku in ("T5-36x32", "S4-L"):
            db.execute("INSERT INTO stock VALUES(?,?,1)", (store, sku))
    db.commit()
    return db


def validate(rows, version, profiles=PROFILES):
    result = {}
    for key, code, rev, ok, score in rows:
        if (
            any(
                type(v) not in (str, int)
                or not str(v).isascii()
                or not str(v).isdecimal()
                for v in (rev, ok, score)
            )
            or int(rev) != version
            or int(ok) not in (0, 1)
            or int(score) < 0
            or (key, code) in result
        ):
            raise ValueError("invalid release")
        result[key, code] = (int(ok), int(score))
    if set(result) != {(p, c) for p in profiles for c in CODES}:
        raise ValueError("incomplete release")
    return MappingProxyType(result)


def archive(version, arm="metric"):
    if arm not in ("metric", "sql", "online"):
        raise ValueError(arm)
    with (BASE / "evidence/discovery" / (arm + ".csv")).open() as file:
        return [row for row in list(csv.reader(file))[1:] if int(row[2]) == version]


class Snapshot:
    """One validated pointer. Do not refresh customer data on the request thread."""

    def __init__(self, max_age=900, clock=time.monotonic):
        self.state = None
        self.clock = clock
        self.max_age = max_age
        self.lock = RLock()

    def guard(self):
        """Keep the same revision active through a short local hold transaction."""
        return self.lock

    def activate(self, rows, version):
        mapping = validate(rows, version)
        with self.lock:
            if self.state and (
                version < self.state[0]
                or (version == self.state[0] and mapping != self.state[1])
            ):
                raise ValueError("revision regression or mutation")
            if self.state and self.state[0] == version:
                return  # Replaying the same file cannot make an old snapshot fresh.
            self.state = (version, mapping, self.clock() + self.max_age)

    def read(self, profile):
        with self.lock:
            state = self.state
        if state is None or self.clock() >= state[2]:
            return None
        return state[:2]


def ranked(values, profile, jacket, fit, fabric):
    def matches(look):
        if look.code not in PAIRS.get(jacket, "") or fit != look.fit:
            return False
        return fabric_matches(look, fabric, values, profile)

    candidates = [look for look in LOOKS if matches(look)]
    return sorted(candidates, key=lambda l: -values[profile, l.code][1])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--revision", type=int, choices=[1, 2], default=2)
    args = parser.parse_args()
    cache = Snapshot()
    cache.activate(archive(args.revision, "online"), args.revision)
    with HTTPServer(("127.0.0.1", 8765), Handler) as server:
        server.gateway = Gateway(
            local_store(BASE / ".local" / "store.sqlite3"), features=cache
        )
        print("Loopback demo. Feature snapshot expires in 15 minutes.")
        server.serve_forever()


if __name__ == "__main__":
    main()
