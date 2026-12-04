from aiogram import Router
from aiogram.fsm.state import State, StatesGroup

from bot.middlewares import IsAdmin
from bot.utils import btn, fmt_duration, kb


def admin_router() -> Router:
    r = Router()
    r.message.filter(IsAdmin())
    r.callback_query.filter(IsAdmin())
    return r


class S(StatesGroup):
    timer = State()
    text = State()
    batch = State()
    bundle_timer = State()
    bundle_name = State()
    search = State()
    channel = State()
    user_find = State()
    admin_add = State()
    broadcast = State()
    bundle_pass = State()
    bundle_cap = State()
    reply = State()


# per-admin drafts; plain dicts (not FSM data) so album parts arriving concurrently don't race
batches: dict[int, list] = {}
bc_drafts: dict[int, list[int]] = {}

HOME = "🎛 <b>پنل مدیریت</b>\n\nبرای ساخت لینک، کافیه فایل (یا آلبوم) رو همینجا بفرستی."
BACK = btn("🔙 بازگشت", "a:home")


def home_kb():
    return kb(
        [btn("📊 آمار", "a:stats"), btn("📢 تبلیغ / ارسال همگانی", "a:bc")],
        [btn("📁 فایل‌ها", "a:files:0"), btn("📦 آپلود گروهی", "a:batch")],
        [btn("📣 جوین اجباری", "a:ch"), btn("⚙️ تنظیمات", "a:set")],
        [btn("📝 متن‌ها", "a:txt"), btn("👥 کاربران", "a:users")],
        [btn("👮 ادمین‌ها", "a:adm"), btn("💾 بکاپ", "a:backup")],
    )


PRESETS = (0, 30, 60, 120, 300, 600, 1800, 3600)
DURATION_HELP = "عدد ثانیه یا با واحد بفرست، مثلا: <code>90</code> ، <code>5m</code> ، <code>2h</code> (حداکثر 47h).\n0 یعنی بدون حذف."


def timer_kb(prefix: str, back: str, with_default: bool = False):
    labels = [btn(fmt_duration(s) if s else "♾ بدون حذف", f"{prefix}{s}") for s in PRESETS]
    rows = [labels[i:i + 2] for i in range(0, len(labels), 2)]
    if with_default:
        rows.append([btn("↩️ پیروی از تنظیم کلی", f"{prefix}d")])
    rows += [[btn("✍️ مقدار دلخواه", f"{prefix}custom")], [btn("🔙 بازگشت", back)]]
    return kb(*rows)
