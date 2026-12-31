"""Versioned database migrations. The database is copied aside before any change."""
import sqlite3, time
from pathlib import Path
import config, db

MIGRATIONS = [
    ["""CREATE TABLE IF NOT EXISTS star_payments(charge_id TEXT PRIMARY KEY, user_id INTEGER NOT NULL,
        period TEXT NOT NULL, stars INTEGER NOT NULL, until TEXT NOT NULL, time REAL NOT NULL)"""],
    ["CREATE TABLE IF NOT EXISTS expiry_notices(user_id INTEGER, until TEXT, PRIMARY KEY(user_id, until))"],
    ["CREATE TABLE IF NOT EXISTS star_plans(name TEXT PRIMARY KEY, stars INTEGER, days INTEGER, tokens INTEGER)"],
]

def version():
    return db.q("PRAGMA user_version")[0][0]

def migrate():
    start = version()
    if start >= len(MIGRATIONS):
        return start
    path = next((r[2] for r in db.q("PRAGMA database_list") if r[1] == "main"), "")
    if path:
        copy = Path(path).with_name(f"pre-migration-v{start}-{int(time.time())}.db")
        source, target = sqlite3.connect(path), sqlite3.connect(copy)
        with target:
            source.backup(target)
        source.close(); target.close()
    for number, statements in enumerate(MIGRATIONS[start:], start + 1):
        for sql in statements:
            db.q(sql)
        db.q(f"PRAGMA user_version={number}")
    return version()
