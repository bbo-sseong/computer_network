"""
Computer Networks HW5 - SQLite data layer.

Holds everything that touches the database:
  * users      : accounts (password stored ONLY as a salted PBKDF2 hash)
  * messages   : chat history AND file records (file_* columns)
  * sessions   : server-side login sessions (token -> username)

"""

from __future__ import annotations

import hashlib
import os
import secrets
import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "app.db")

PBKDF2_ROUNDS = 200_000

# Demo accounts (match the messenger screenshots). Password = "<username>123".
SAMPLE_USERS = [
    ("alice", "Alice Anderson", "alice123"),
    ("bob", "Bob Brown", "bob123"),
    ("mina", "Mina Miller", "mina123"),
    ("taylor", "Taylor Swift", "taylor123"),
    ("emily", "Emily Johnson", "emily123"),
]


# Connection / schema
def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            username     TEXT PRIMARY KEY,
            display_name TEXT NOT NULL,
            password     TEXT NOT NULL,
            created_at   TEXT NOT NULL
        )
        """
    )
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS messages (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            sender       TEXT NOT NULL,
            receiver     TEXT NOT NULL,
            body         TEXT NOT NULL,
            message_type TEXT NOT NULL DEFAULT 'text',
            file_name    TEXT,
            file_url     TEXT,
            file_preview TEXT,
            created_at   TEXT NOT NULL
        )
        """
    )
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            token      TEXT PRIMARY KEY,
            username   TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()
    _seed_sample_users()


def _seed_sample_users() -> None:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) AS n FROM users")
    if c.fetchone()["n"] == 0:
        for username, display_name, password in SAMPLE_USERS:
            c.execute(
                "INSERT INTO users (username, display_name, password, created_at) "
                "VALUES (?, ?, ?, ?)",
                (username, display_name, hash_password(password), _now()),
            )
        conn.commit()
    conn.close()


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# Password hashing  (salted PBKDF2-HMAC-SHA256)
def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, rounds, salt, digest = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds))
        return secrets.compare_digest(dk.hex(), digest)
    except Exception:
        return False


# Users
def create_user(username: str, password: str, display_name: str) -> bool:
    """Return True on success, False if the username already exists."""
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO users (username, display_name, password, created_at) "
            "VALUES (?, ?, ?, ?)",
            (username, display_name, hash_password(password), _now()),
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def get_user(username: str) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    row = conn.execute(
        "SELECT username, display_name, created_at FROM users WHERE username = ?",
        (username,),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def authenticate(username: str, password: str) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    conn.close()
    if row and verify_password(password, row["password"]):
        return {"username": row["username"], "display_name": row["display_name"]}
    return None


def list_users(exclude: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT username, display_name, created_at FROM users ORDER BY display_name"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows if r["username"] != exclude]


# Sessions  (server-managed login state)
def create_session(username: str) -> str:
    token = secrets.token_urlsafe(32)
    conn = get_conn()
    conn.execute(
        "INSERT INTO sessions (token, username, created_at) VALUES (?, ?, ?)",
        (token, username, _now()),
    )
    conn.commit()
    conn.close()
    return token


def get_session_user(token: Optional[str]) -> Optional[str]:
    if not token:
        return None
    conn = get_conn()
    row = conn.execute(
        "SELECT username FROM sessions WHERE token = ?", (token,)
    ).fetchone()
    conn.close()
    return row["username"] if row else None


def delete_session(token: Optional[str]) -> None:
    if not token:
        return
    conn = get_conn()
    conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
    conn.commit()
    conn.close()


# Messages / files
def save_message(
    sender: str,
    receiver: str,
    body: str,
    message_type: str = "text",
    file_name: Optional[str] = None,
    file_url: Optional[str] = None,
    file_preview: Optional[str] = None,
) -> Dict[str, Any]:
    created_at = _now()
    conn = get_conn()
    cur = conn.execute(
        "INSERT INTO messages "
        "(sender, receiver, body, message_type, file_name, file_url, file_preview, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (sender, receiver, body, message_type, file_name, file_url, file_preview, created_at),
    )
    conn.commit()
    msg_id = cur.lastrowid
    conn.close()
    return {
        "id": msg_id,
        "sender": sender,
        "receiver": receiver,
        "body": body,
        "message_type": message_type,
        "file_name": file_name,
        "file_url": file_url,
        "file_preview": file_preview,
        "created_at": created_at,
    }


def get_history(user_a: str, user_b: str) -> List[Dict[str, Any]]:
    """All messages exchanged between two users, oldest first."""
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM messages "
        "WHERE (sender = ? AND receiver = ?) OR (sender = ? AND receiver = ?) "
        "ORDER BY id ASC",
        (user_a, user_b, user_b, user_a),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_message(message_id: int) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    row = conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
    conn.close()
    return dict(row) if row else None
