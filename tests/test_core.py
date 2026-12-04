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
from bot.utils import fill, fmt_duration, parse_duration  # noqa: E402


class Utils(unittest.TestCase):
    def test_parse_duration(self):
        self.assertEqual(parse_duration("90"), 90)
        self.assertEqual(parse_duration("5m"), 300)
        self.assertEqual(parse_duration("۲h"), 7200)
        self.assertIsNone(parse_duration("abc"))

    def test_fmt_duration(self):
        self.assertEqual(fmt_duration(3661), "1 ساعت و 1 دقیقه و 1 ثانیه")
        self.assertEqual(fmt_duration(0), "بدون حذف")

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

        await db.set_setting("delete_after", 5)
        self.assertEqual(db.get_setting("delete_after"), "5")
        await db.delete_bundle("abc")
        self.assertEqual(await db.get_items("abc"), [])  # cascade
        os.remove(await db.snapshot())


if __name__ == "__main__":
    unittest.main()
