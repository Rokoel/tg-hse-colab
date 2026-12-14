import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

os.environ.setdefault("ADMIN_CHAT_ID", "0")
import config
import database as db
import strings


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        path = os.path.join(self.temp.name, "test.db")
        self.addCleanup(patch.stopall)
        patch.object(config, "DB_PATH", path).start()
        db.init_db()
        for uid in range(1, 5):
            db.create_user(uid, None, strings.COURSES[0], "Data Science", 21,
                           f"Student {uid}", "Description")

    def test_catalog_and_idempotent_setup(self):
        db.init_db()
        with db.connection() as c:
            names = [r["name"] for r in c.execute("SELECT name FROM interests ORDER BY interest_id")]
        self.assertEqual(names, strings.EVENT_TYPES)
        self.assertEqual(db.get_user(1)["events"], [])

    def test_replace_interests_and_rollback(self):
        event = strings.EVENT_TYPES[0]
        db.update_user_events(1, [event, event])
        self.assertEqual(db.get_user(1)["events"], [event])
        with self.assertRaises(ValueError):
            db.update_user_events(1, ["not in catalog"])
        self.assertEqual(db.get_user(1)["events"], [event])
        db.update_user_events(1, [])
        self.assertEqual(db.get_user(1)["events"], [])

    def test_atomic_rollback_after_delete(self):
        db.update_user_events(1, [strings.EVENT_TYPES[0]])
        with db.connection() as c:
            c.execute("""CREATE TRIGGER fail_insert BEFORE INSERT ON user_interests
                         BEGIN SELECT RAISE(ABORT, 'test failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            db.update_user_events(1, [strings.EVENT_TYPES[1]])
        self.assertEqual(db.get_user(1)["events"], [strings.EVENT_TYPES[0]])

    def test_reactions_and_candidates(self):
        self.assertFalse(db.add_like(1, 2))
        self.assertEqual([u["user_id"] for u in db.get_users_who_liked(2)], [1])
        self.assertTrue(db.add_like(2, 1))
        self.assertFalse(db.add_like(2, 1))
        db.add_dislike(1, 2)  # first reaction wins
        db.add_dislike(1, 3)
        db.ban_user(4)
        self.assertEqual(db.get_potential_matches(1), [])
        self.assertEqual(db.get_users_who_liked(2), [])
        with db.connection() as c:
            self.assertEqual([tuple(r)[:2] for r in c.execute("SELECT * FROM matches")], [(1, 2)])
            self.assertEqual(c.execute("SELECT kind FROM reactions WHERE from_user_id=1 AND to_user_id=2").fetchone()[0], "like")

    def test_concurrent_reciprocal_likes(self):
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda pair: db.add_like(*pair), [(1, 2), (2, 1)]))
        self.assertEqual(sorted(results), [False, True])
        with db.connection() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM matches").fetchone()[0], 1)

    def test_constraints_and_cascade(self):
        db.update_user_events(1, [strings.EVENT_TYPES[0]])
        db.add_like(1, 2)
        db.add_like(2, 1)
        with db.connection() as c:
            for sql in [
                "INSERT INTO reactions VALUES(1,1,'like',CURRENT_TIMESTAMP)",
                "INSERT INTO reactions VALUES(1,99,'like',CURRENT_TIMESTAMP)",
                "INSERT INTO reactions VALUES(1,3,'invalid',CURRENT_TIMESTAMP)",
                "INSERT INTO user_interests VALUES(1,999)",
                "UPDATE users SET age=15 WHERE user_id=1",
                "UPDATE users SET verification_status='invalid' WHERE user_id=1",
                "INSERT INTO reactions VALUES(1,2,'dislike',CURRENT_TIMESTAMP)",
            ]:
                with self.assertRaises(sqlite3.IntegrityError, msg=sql):
                    c.execute(sql)
        db.delete_user(1)
        with db.connection() as c:
            for relation in ("user_interests", "reactions", "matches"):
                self.assertEqual(c.execute(f"SELECT count(*) FROM {relation}").fetchone()[0], 0)
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertFalse(db.user_exists(1))

    def test_ban_survives_profile_deletion(self):
        db.add_like(1, 2)
        db.add_like(2, 1)
        db.ban_user(2)
        db.ban_user(2)
        self.assertTrue(db.is_user_banned(2))
        self.assertEqual(db.get_user(2)["is_banned"], 1)
        self.assertEqual(db.get_users_who_liked(2), [])
        with db.connection() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM matches").fetchone()[0], 1)
        db.delete_user(2)
        self.assertFalse(db.user_exists(2))
        self.assertTrue(db.is_user_banned(2))
        with self.assertRaises(sqlite3.IntegrityError):
            db.create_user(2, None, strings.COURSES[0], "Math", 21, "Student", "Demo")
        self.assertFalse(db.user_exists(2))

    def test_unanswered_incoming_likes(self):
        db.add_like(2, 1)
        self.assertEqual([u["user_id"] for u in db.get_users_who_liked(1)], [2])
        db.add_dislike(1, 2)
        self.assertEqual(db.get_users_who_liked(1), [])
        db.add_like(1, 2)
        with db.connection() as c:
            self.assertEqual(c.execute("SELECT kind FROM reactions WHERE from_user_id=1 AND to_user_id=2").fetchone()[0], "dislike")

    def test_schema_version(self):
        with db.connection() as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 1)
            c.execute("PRAGMA user_version = 99")
        with self.assertRaises(RuntimeError):
            db.init_db()

    def test_profile_and_ranking_contract(self):
        event = strings.EVENT_TYPES[0]
        db.update_user_events(1, [event])
        db.update_user_events(3, [event])
        db.set_verification_status(4, "verified")
        self.assertEqual([r["user_id"] for r in db.get_potential_matches(1)], [4, 3, 2])
        db.update_user_field(1, "program", "Math")
        self.assertEqual(db.get_user(1)["program"], "Math")
        with self.assertRaises(ValueError):
            db.update_user_field(1, "user_id", 9)

    def test_legacy_database_is_not_destroyed(self):
        config.DB_PATH = os.path.join(self.temp.name, "legacy.db")
        with sqlite3.connect(config.DB_PATH) as c:
            c.execute("CREATE TABLE users(user_id INTEGER PRIMARY KEY, events TEXT)")
            c.execute("INSERT INTO users VALUES(1, '[]')")
        with self.assertRaises(RuntimeError):
            db.init_db()
        with sqlite3.connect(config.DB_PATH) as c:
            self.assertEqual(c.execute("SELECT * FROM users").fetchall(), [(1, "[]")])


if __name__ == "__main__":
    unittest.main()
