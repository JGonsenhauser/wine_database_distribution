"""Initialize user/session tables and create the first admin account."""
import getpass
import sys
from pathlib import Path

# Add parent to path so we can import web.models
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from web.models import create_user, get_db, get_user_by_username


def init_tables(conn):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id       TEXT PRIMARY KEY,
            username      TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            display_name  TEXT,
            role          TEXT NOT NULL DEFAULT 'viewer',
            is_active     INTEGER NOT NULL DEFAULT 1,
            created_at    TEXT DEFAULT (datetime('now')),
            last_login    TEXT
        );

        CREATE TABLE IF NOT EXISTS sessions (
            session_token TEXT PRIMARY KEY,
            user_id       TEXT NOT NULL REFERENCES users(user_id),
            created_at    TEXT DEFAULT (datetime('now')),
            expires_at    TEXT NOT NULL,
            ip_address    TEXT,
            user_agent    TEXT
        );
    """)
    conn.commit()
    print("Tables 'users' and 'sessions' created (or already exist).")


def create_admin(conn):
    existing = get_user_by_username(conn, "admin")
    if existing:
        print("Admin user already exists. Skipping.")
        return

    print("\n--- Create Admin Account ---")
    username = input("Admin username [admin]: ").strip() or "admin"
    display_name = input("Display name [Administrator]: ").strip() or "Administrator"

    while True:
        password = getpass.getpass("Password (min 8 chars): ")
        if len(password) < 8:
            print("Password too short. Try again.")
            continue
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("Passwords don't match. Try again.")
            continue
        break

    user_id = create_user(conn, username, password, display_name, role="admin")
    print(f"Admin user '{username}' created (ID: {user_id}).")


if __name__ == "__main__":
    conn = get_db()
    init_tables(conn)
    create_admin(conn)
    conn.close()
    print("\nDone. Start the server with: python -m web.app")
