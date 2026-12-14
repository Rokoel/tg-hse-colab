"""SQLite persistence; public functions retain the Telegram handlers' API."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Optional, List, Dict, Any

import config

SCHEMA = Path(__file__).with_name("schema.sql")
EDITABLE_FIELDS = {
    "username", "course", "program", "age", "name", "description", "photo_id",
    "verification_status", "student_id_photo",
}


@contextmanager
def connection():
    conn = sqlite3.connect(config.DB_PATH, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db():
    with connection() as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        existing = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        ).fetchone()
        if version != 1 and (version != 0 or existing):
            raise RuntimeError(
                "Legacy or unsupported database version. Back up the database "
                "and select a new database path before starting the bot."
            )
        if version == 0:
            conn.executescript(SCHEMA.read_text(encoding="utf-8"))


def _profiles(conn, rows):
    profiles = []
    for row in rows:
        user = dict(row)
        user["events"] = [
            event["name"] for event in conn.execute(
                """SELECT i.name FROM user_interests AS ui
                   JOIN interests AS i USING (interest_id)
                   WHERE ui.user_id = ? ORDER BY i.interest_id""",
                (user["user_id"],),
            )
        ]
        profiles.append(user)
    return profiles


def user_exists(user_id: int) -> bool:
    with connection() as conn:
        return conn.execute(
            "SELECT 1 FROM users WHERE user_id = ?", (user_id,)
        ).fetchone() is not None


def create_user(user_id: int, username: Optional[str], course: str, program: str,
                age: int, name: str, description: str, photo_id: Optional[str] = None):
    with connection() as conn:
        conn.execute(
            """INSERT INTO users
               (user_id, username, course, program, age, name, description, photo_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (user_id, username, course, program, age, name, description, photo_id),
        )


def get_user(user_id: int) -> Optional[Dict[str, Any]]:
    with connection() as conn:
        conn.execute("BEGIN")
        rows = _profiles(conn, conn.execute(
            "SELECT * FROM profiles WHERE user_id = ?", (user_id,)
        ).fetchall())
        return rows[0] if rows else None


def update_user_field(user_id: int, field: str, value: Any):
    if field not in EDITABLE_FIELDS:
        raise ValueError(f"Unsupported profile field: {field}")
    with connection() as conn:
        conn.execute(f"UPDATE users SET {field} = ? WHERE user_id = ?", (value, user_id))


def update_user_events(user_id: int, events: List[str]):
    with connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        # Validate all names before replacing the old set.
        catalog = {row["name"]: row["interest_id"]
                   for row in conn.execute("SELECT * FROM interests")}
        if any(event not in catalog for event in events):
            raise ValueError("Unknown interest")
        conn.execute("DELETE FROM user_interests WHERE user_id = ?", (user_id,))
        conn.executemany(
            "INSERT INTO user_interests (user_id, interest_id) VALUES (?, ?)",
            [(user_id, catalog[event]) for event in dict.fromkeys(events)],
        )


def set_verification_status(user_id: int, status: str):
    update_user_field(user_id, "verification_status", status)


def save_student_id_photo(user_id: int, photo_id: str):
    update_user_field(user_id, "student_id_photo", photo_id)


def remove_student_id_photo(user_id: int):
    update_user_field(user_id, "student_id_photo", None)


def ban_user(user_id: int):
    with connection() as conn:
        conn.execute(
            """INSERT INTO bans (user_id) SELECT user_id FROM users WHERE user_id = ?
               ON CONFLICT(user_id) DO NOTHING""", (user_id,)
        )


def is_user_banned(user_id: int) -> bool:
    with connection() as conn:
        return conn.execute(
            "SELECT 1 FROM bans WHERE user_id = ?", (user_id,)
        ).fetchone() is not None


def _add_reaction(conn, from_user_id, to_user_id, kind):
    return conn.execute(
        """INSERT INTO reactions (from_user_id, to_user_id, kind)
           SELECT a.user_id, b.user_id, ?
           FROM profiles AS a CROSS JOIN profiles AS b
           WHERE a.user_id = ? AND b.user_id = ?
             AND a.is_banned = 0 AND b.is_banned = 0
             AND a.user_id <> b.user_id
           ON CONFLICT(from_user_id, to_user_id) DO NOTHING""",
        (kind, from_user_id, to_user_id),
    ).rowcount == 1


def add_like(from_user_id: int, to_user_id: int) -> bool:
    """Return True only when a new like completes a mutual match."""
    with connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if not _add_reaction(conn, from_user_id, to_user_id, "like"):
            return False
        user1, user2 = sorted((from_user_id, to_user_id))
        return conn.execute(
            "SELECT 1 FROM matches WHERE user1_id = ? AND user2_id = ?",
            (user1, user2),
        ).fetchone() is not None


def add_dislike(from_user_id: int, to_user_id: int):
    with connection() as conn:
        _add_reaction(conn, from_user_id, to_user_id, "dislike")


def get_potential_matches(user_id: int) -> List[Dict[str, Any]]:
    with connection() as conn:
        conn.execute("BEGIN")
        current = _profiles(conn, conn.execute(
            "SELECT * FROM profiles WHERE user_id = ? AND is_banned = 0", (user_id,)
        ).fetchall())
        if not current:
            return []
        user = current[0]
        users = _profiles(conn, conn.execute(
            """SELECT * FROM profiles AS u
               WHERE u.user_id <> ? AND u.is_banned = 0
                 AND NOT EXISTS (
                     SELECT 1 FROM reactions AS r
                     WHERE r.from_user_id = ? AND r.to_user_id = u.user_id
                 )
               ORDER BY u.user_id""", (user_id, user_id)
        ).fetchall())

    user_events = set(user["events"])

    def compatibility_score(other_user):
        verification_bonus = 100 if other_user["verification_status"] == "verified" else 0
        events_score = len(user_events & set(other_user["events"])) * 10
        program_score = 0
        if user["program"].lower() == other_user["program"].lower():
            program_score = 5
        elif any(word in other_user["program"].lower() for word in user["program"].lower().split()):
            program_score = 2
        age_score = max(0, 5 - abs(user["age"] - other_user["age"]))
        return verification_bonus + events_score + program_score + age_score

    users.sort(key=compatibility_score, reverse=True)
    return users[:config.MAX_PROFILES_PER_SEARCH]


def delete_user(user_id: int):
    # Cascading foreign keys remove interests and both directions of reactions.
    with connection() as conn:
        conn.execute("DELETE FROM users WHERE user_id = ?", (user_id,))


def get_users_who_liked(user_id: int) -> List[Dict[str, Any]]:
    with connection() as conn:
        conn.execute("BEGIN")
        return _profiles(conn, conn.execute(
            """SELECT u.* FROM profiles AS u
               JOIN reactions AS r ON r.from_user_id = u.user_id
               WHERE r.to_user_id = ? AND r.kind = 'like' AND u.is_banned = 0
                 AND NOT EXISTS (SELECT 1 FROM bans WHERE user_id = r.to_user_id)
                 AND NOT EXISTS (
                     SELECT 1 FROM reactions AS reply
                     WHERE reply.from_user_id = ? AND reply.to_user_id = u.user_id
                 )
               ORDER BY r.created_at DESC, u.user_id""", (user_id, user_id)
        ).fetchall())
