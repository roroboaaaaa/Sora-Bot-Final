import asyncio
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ.setdefault("ADMIN_IDS", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot import db  # noqa: E402
from bot.utils import fill, fmt_duration, parse_duration, to_jalali  # noqa: E402


class Utils(unittest.TestCase):
    def test_parse_duration(self):
        self.assertEqual(parse_duration("90"), 90)
        self.assertEqual(parse_duration("5m"), 300)
        self.assertEqual(parse_duration("۲h"), 7200)
        self.assertIsNone(parse_duration("abc"))

    def test_fmt_duration(self):
        self.assertEqual(fmt_duration(3661), "1 ساعت و 1 دقیقه و 1 ثانیه")
        self.assertEqual(fmt_duration(0), "بدون حذف")

    def test_jalali(self):
        self.assertEqual(to_jalali(2025, 3, 21), (1404, 1, 1))  # Nowruz 1404
        self.assertEqual(to_jalali(2024, 3, 20), (1403, 1, 1))
        self.assertEqual(to_jalali(2026, 12, 4), (1405, 9, 13))
        self.assertEqual(to_jalali(2025, 3, 20), (1403, 12, 30))  # 1403 is a leap year

    def test_fill_ignores_stray_braces(self):
        self.assertEqual(fill("hi {name} {x", name="A"), "hi A {x")


class Database(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await db.init()

    async def asyncTearDown(self):
        await db.close()

    async def test_flow(self):
        user = SimpleNamespace(id=42, first_name="Ali", username="ali")
        self.assertFalse(await db.touch_user(user))
        await db.set_banned(42, True)
        self.assertTrue(await db.touch_user(user))
        await db.set_banned(42, False)

        item = {"kind": "document", "file_id": "F", "text": None, "file_size": 10, "file_name": "a.zip"}
        await db.create_bundle("abc", "a.zip", 1, [item, item])
        self.assertEqual(len(await db.get_items("abc")), 2)
        await db.log_download("abc", 42)
        await db.log_download("abc", 42)
        self.assertEqual((await db.get_bundle("abc"))["downloads"], 2)
        self.assertEqual(await db.unique_downloads("abc"), 1)
        self.assertEqual(await db.count_bundles("a.z"), 1)

        await db.schedule_deletes([(42, 1, db.now() - 1, None), (42, 2, db.now() + 999, None)])
        due = await db.due_deletes()
        self.assertEqual([r["message_id"] for r in due], [1])
        await db.clear_deletes([r["rowid"] for r in due])
        self.assertEqual(await db.due_deletes(), [])

        await db.update_bundle("abc", password="۱۲۳", max_downloads=1)
        b = await db.get_bundle("abc")
        self.assertEqual((b["password"], b["max_downloads"]), ("۱۲۳", 1))
        self.assertTrue(await db.has_downloaded("abc", 42))
        self.assertFalse(await db.has_downloaded("abc", 43))

        await db.save_support_msgs([(1, 500, 42)])
        self.assertEqual(await db.support_target(1, 500), 42)
        self.assertIsNone(await db.support_target(1, 501))

        await db.set_setting("delete_after", 5)
        self.assertEqual(db.get_setting("delete_after"), "5")
        await db.delete_bundle("abc")
        self.assertEqual(await db.get_items("abc"), [])  # cascade
        os.remove(await db.snapshot())


class Migration(unittest.IsolatedAsyncioTestCase):
    async def test_old_db_gets_new_columns(self):
        import sqlite3
        path = os.path.join(tempfile.mkdtemp(), "old.db")
        con = sqlite3.connect(path)  # bundles table as shipped in the first release
        con.execute("CREATE TABLE bundles(code TEXT PRIMARY KEY, title TEXT NOT NULL, created_by INTEGER,"
                    " created_at INTEGER NOT NULL, delete_after INTEGER, protect INTEGER,"
                    " active INTEGER NOT NULL DEFAULT 1, downloads INTEGER NOT NULL DEFAULT 0)")
        con.close()
        old, db.DB_PATH = db.DB_PATH, path
        try:
            await db.init()
            await db.create_bundle("x", "t", 1, [])
            self.assertIsNone((await db.get_bundle("x"))["password"])
            await db.close()
        finally:
            db.DB_PATH = old


if __name__ == "__main__":
    unittest.main()
