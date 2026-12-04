import os

from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
# Owners: full access, can manage other admins. Comma or space separated numeric ids.
OWNER_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").replace(",", " ").split()}
DB_PATH = os.getenv("DB_PATH", "data/bot.db")
# e.g. socks5://127.0.0.1:1080 or http://127.0.0.1:8080 — needed where Telegram is filtered
PROXY = os.getenv("PROXY") or None
