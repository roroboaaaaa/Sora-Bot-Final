import os
import time

import aiosqlite

from bot.config import DB_PATH, OWNER_IDS

DEFAULTS = {
    "delete_after": "60",
    "protect_content": "0",
    "force_join": "1",
    "join_on_start": "0",
    "maintenance": "0",
    "support": "1",
    "start_text": "سلام {name} 👋\nبه ربات خوش آمدی.\nبرای دریافت فایل، روی لینک‌های داخل کانال بزن.",
    "join_text": "🔐 برای دریافت فایل، اول در کانال‌های زیر عضو شو و بعد روی «✅ عضو شدم» بزن.",
    "notice_text": "⚠️ این فایل‌ها تا <b>{time}</b> دیگر به‌صورت خودکار پاک می‌شوند.\n"
                   "همین حالا آن‌ها را به <b>Saved Messages</b> فوروارد کن.",
    "deleted_text": "🗑 فایل‌ها پاک شدند.\nبرای دریافت دوباره روی دکمه زیر بزن.",
    "maintenance_text": "🛠 ربات در حال بروزرسانی است، کمی بعد دوباره تلاش کن.",
    "banned_text": "⛔️ دسترسی شما به ربات مسدود شده است.",
    "support_text": "📞 پیامت را برای مدیریت بنویس (متن، عکس، ویس یا فایل).\n"
                    "هر وقت خواستی، با «❌ پایان گفتگو» خارج شو.",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY, first_name TEXT, username TEXT,
    joined_at INTEGER NOT NULL, last_seen INTEGER NOT NULL,
    banned INTEGER NOT NULL DEFAULT 0, blocked INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS admins(id INTEGER PRIMARY KEY, added_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS channels(chat_id INTEGER PRIMARY KEY, title TEXT, link TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bundles(
    code TEXT PRIMARY KEY, title TEXT NOT NULL, created_by INTEGER, created_at INTEGER NOT NULL,
    delete_after INTEGER, protect INTEGER, active INTEGER NOT NULL DEFAULT 1,
    downloads INTEGER NOT NULL DEFAULT 0, password TEXT, max_downloads INTEGER);
CREATE TABLE IF NOT EXISTS items(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL REFERENCES bundles(code) ON DELETE CASCADE,
    kind TEXT NOT NULL, file_id TEXT, text TEXT, file_size INTEGER, file_name TEXT);
CREATE INDEX IF NOT EXISTS items_code ON items(code);
CREATE TABLE IF NOT EXISTS downloads(
    code TEXT NOT NULL REFERENCES bundles(code) ON DELETE CASCADE,
    user_id INTEGER NOT NULL, at INTEGER NOT NULL, PRIMARY KEY(code, user_id));
CREATE TABLE IF NOT EXISTS pending_deletes(
    chat_id INTEGER NOT NULL, message_id INTEGER NOT NULL, delete_at INTEGER NOT NULL,
    notice_code TEXT);
CREATE INDEX IF NOT EXISTS pd_at ON pending_deletes(delete_at);
CREATE TABLE IF NOT EXISTS support_msgs(
    admin_chat INTEGER NOT NULL, message_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
    PRIMARY KEY(admin_chat, message_id));
"""
# columns added after the first release: (table, column, type)
MIGRATIONS = [("bundles", "password", "TEXT"), ("bundles", "max_downloads", "INTEGER")]

_db: aiosqlite.Connection
_settings: dict[str, str] = {}
_admins: set[int] = set()


def now() -> int:
    return int(time.time())


async def init():
    global _db
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    _db = await aiosqlite.connect(DB_PATH)
    _db.row_factory = aiosqlite.Row
    await _db.execute("PRAGMA journal_mode=WAL")
    await _db.execute("PRAGMA foreign_keys=ON")
    await _db.executescript(SCHEMA)
    for table, col, typ in MIGRATIONS:
        if col not in {r["name"] for r in await _all(f"PRAGMA table_info({table})")}:
            await _db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
    await _db.commit()
    _settings.update({r["key"]: r["value"] for r in await _all("SELECT * FROM settings")})
    _admins.update(r["id"] for r in await _all("SELECT id FROM admins"))


async def close():
    await _db.close()


async def _all(sql, *a):
    async with _db.execute(sql, a) as cur:
        return await cur.fetchall()


async def _one(sql, *a):
    async with _db.execute(sql, a) as cur:
        return await cur.fetchone()


async def _run(sql, *a):
    cur = await _db.execute(sql, a)
    await _db.commit()
    return cur


# ---------- settings (cached in memory, written through) ----------
def get_setting(key: str) -> str:
    return _settings.get(key, DEFAULTS[key])


def flag(key: str) -> bool:
    return get_setting(key) == "1"


async def set_setting(key: str, value):
    _settings[key] = str(value)
    await _run("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               key, str(value))


async def reset_setting(key: str):
    _settings.pop(key, None)
    await _run("DELETE FROM settings WHERE key=?", key)


# ---------- admins ----------
def is_admin(uid: int) -> bool:
    return uid in OWNER_IDS or uid in _admins


def list_admins() -> list[int]:
    return sorted(_admins)


def all_admin_ids() -> set[int]:
    return OWNER_IDS | _admins


async def add_admin(uid: int):
    _admins.add(uid)
    await _run("INSERT OR IGNORE INTO admins VALUES(?,?)", uid, now())


async def del_admin(uid: int):
    _admins.discard(uid)
    await _run("DELETE FROM admins WHERE id=?", uid)


# ---------- users ----------
async def touch_user(u) -> bool:
    """Upsert user, return True if banned."""
    t = now()
    async with _db.execute(
        "INSERT INTO users(id, first_name, username, joined_at, last_seen) VALUES(?,?,?,?,?) "
        "ON CONFLICT(id) DO UPDATE SET first_name=excluded.first_name, username=excluded.username, "
        "last_seen=excluded.last_seen, blocked=0 RETURNING banned",
        (u.id, u.first_name, u.username, t, t),
    ) as cur:
        row = await cur.fetchone()
    await _db.commit()
    return bool(row["banned"])


async def get_user(uid: int):
    return await _one("SELECT * FROM users WHERE id=?", uid)


async def find_user(username: str):
    return await _one("SELECT * FROM users WHERE username=? COLLATE NOCASE", username.lstrip("@"))


async def set_banned(uid: int, banned: bool):
    await _run("UPDATE users SET banned=? WHERE id=?", int(banned), uid)


async def mark_blocked(uid: int):
    await _run("UPDATE users SET blocked=1 WHERE id=?", uid)


async def broadcast_targets() -> list[int]:
    return [r["id"] for r in await _all("SELECT id FROM users WHERE blocked=0 AND banned=0")]


async def all_users():
    return await _all("SELECT * FROM users ORDER BY joined_at")


async def stats():
    day = now() - 86400
    return await _one(
        "SELECT (SELECT COUNT(*) FROM users) users,"
        " (SELECT COUNT(*) FROM users WHERE blocked=0) alive,"
        " (SELECT COUNT(*) FROM users WHERE joined_at>?) new24,"
        " (SELECT COUNT(*) FROM users WHERE last_seen>?) active24,"
        " (SELECT COUNT(*) FROM users WHERE banned=1) banned,"
        " (SELECT COUNT(*) FROM bundles) bundles,"
        " (SELECT COUNT(*) FROM items) items,"
        " (SELECT COALESCE(SUM(downloads),0) FROM bundles) downloads",
        day, day,
    )


# ---------- bundles (one link = one bundle of 1..n items) ----------
BUNDLE_FIELDS = {"title", "delete_after", "protect", "active", "password", "max_downloads"}


async def create_bundle(code: str, title: str, by: int, items: list[dict]):
    await _db.execute("INSERT INTO bundles(code, title, created_by, created_at) VALUES(?,?,?,?)",
                      (code, title, by, now()))
    await _db.executemany(
        "INSERT INTO items(code, kind, file_id, text, file_size, file_name) VALUES(?,?,?,?,?,?)",
        [(code, i["kind"], i["file_id"], i["text"], i["file_size"], i["file_name"]) for i in items])
    await _db.commit()


async def get_bundle(code: str):
    return await _one("SELECT * FROM bundles WHERE code=?", code)


async def get_items(code: str):
    return await _all("SELECT * FROM items WHERE code=? ORDER BY id", code)


async def update_bundle(code: str, **fields):
    assert fields.keys() <= BUNDLE_FIELDS
    sets = ", ".join(f"{k}=?" for k in fields)
    await _run(f"UPDATE bundles SET {sets} WHERE code=?", *fields.values(), code)


async def delete_bundle(code: str):
    await _run("DELETE FROM bundles WHERE code=?", code)


def _search(search):
    if not search:
        return "", ()
    return "WHERE title LIKE ? OR code=?", (f"%{search}%", search)


async def count_bundles(search: str | None = None) -> int:
    where, args = _search(search)
    return (await _one(f"SELECT COUNT(*) n FROM bundles {where}", *args))["n"]


async def list_bundles(offset: int, limit: int, search: str | None = None):
    where, args = _search(search)
    return await _all(f"SELECT * FROM bundles {where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
                      *args, limit, offset)


async def top_bundles(n: int):
    return await _all("SELECT * FROM bundles ORDER BY downloads DESC LIMIT ?", n)


async def log_download(code: str, uid: int):
    await _db.execute("UPDATE bundles SET downloads=downloads+1 WHERE code=?", (code,))
    await _db.execute("INSERT OR IGNORE INTO downloads VALUES(?,?,?)", (code, uid, now()))
    await _db.commit()


async def has_downloaded(code: str, uid: int) -> bool:
    return await _one("SELECT 1 FROM downloads WHERE code=? AND user_id=?", code, uid) is not None


async def unique_downloads(code: str) -> int:
    return (await _one("SELECT COUNT(*) n FROM downloads WHERE code=?", code))["n"]


# ---------- force-join channels ----------
async def get_channels():
    return await _all("SELECT * FROM channels")


async def add_channel(chat_id: int, title: str, link: str):
    await _run("INSERT OR REPLACE INTO channels VALUES(?,?,?)", chat_id, title, link)


async def del_channel(chat_id: int):
    await _run("DELETE FROM channels WHERE chat_id=?", chat_id)


# ---------- scheduled deletions (persisted so restarts don't leak files) ----------
async def schedule_deletes(rows: list[tuple]):
    await _db.executemany(
        "INSERT INTO pending_deletes(chat_id, message_id, delete_at, notice_code) VALUES(?,?,?,?)", rows)
    await _db.commit()


async def due_deletes():
    return await _all("SELECT rowid, * FROM pending_deletes WHERE delete_at<=? LIMIT 500", now())


async def clear_deletes(rowids: list[int]):
    await _run(f"DELETE FROM pending_deletes WHERE rowid IN ({','.join('?' * len(rowids))})", *rowids)


# ---------- support chat: which admin-side message belongs to which user ----------
async def save_support_msgs(rows: list[tuple]):
    await _db.executemany("INSERT OR REPLACE INTO support_msgs VALUES(?,?,?)", rows)
    await _db.commit()


async def support_target(admin_chat: int, message_id: int) -> int | None:
    row = await _one("SELECT user_id FROM support_msgs WHERE admin_chat=? AND message_id=?", admin_chat, message_id)
    return row["user_id"] if row else None


# ---------- backup ----------
async def snapshot() -> str:
    path = DB_PATH + ".backup"
    if os.path.exists(path):
        os.remove(path)
    await _db.execute(f"VACUUM INTO '{path.replace(chr(39), chr(39) * 2)}'")
    return path
