"""Database helpers for users and sessions."""
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import bcrypt

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "db" / "wineroutes.db"


def get_db(db_path=None):
    """Return a sqlite3 connection with WAL mode and row factory."""
    path = db_path or DB_PATH
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


# ── User helpers ──────────────────────────────────────────────

def get_user_by_id(conn, user_id):
    return conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()


def get_user_by_username(conn, username):
    return conn.execute(
        "SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username,)
    ).fetchone()


def create_user(conn, username, password, display_name=None, role="viewer"):
    user_id = str(uuid.uuid4())
    pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    conn.execute(
        """INSERT INTO users (user_id, username, password_hash, display_name, role)
           VALUES (?, ?, ?, ?, ?)""",
        (user_id, username, pw_hash, display_name, role),
    )
    conn.commit()
    return user_id


def verify_password(user_row, password):
    return bcrypt.checkpw(password.encode(), user_row["password_hash"].encode())


def toggle_user_active(conn, user_id):
    conn.execute(
        "UPDATE users SET is_active = CASE WHEN is_active = 1 THEN 0 ELSE 1 END WHERE user_id = ?",
        (user_id,),
    )
    # If disabling, also kill their session
    user = get_user_by_id(conn, user_id)
    if user and not user["is_active"]:
        delete_user_sessions(conn, user_id)
    conn.commit()


def list_users(conn):
    return conn.execute(
        "SELECT * FROM users ORDER BY created_at DESC"
    ).fetchall()


# ── Session helpers ───────────────────────────────────────────

SESSION_DURATION_HOURS = 24


def create_session(conn, user_id, ip_address=None, user_agent=None):
    """Delete any prior sessions for this user, then create a new one."""
    delete_user_sessions(conn, user_id)
    token = secrets.token_hex(32)
    expires = datetime.now(timezone.utc) + timedelta(hours=SESSION_DURATION_HOURS)
    conn.execute(
        """INSERT INTO sessions (session_token, user_id, expires_at, ip_address, user_agent)
           VALUES (?, ?, ?, ?, ?)""",
        (token, user_id, expires.isoformat(), ip_address, user_agent),
    )
    conn.execute(
        "UPDATE users SET last_login = ? WHERE user_id = ?",
        (datetime.now(timezone.utc).isoformat(), user_id),
    )
    conn.commit()
    return token


def get_user_by_session(conn, token):
    """Return user row if token is valid and not expired, else None."""
    row = conn.execute(
        """SELECT u.* FROM sessions s
           JOIN users u ON u.user_id = s.user_id
           WHERE s.session_token = ? AND s.expires_at > ? AND u.is_active = 1""",
        (token, datetime.now(timezone.utc).isoformat()),
    ).fetchone()
    return row


def get_active_session(conn, user_id):
    """Return active session row for a user, if any."""
    return conn.execute(
        "SELECT * FROM sessions WHERE user_id = ? AND expires_at > ?",
        (user_id, datetime.now(timezone.utc).isoformat()),
    ).fetchone()


def delete_user_sessions(conn, user_id):
    conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    conn.commit()


def cleanup_expired_sessions(conn):
    conn.execute(
        "DELETE FROM sessions WHERE expires_at < ?",
        (datetime.now(timezone.utc).isoformat(),),
    )
    conn.commit()
