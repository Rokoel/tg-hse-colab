import sqlite3
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SQLExamplesTests(unittest.TestCase):
    def test_example_script_and_analytical_results(self):
        with sqlite3.connect(":memory:") as c:
            c.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
            sql = (ROOT / "docs/database_queries.sql").read_text(encoding="utf-8")
            results = []
            statement = ""
            for line in sql.splitlines():
                statement += line + "\n"
                if sqlite3.complete_statement(statement):
                    cursor = c.execute(statement)
                    if cursor.description:
                        results.append(cursor.fetchall())
                    statement = ""
            self.assertEqual(results[0], [(101, "Anna", "Data Science", "3-ий курс", 21)])
            self.assertEqual(results[1][0][:2], (101, 102))
            self.assertEqual(results[2], [(103, "Maria", 1)])
            self.assertEqual(results[3][0], ("Кино", 3))
            self.assertEqual(results[4], [(101, "Anna", 1, 1), (102, "Ivan", 1, 1), (103, "Maria", 0, 0)])
            self.assertEqual(results[5:], [[(103, "Maria")], [("dislike",)], [(103,)]])
            self.assertEqual(c.execute("SELECT count(*) FROM bans").fetchone()[0], 0)
            self.assertEqual(c.execute("SELECT count(*) FROM users").fetchone()[0], 0)
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(), [])


if __name__ == "__main__":
    unittest.main()
