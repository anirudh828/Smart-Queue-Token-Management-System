"""
Database helper module for Smart Queue Token Management System using SQLite.
No server or password required!
"""

import sqlite3
import os

DB_FILE = os.path.join(os.path.dirname(__file__), 'smart_queue.db')


def get_connection():
    """Get a new SQLite connection."""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row  # This allows us to access columns by name (like dict)
    return conn


def query(sql, params=None, fetchone=False):
    """Execute a SELECT query and return results as list of dicts."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params or ())
        if fetchone:
            row = cursor.fetchone()
            return dict(row) if row else None
        return [dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()


def execute(sql, params=None):
    """Execute an INSERT / UPDATE / DELETE and return lastrowid."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params or ())
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def init_db():
    """Initialize the SQLite database with tables and seed data (only if DB doesn't exist)."""
    if os.path.exists(DB_FILE):
        print(f"Database already exists at {DB_FILE} — skipping init.")
        return

    conn = get_connection()
    with open(os.path.join(os.path.dirname(__file__), 'schema_sqlite.sql'), 'r') as f:
        conn.executescript(f.read())
    conn.close()
    print(f"Database initialized at {DB_FILE}")


def reset_db():
    """Force-reset the database (deletes all data). Use with caution!"""
    if os.path.exists(DB_FILE):
        os.remove(DB_FILE)
    init_db()
    print("Database has been reset.")
