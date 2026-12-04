<div align="center">

# 📦 Telegram Uploader Bot

**A self-hosted Telegram file-sharing bot with force-join, auto-delete, and a full admin panel inside the bot itself.**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![aiogram](https://img.shields.io/badge/aiogram-3.x-2CA5E0?logo=telegram&logoColor=white)](https://docs.aiogram.dev/)
[![SQLite](https://img.shields.io/badge/SQLite-aiosqlite-003B57?logo=sqlite&logoColor=white)](https://github.com/omnilib/aiosqlite)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)](#-docker)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)

**English** · [فارسی](#-فارسی)

</div>

---

## ✨ What it does

An admin sends a file to the bot and gets a unique link (`t.me/YourBot?start=CODE`).
Users who open the link must first join your channels. They then receive the file, which **deletes itself from their chat** after a set time. Before that happens, users are reminded to save it to *Saved Messages*.

Everything is configured **from the bot's own admin panel**. No code edits or restarts needed.

## 🚀 Features

### For users
- 🔗 **One link, one or many files.** Documents, videos, photos, audio, voice, GIFs, stickers and text are supported.
- 📣 **Force-join** across multiple channels and groups. A *“✅ I joined”* button re-checks membership and delivers the file instantly.
- ⏱ **Auto-delete** with a *“save it to Saved Messages”* warning. Afterwards the notice turns into a **🔄 Get again** button.
- 🔑 **Password-protected links.** Persian and English digits are treated as the same.
- 🎯 **Download cap**: limit how many distinct users can get a link.
- 📞 **Anonymous support chat.** Users message the admins without ever learning which admin replied.
- 🛡 Anti-flood throttling, user bans and maintenance mode.

### For admins (`/panel`)
| | |
|---|---|
| 📤 **Upload** | Send any file and get a link. An album becomes a single link. |
| 📦 **Batch upload** | Collect many files and texts into one link. |
| 📁 **Link manager** | Paginated list and search. Per link: preview, rename, custom delete timer, anti-forward, password, download cap, enable/disable, delete, and stats (total and unique downloads). |
| 📢 **Ads / broadcast** | Several messages and albums in one ad, with a preview first. Sent as copy or forward, with live progress and a stop button. Users who blocked the bot are flagged. |
| 💬 **Support inbox** | Each message shows the sender's full profile. Reply by swiping or with a button, and other admins are notified that it was answered. |
| ⚙️ **Settings** | Default delete timer, force-join on/off, force-join on `/start`, anti-forward, support on/off, maintenance mode. |
| 📝 **Texts** | Edit every message the bot sends, with formatting kept. Each text can be reset to its default. |
| 📊 **Stats** | Users, active users, new users in the last 24h, downloads, top links. |
| 👥 **Users** | Find by ID, @username or a forwarded message. Ban or unban, and export to CSV. |
| 👮 **Admins** | Owners can add or remove admins. |
| 💾 **Backup** | Download the full database with one tap. |

Admin dates are shown in the **Jalali (Solar Hijri) calendar**, Tehran time.

## ⚡ Quick start

**Requirements:** Python 3.10+ and a bot token from [@BotFather](https://t.me/BotFather).

```bash
git clone https://github.com/Amirabbasjadidi/Telegram-Uploader-Bot.git
cd Telegram-Uploader-Bot

python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env      # Windows: copy .env.example .env
# edit .env, then:
python -m bot
```

Open your bot, send `/panel`, and send it a file.

### ⚙️ Configuration (`.env`)

| Variable | Required | Description |
|---|:---:|---|
| `BOT_TOKEN` | ✅ | Token from @BotFather |
| `ADMIN_IDS` | ✅ | Owner numeric IDs, comma-separated (get yours from [@userinfobot](https://t.me/userinfobot)) |
| `DB_PATH` | | SQLite file path, default `data/bot.db` |
| `PROXY` | | e.g. `socks5://127.0.0.1:1080`. Only needed where Telegram is blocked. |

Everything else lives in the admin panel.

### 🐳 Docker

```bash
cp .env.example .env   # fill it in
docker compose up -d --build
```

The database is stored in `./data` on the host.

## 📝 Good to know

- The bot must be an **admin** in every force-join channel. If it loses admin rights, that channel is skipped (and logged) so users aren't locked out.
- Telegram doesn't let bots delete messages older than **48 hours**, so the maximum timer is **47 hours**.
- **Anti-forward** (protect content) also blocks saving to *Saved Messages*. Keep it off if users should be able to keep files.
- Files are stored by `file_id`, which is tied to **this bot's token**. If you switch to a new bot, old links stop working.
- Take backups regularly from the panel.

## 🗂 Project structure

```
bot/
├── __main__.py        entry point
├── config.py          reads .env
├── db.py              SQLite layer and default settings
├── utils.py           keyboards, sending, force-join check, Jalali dates
├── middlewares.py     user tracking, bans, maintenance, anti-flood
├── deleter.py         background auto-delete worker
└── handlers/
    ├── user.py        /start, links, force-join, password, support chat
    ├── fallback.py
    └── admin/         panel, files, channels, users, broadcast, support
tests/test_core.py
```

```bash
python -m unittest discover tests
```

## 📄 License

Released under the [GNU General Public License v3.0](LICENSE).

---

<div dir="rtl" align="right">

## 🇮🇷 فارسی

### ✨ این ربات چه کار می‌کند؟

ادمین فایل را برای ربات می‌فرستد و یک لینک اختصاصی (`t.me/YourBot?start=CODE`) می‌گیرد.
کاربر با زدن لینک، اول در کانال‌های شما عضو می‌شود و بعد فایل را می‌گیرد. فایل بعد از زمان مشخص‌شده **خودکار از چت کاربر پاک می‌شود**. قبل از آن، به کاربر یادآوری می‌شود که فایل را در *Saved Messages* ذخیره کند.

همه‌چیز از **پنل مدیریت داخل خود ربات** کنترل می‌شود و نیازی به تغییر کد یا ری‌استارت نیست.

### 🚀 امکانات

**بخش کاربر**
- 🔗 هر لینک می‌تواند یک یا چند فایل باشد: سند، ویدیو، عکس، موزیک، ویس، گیف، استیکر و متن.
- 📣 **جوین اجباری** چندکاناله با دکمه‌ی «✅ عضو شدم» و ارسال فوری فایل بعد از تایید عضویت.
- ⏱ **حذف خودکار** همراه هشدار «در Saved Messages ذخیره کن». بعد از حذف، دکمه‌ی **🔄 دریافت دوباره** ظاهر می‌شود.
- 🔑 **رمز روی لینک**. اعداد فارسی و انگلیسی یکی حساب می‌شوند.
- 🎯 **سقف دریافت**: محدود کردن تعداد کاربرانی که یک لینک را می‌گیرند.
- 📞 **ارتباط ناشناس با مدیریت**. کاربر نمی‌فهمد کدام ادمین جواب داده.
- 🛡 ضد اسپم، مسدود کردن کاربر و حالت تعمیر.

**پنل مدیریت** (`/panel`)
- 📤 **آپلود**: هر فایلی بفرستید، لینک بگیرید. آلبوم هم یک لینک می‌شود.
- 📦 **آپلود گروهی**: چند فایل و متن در یک لینک.
- 📁 **مدیریت لینک‌ها**: لیست و جستجو. برای هر لینک این امکانات هست:
  - پیش‌نمایش و تغییر نام
  - زمان حذف اختصاصی
  - ضد فوروارد
  - رمز و سقف دریافت
  - فعال/غیرفعال کردن و حذف
  - آمار دریافت (کل و یکتا)
- 📢 **تبلیغ همگانی**: چند پیام و آلبوم در یک تبلیغ، با پیش‌نمایش. ارسال به‌صورت کپی یا فوروارد، با نمایش پیشرفت و دکمه‌ی توقف.
- 💬 **صندوق پشتیبانی**: پیام کاربر با مشخصات کاملش می‌رسد. پاسخ با ریپلای یا دکمه، و بقیه‌ی ادمین‌ها هم مطلع می‌شوند.
- ⚙️ **تنظیمات**:
  - زمان حذف پیش‌فرض
  - جوین اجباری، و جوین اجباری از `/start`
  - ضد فوروارد
  - روشن/خاموش کردن پشتیبانی
  - حالت تعمیر
- 📝 **متن‌ها**: ویرایش همه‌ی پیام‌های ربات با حفظ فرمت.
- 📊 **آمار**، 👥 **کاربران** (جستجو، مسدودسازی، خروجی CSV)، 👮 **ادمین‌ها**، 💾 **بکاپ**.

تاریخ‌ها در پنل **شمسی** و به وقت تهران نمایش داده می‌شوند.

### ⚡ راه‌اندازی

```bash
git clone https://github.com/Amirabbasjadidi/Telegram-Uploader-Bot.git
cd Telegram-Uploader-Bot
python -m venv .venv
.venv\Scripts\activate        # در لینوکس: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env        # در لینوکس: cp .env.example .env
python -m bot
```

در فایل `.env` این مقدارها را پر کنید:
- **`BOT_TOKEN`:** توکن ربات از [@BotFather](https://t.me/BotFather)
- **`ADMIN_IDS`:** آیدی عددی خودتان از [@userinfobot](https://t.me/userinfobot)
- **`PROXY`:** اگر تلگرام فیلتر است، آدرس پروکسی (مثلاً `socks5://127.0.0.1:10808`)

بعد در ربات `/panel` را بزنید.

**با Docker:** فایل `.env` را پر کنید و `docker compose up -d --build` را اجرا کنید.

### 📝 نکات مهم

- ربات باید در کانال‌های جوین اجباری **ادمین** باشد.
- تلگرام اجازه نمی‌دهد ربات پیام‌های قدیمی‌تر از ۴۸ ساعت را پاک کند، به همین دلیل حداکثر زمان حذف **۴۷ ساعت** است.
- «ضد فوروارد» جلوی ذخیره در Saved Messages را هم می‌گیرد.
- فایل‌ها به توکن همین ربات وابسته‌اند. اگر ربات را عوض کنید، لینک‌های قبلی کار نمی‌کنند.
- از پنل مرتب بکاپ بگیرید.

### 📄 مجوز

این پروژه تحت مجوز [GNU GPL v3.0](LICENSE) منتشر شده است.

</div>
