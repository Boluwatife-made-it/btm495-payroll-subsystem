"""
Database Engine Manager for MNP Payroll Subsystem (BTM 495 Prototype)
Manages local SQLite3 execution (payroll.db) with thread-local connections and atomic transactions.
Schema DDL is written to remain portable to PostgreSQL for production cloud deployment.
"""

import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

# Paths to DDL and Seed scripts
DB_DIR = Path(__file__).parent
SQLITE_DB_PATH = DB_DIR / "payroll.db"
SCHEMA_SQL_PATH = DB_DIR / "schema.sql"
SEED_SQL_PATH = DB_DIR / "seed.sql"

class DatabaseManager:
    """Manages database connection and query execution with dual-engine support."""

    def __init__(self, use_supabase=False):
        self.use_supabase = use_supabase
        self.supabase_url = os.getenv("SUPABASE_URL")
        self.supabase_key = os.getenv("SUPABASE_ANON_KEY")
        self._supabase_client = None
        self._local = threading.local()

        if self.use_supabase and self.supabase_url and self.supabase_key:
            try:
                from supabase import create_client
                self._supabase_client = create_client(self.supabase_url, self.supabase_key)
            except Exception as e:
                print(f"[DB Warning] Could not connect to Supabase: {e}. Falling back to SQLite.")
                self.use_supabase = False

    def get_db_path(self) -> Path:
        """Resolves active SQLite DB path dynamically (supports isolated Ch. 12 test DB)."""
        override = os.getenv("SQLITE_DB_PATH", "").strip()
        return Path(override) if override else SQLITE_DB_PATH

    def get_connection(self):
        """Returns a SQLite connection with foreign keys enabled and row factory."""
        conn = sqlite3.connect(str(self.get_db_path()))
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.row_factory = sqlite3.Row
        return conn

    def init_database(self, force_reset=False):
        """Initializes tables and seeds test data."""
        target_path = self.get_db_path()
        if force_reset and target_path.exists():
            target_path.unlink()

        conn = self.get_connection()
        cursor = conn.cursor()

        # Read and execute schema
        with open(SCHEMA_SQL_PATH, "r", encoding="utf-8") as f:
            schema_script = f.read()
        cursor.executescript(schema_script)

        # Read and execute seed data
        with open(SEED_SQL_PATH, "r", encoding="utf-8") as f:
            seed_script = f.read()
        cursor.executescript(seed_script)

        conn.commit()
        conn.close()
        print(f"[DB Info] Database successfully initialized and seeded at {target_path.name}")

    @contextmanager
    def transaction(self):
        """
        Provides an atomic multi-statement SQLite transaction (Chapter 9 DB Integrity).
        Supports nested blocks via SQL SAVEPOINTs so multi-table service/DAM bundles
        commit together or roll back cleanly on any failure.
        """
        active_conn = getattr(self._local, "conn", None)
        if active_conn is not None:
            depth = getattr(self._local, "tx_depth", 1) + 1
            self._local.tx_depth = depth
            savepoint = f"sp_tx_{depth}"
            active_conn.execute(f"SAVEPOINT {savepoint}")
            try:
                yield active_conn
                active_conn.execute(f"RELEASE SAVEPOINT {savepoint}")
            except Exception:
                active_conn.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
                raise
            finally:
                self._local.tx_depth = depth - 1
            return

        conn = self.get_connection()
        self._local.conn = conn
        self._local.tx_depth = 1
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
            self._local.conn = None
            self._local.tx_depth = 0

    def query_all(self, query, params=()):
        """Executes a SELECT query and returns a list of dictionaries."""
        tx_conn = getattr(self._local, "conn", None)
        conn = tx_conn or self.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]
        finally:
            if tx_conn is None:
                conn.close()

    def query_one(self, query, params=()):
        """Executes a SELECT query and returns a single dictionary or None."""
        tx_conn = getattr(self._local, "conn", None)
        conn = tx_conn or self.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(query, params)
            row = cursor.fetchone()
            return dict(row) if row else None
        finally:
            if tx_conn is None:
                conn.close()

    def execute(self, query, params=()):
        """Executes an INSERT, UPDATE, or DELETE query and returns the last row ID."""
        tx_conn = getattr(self._local, "conn", None)
        conn = tx_conn or self.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(query, params)
            if tx_conn is None:
                conn.commit()
            return cursor.lastrowid
        finally:
            if tx_conn is None:
                conn.close()

# Global singleton instance
db = DatabaseManager()

if __name__ == "__main__":
    db.init_database(force_reset=True)
    clients = db.query_all("SELECT * FROM clients")
    print(f"Loaded {len(clients)} clients: {[c['client_name'] for c in clients]}")
