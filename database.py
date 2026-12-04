# database.py
# Saves every scan into a small SQLite database file (pyscan.db).

import json
import sqlite3
from datetime import datetime

DB_FILE = "pyscan.db"


def init_db():
    """Create the table the first time the app runs."""
    con = sqlite3.connect(DB_FILE)
    con.execute("""
        CREATE TABLE IF NOT EXISTS scans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scan_time TEXT,
            target TEXT,
            port_range TEXT,
            total_ports INTEGER,
            open_count INTEGER,
            open_ports TEXT,
            score INTEGER,
            grade TEXT,
            duration REAL
        )
    """)
    con.commit()
    con.close()


def get_previous(target, port_range):
    """Open ports from the last scan of the same target and scan type, or None."""
    con = sqlite3.connect(DB_FILE)
    row = con.execute(
        "SELECT open_ports FROM scans WHERE target = ? AND port_range = ? "
        "ORDER BY id DESC LIMIT 1", (target, port_range)).fetchone()
    con.close()
    return json.loads(row[0]) if row else None


def save_scan(target, port_range, total_ports, open_ports, score, grade, duration):
    """Store one finished scan."""
    con = sqlite3.connect(DB_FILE)
    con.execute(
        "INSERT INTO scans (scan_time, target, port_range, total_ports, open_count, "
        "open_ports, score, grade, duration) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), target, port_range, total_ports,
         len(open_ports), json.dumps(open_ports), score, grade, round(duration, 2)),
    )
    con.commit()
    con.close()


def get_history():
    """Return all saved scans, newest first."""
    con = sqlite3.connect(DB_FILE)
    rows = con.execute(
        "SELECT scan_time, target, port_range, total_ports, open_count, open_ports, "
        "score, grade, duration FROM scans ORDER BY id DESC"
    ).fetchall()
    con.close()
    return rows


def clear_history():
    """Delete all saved scans."""
    con = sqlite3.connect(DB_FILE)
    con.execute("DELETE FROM scans")
    con.commit()
    con.close()
