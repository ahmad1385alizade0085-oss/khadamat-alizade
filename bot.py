import os
		
import sqlite3
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, ContextTypes, filters
)

# =====================================
# تنظیمات اصلی ربات
# =====================================

# خواندن توکن از فایل خصوصی
if os.path.exists(".env"):
    with open(".env", encoding="utf-8") as f:
        for line in f:
            if "=" in line:
                k, v = line.strip().split("=", 1)
                os.environ[k] = v
TOKEN = os.environ.get("BOT_TOKEN", "")
if not TOKEN:
    raise RuntimeError("توکن ربات تنظیم نشده است")
ADMIN_ID = 8958738070

CARD_NUMBER = os.environ.get("CARD_NUMBER", "")
CARD_NAME = "میثم رستمی"

DB_NAME = "bot.db"

# =====================================
# فهرست خدمات و قیمت‌های اولیه
# قیمت صفر یعنی هنوز مدیر قیمت تعیین نکرده
# =====================================

PRODUCTS = {
    "afn3": ("افغان بیسیم - 3 گیگ", 1450000, "internet"),
    "afn6": ("افغان بیسیم - 6 گیگ", 2100000, "internet"),
    "afn10": ("افغان بیسیم - 10 گیگ", 3000000, "internet"),

    "ro1": ("روشن - 1 گیگ", 600000, "internet"),
    "ro15": ("روشن - 1.5 گیگ", 800000, "internet"),
    "ro2": ("روشن - 2 گیگ", 1100000, "internet"),
    "ro3": ("روشن - 3 گیگ", 1300000, "internet"),
    "ro36": ("روشن - 3.6 گیگ", 1800000, "internet"),
    "ro6": ("روشن - 6 گیگ", 2000000, "internet"),

    "et1": ("اتصالات - 1 گیگ", 600000, "internet"),
    "et21": ("اتصالات - 2.1 گیگ", 1100000, "internet"),
    "et3": ("اتصالات - 3 گیگ", 1450000, "internet"),
    "et55": ("اتصالات - 5.5 گیگ", 1800000, "internet"),

    "sa1": ("سلام - 1 گیگ", 600000, "internet"),
    "sa2": ("سلام - 2 گیگ", 850000, "internet"),
    "sa3": ("سلام - 3 گیگ", 1150000, "internet"),
    "sa4": ("سلام - 4 گیگ", 1300000, "internet"),
    "sa5": ("سلام - 5 گیگ", 1500000, "internet"),
    "sa36": ("سلام - 3.6 گیگ", 1800000, "internet"),
    "sa10": ("سلام - 10 گیگ", 2250000, "internet"),

    "mt2": ("ام‌تی‌ان - 2 گیگ", 520000, "internet"),
    "mt3": ("ام‌تی‌ان - 3 گیگ", 900000, "internet"),
    "mt4": ("ام‌تی‌ان - 4 گیگ", 1000000, "internet"),
    "mt6": ("ام‌تی‌ان - 6 گیگ", 1400000, "internet"),

    "uc": ("یوسی پابجی موبایل", 0, "game"),
    "cod": ("سی‌پی کالاف دیوتی", 0, "game"),
    "ff": ("الماس فری فایر", 0, "game"),

    "imo": ("خدمات ایمو", 0, "social"),
    "instagram": ("لایک و بازدید اینستاگرام", 0, "social"),
    "tiktok": ("خدمات تیک‌تاک", 0, "social"),
    "facebook": ("خدمات فیسبوک", 0, "social"),
    "telegram": ("خدمات تلگرام", 0, "social"),

    "afnw06": ("افغان بیسیم - هفتگی 600 مگابایت", 500000, "internet"),
    "afnw15": ("افغان بیسیم - هفتگی 1.5 گیگ", 700000, "internet"),
    "afnw2": ("افغان بیسیم - هفتگی 2 گیگ", 850000, "internet"),

    "etw055": ("اتصالات - هفتگی 550 مگابایت", 400000, "internet"),
    "etw15": ("اتصالات - هفتگی 1.5 گیگ", 650000, "internet"),
    "etw18": ("اتصالات - هفتگی 1.8 گیگ", 700000, "internet"),

    "row1": ("روشن - هفتگی 1 گیگ", 500000, "internet"),
    "row2": ("روشن - هفتگی 2 گیگ", 800000, "internet"),

    "saw2": ("سلام - هفتگی 2 گیگ", 600000, "internet"),

    "charge": ("خرید شارژ", 0, "charge"),
}

# =====================================
# پایگاه داده
# =====================================

def db():
    return sqlite3.connect(DB_NAME)

def setup():
    con = db()
    con.execute("""
        CREATE TABLE IF NOT EXISTS users (
            uid INTEGER PRIMARY KEY,
            wallet INTEGER DEFAULT 0
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            uid INTEGER,
            kind TEXT,
            details TEXT,
            amount INTEGER,
            method TEXT,
            status TEXT DEFAULT 'waiting',
            receipt INTEGER DEFAULT 0
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS order_messages (
            order_id INTEGER,
            chat_id INTEGER,
            message_id INTEGER,
            PRIMARY KEY (order_id, chat_id, message_id)
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS prices (
            product_key TEXT PRIMARY KEY,
            amount INTEGER NOT NULL
        )
    """)
    con.commit()
    con.close()

def wallet(uid):
    con = db()
    con.execute("INSERT OR IGNORE INTO users(uid) VALUES(?)", (uid,))
    amount = con.execute(
        "SELECT wallet FROM users WHERE uid=?", (uid,)
    ).fetchone()[0]
    con.commit()
    con.close()
    return amount

def price(key):
    con = db()
    row = con.execute(
        "SELECT amount FROM prices WHERE product_key=?", (key,)
    ).fetchone()
    con.close()
    if row:
        return row[0]
    return PRODUCTS.get(key, ("", 0, ""))[1]

def new_order(uid, kind, details, amount, method):
    con = db()
    cur = con.execute(
        """INSERT INTO orders(uid,kind,details,amount,method)
           VALUES(?,?,?,?,?)""",
        (uid, kind, details, amount, method)
    )
    order_id = cur.lastrowid
    con.commit()
    con.close()
    return order_id


async def save_order_message(context, order_id, chat_id, message_id):
    con = db()
    con.execute(
        "INSERT OR IGNORE INTO order_messages(order_id,chat_id,message_id) VALUES(?,?,?)",
        (order_id, chat_id, message_id)
    )
    con.commit()
    con.close()


async def delete_order_messages(context, order_id):
    con = db()
    rows = con.execute(
        "SELECT chat_id,message_id FROM order_messages WHERE order_id=?",
        (order_id,)
    ).fetchall()
    con.close()

    for chat_id, message_id in rows:
        try:
            await context.bot.delete_message(
                chat_id=chat_id,
                message_id=message_id
            )
        except Exception:
            pass


def main_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🌐 خرید بسته اینترنت", callback_data="cat_internet"),
         InlineKeyboardButton("📱 خرید شارژ", callback_data="charge_menu")],
        [InlineKeyboardButton("🎮 فروشگاه بازی‌ها", callback_data="cat_game"),
         InlineKeyboardButton("📲 خدمات شبکه‌های اجتماعی", callback_data="cat_social")],
        [InlineKeyboardButton("💰 افزایش موجودی کیف پول", callback_data="deposit"),
         InlineKeyboardButton("👛 موجودی کیف پول", callback_data="balance")],
        [InlineKeyboardButton("📋 تاریخچه سفارش‌ها", callback_data="history"),
         InlineKeyboardButton("🎧 پشتیبانی", callback_data="support")]
    ])

# =====================================
# شروع ربات
# =====================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    await update.message.reply_photo(
        photo="banner-final.png",
        caption=(
            "🌟 به فروشگاه خدمات اینترنتی علیزاده خوش آمدید 🌟\n\n"
            "خرید اینترنت، شارژ، بازی و خدمات شبکه‌های اجتماعی\n"
            "━━━━━━━━━━━━━━\n"
            "━━━━━━━━━━━━━━\n"
            "لطفاً یکی از خدمات را انتخاب کنید:"
        ),
        reply_markup=main_menu()
    )

# =====================================
# پنل مدیریت
# =====================================

def admin_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💰 افزایش موجودی کاربر", callback_data="admin_wallet")],
        [InlineKeyboardButton("🏷 تنظیم قیمت خدمات", callback_data="admin_prices")],
        [InlineKeyboardButton("📋 سفارش‌های در انتظار", callback_data="admin_orders")],
        [InlineKeyboardButton("👥 تعداد کاربران", callback_data="admin_users")],
    ])

async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ شما اجازه ورود ندارید.")
        return
    await update.message.reply_text(
        "👑 پنل مدیریت خدمات اینترنتی علیزاده",
        reply_markup=admin_menu()
    )

# =====================================
# دکمه‌ها
# =====================================

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    uid = q.from_user.id
    data = q.data

    if data == "home":
        await q.message.reply_text("منوی اصلی:", reply_markup=main_menu())

    elif data == "balance":
        await q.message.reply_text(
            f"👛 موجودی کیف پول شما: {wallet(uid):,} تومان"
        )

    elif data == "charge_menu":
        keyboard = [
            [InlineKeyboardButton("افغان بیسیم", callback_data="charge_afn")],
            [InlineKeyboardButton("روشن", callback_data="charge_ro")],
            [InlineKeyboardButton("اتصالات", callback_data="charge_et")],
            [InlineKeyboardButton("ام‌تی‌ان", callback_data="charge_mt")],
            [InlineKeyboardButton("سلام", callback_data="charge_sa")],
            [InlineKeyboardButton("🔙 بازگشت", callback_data="home")]
        ]
        await q.message.reply_text(
            "اپراتور سیم‌کارت را انتخاب کنید:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif data.startswith("charge_"):
        carriers = {
            "charge_afn": "افغان بیسیم",
            "charge_ro": "روشن",
            "charge_et": "اتصالات",
            "charge_mt": "ام‌تی‌ان",
            "charge_sa": "سلام"
        }
        carrier = carriers.get(data)
        if carrier:
            context.user_data["charge_carrier"] = carrier
            context.user_data["waiting_charge_phone"] = True
            await q.message.reply_text(
                f"اپراتور: {carrier}\nلطفاً شماره سیم‌کارت را وارد کنید:"
            )

    elif data == "cat_internet":
        keyboard = [
            [InlineKeyboardButton("افغان بیسیم", callback_data="net_afn")],
            [InlineKeyboardButton("روشن", callback_data="net_ro")],
            [InlineKeyboardButton("اتصالات", callback_data="net_et")],
            [InlineKeyboardButton("ام‌تی‌ان", callback_data="net_mt")],
            [InlineKeyboardButton("سلام", callback_data="net_sa")],
            [InlineKeyboardButton("🔙 بازگشت", callback_data="home")]
        ]
        await q.message.reply_text(
            "اپراتور اینترنت را انتخاب کنید:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif data.startswith("net_"):
        carrier = data[4:]
        keyboard = [
            [InlineKeyboardButton("📅 بسته‌های هفتگی", callback_data="period_week_" + carrier)],
            [InlineKeyboardButton("📆 بسته‌های ماهانه", callback_data="period_month_" + carrier)],
            [InlineKeyboardButton("🔙 بازگشت", callback_data="cat_internet")]
        ]
        await q.message.reply_text(
            "نوع بسته اینترنت را انتخاب کنید:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif data.startswith("period_"):
        parts = data.split("_")
        period = parts[1]
        carrier = parts[2]

        monthly_prefix = {
            "afn": "afn",
            "ro": "ro",
            "et": "et",
            "mt": "mt",
            "sa": "sa"
        }
        weekly_prefix = {
            "afn": "afnw",
            "et": "etw",
            "ro": "row",
            "sa": "saw"
        }

        if period == "month":
            prefix = monthly_prefix.get(carrier)
        else:
            prefix = weekly_prefix.get(carrier)

        keys = []
        if prefix:
            keys = [
                [InlineKeyboardButton(f"{info[0]} - {info[1]:,} تومان", callback_data="prod_" + key)]
                for key, info in PRODUCTS.items()
                if info[2] == "internet" and key.startswith(prefix)
                and (period != "week" or key.startswith(prefix))
            ]

        if keys:
            await q.message.reply_text(
                "بسته‌های " + ("هفتگی" if period == "week" else "ماهانه") + ":",
                reply_markup=InlineKeyboardMarkup(
                    keys + [[InlineKeyboardButton("🔙 بازگشت", callback_data="net_" + carrier)]]
                )
            )
        else:
            await q.message.reply_text(
                "فعلاً بسته‌ای برای این اپراتور در این دوره ثبت نشده است.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 بازگشت", callback_data="net_" + carrier)]
                ])
            )

    elif data.startswith("cat_"):
        category = data[4:]
        keys = [
            [InlineKeyboardButton(f"{info[0]} - {info[1]:,} تومان", callback_data="prod_" + key)]
            for key, info in PRODUCTS.items()
            if info[2] == category
        ]
        keys.append([InlineKeyboardButton("🔙 بازگشت", callback_data="home")])
        await q.message.reply_text(
            "لطفاً خدمت مورد نظر را انتخاب کنید:",
            reply_markup=InlineKeyboardMarkup(keys)
        )

    elif data.startswith("prod_"):
        key = data[5:]
        if key not in PRODUCTS:
            return

        name = PRODUCTS[key][0]
        amount = price(key)

        if amount <= 0:
            await q.message.reply_text(
                "قیمت این خدمت هنوز تعیین نشده است. لطفاً بعداً مراجعه کنید."
            )
            return

        context.user_data["selected_product"] = key
        if PRODUCTS[key][2] == "internet":
            context.user_data["waiting_internet_phone"] = True
            await q.message.reply_text("📱 لطفاً شماره سیم‌کارتی را که می‌خواهید بسته اینترنت روی آن فعال شود وارد کنید:")
            return
        await q.message.reply_text(
            f"🛍 خدمت: {name}\n"
            f"💰 قیمت: {amount:,} تومان\n\n"
            "برای ادامه، روش پرداخت را انتخاب کنید:",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("👛 پرداخت از کیف پول", callback_data="pay_wallet")],
                [InlineKeyboardButton("💳 پرداخت کارت به کارت", callback_data="pay_card")],
                [InlineKeyboardButton("🔙 بازگشت", callback_data="home")]
            ])
        )

    elif data == "pay_wallet":
        key = context.user_data.get("selected_product")
        if not key:
            await q.message.reply_text("لطفاً خدمت را دوباره انتخاب کنید.")
            return

        amount = price(key)
        if wallet(uid) < amount:
            await q.message.reply_text("موجودی کیف پول کافی نیست.")
            return

        name = PRODUCTS[key][0]
        con = db()
        con.execute(
            "UPDATE users SET wallet=wallet-? WHERE uid=?",
            (amount, uid)
        )
        con.commit()
        con.close()

        details = f"{name} | شماره: {context.user_data.get(chr(105)+chr(110)+chr(116)+chr(101)+chr(114)+chr(110)+chr(101)+chr(116)+chr(95)+chr(112)+chr(104)+chr(111)+chr(110)+chr(101), chr(39)+chr(39))}" if PRODUCTS[key][2] == "internet" else name
        order_id = new_order(uid, "خرید", details, amount, "wallet")
        context.user_data["last_order"] = order_id
        context.user_data.pop("selected_product", None)

        await save_order_message(
            context, order_id, q.message.chat_id, q.message.message_id
        )
        sent = await q.message.reply_text(
            f"✅ سفارش شما ثبت شد.\nشماره سفارش: {order_id}\n"
            "در انتظار بررسی مدیریت است."
        )
        await save_order_message(
            context, order_id, sent.chat_id, sent.message_id
        )
        await context.bot.send_message(
            ADMIN_ID,
            f"🛍 سفارش جدید شماره {order_id}\n"
            f"کاربر: {uid}\nخدمت: {details}\nمبلغ: {amount:,} تومان",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ تأیید", callback_data=f"ok_{order_id}")],
                [InlineKeyboardButton("❌ رد", callback_data=f"no_{order_id}")]
            ])
        )

    elif data == "pay_card":
        key = context.user_data.get("selected_product")
        if not key:
            await q.message.reply_text("لطفاً خدمت را دوباره انتخاب کنید.")
            return

        amount = price(key)
        name = PRODUCTS[key][0]
        details = f"{name} | شماره: {context.user_data.get(chr(105)+chr(110)+chr(116)+chr(101)+chr(114)+chr(110)+chr(101)+chr(116)+chr(95)+chr(112)+chr(104)+chr(111)+chr(110)+chr(101), chr(39)+chr(39))}" if PRODUCTS[key][2] == "internet" else name
        order_id = new_order(uid, "خرید", details, amount, "card")
        context.user_data["last_order"] = order_id
        context.user_data.pop("selected_product", None)

        await q.message.reply_text(
            f"💳 اطلاعات پرداخت سفارش {order_id}\n\n"
            f"شماره کارت:\n{CARD_NUMBER}\n"
            f"به نام: {CARD_NAME}\n\n"
            f"مبلغ: {amount:,} تومان\n\n"
            "پس از پرداخت، تصویر رسید را همین‌جا ارسال کنید."
        )
        await context.bot.send_message(
            ADMIN_ID,
            f"🛍 سفارش کارت به کارت شماره {order_id}\n"
            f"کاربر: {uid}\nخدمت: {details}\nمبلغ: {amount:,} تومان"
        )

    elif data == "deposit":
        context.user_data["waiting_amount"] = True
        await q.message.reply_text(
            "مبلغ مورد نظر برای افزایش موجودی را به تومان وارد کنید:"
        )

    elif data == "history":
        con = db()
        rows = con.execute(
            "SELECT id,details,amount,status FROM orders "
            "WHERE uid=? ORDER BY id DESC LIMIT 10",
            (uid,)
        ).fetchall()
        con.close()

        if not rows:
            await q.message.reply_text("هنوز سفارشی ثبت نکرده‌اید.")
        else:
            result = "📋 تاریخچه سفارش‌های شما:\n\n"
            for row in rows:
                result += (
                    f"شماره: {row[0]}\n"
                    f"خدمت: {row[1]}\n"
                    f"مبلغ: {row[2]:,} تومان\n"
                    f"وضعیت: {row[3]}\n\n"
                )
            await q.message.reply_text(result)

    elif data == "support":
        context.user_data["waiting_support"] = True
        await q.message.reply_text(
            "🎧 پیام خود را برای پشتیبانی بنویسید. پیام شما به مدیریت ارسال می‌شود."
        )

    elif data == "admin_wallet":
        if uid != ADMIN_ID:
            return
        context.user_data["admin_wallet"] = True
        await q.message.reply_text(
            "شناسه عددی کاربر و مبلغ را با فاصله بفرستید.\n"
            "مثال: 123456789 500000"
        )

    elif data == "admin_prices":
        if uid != ADMIN_ID:
            return
        keys = [
            [InlineKeyboardButton(info[0], callback_data="setprice_" + key)]
            for key, info in PRODUCTS.items()
        ]
        await q.message.reply_text(
            "خدمتی را برای تغییر قیمت انتخاب کنید:",
            reply_markup=InlineKeyboardMarkup(keys)
        )

    elif data.startswith("setprice_"):
        if uid != ADMIN_ID:
            return
        key = data[9:]
        context.user_data["set_price"] = key
        await q.message.reply_text(
            f"قیمت جدید برای {PRODUCTS[key][0]} را به تومان وارد کنید:"
        )

    elif data == "admin_users":
        if uid != ADMIN_ID:
            return
        con = db()
        count = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        con.close()
        if count <= 100:
            rank = "🥉 برنزی"
        elif count <= 500:
            rank = "🥈 نقره‌ای"
        elif count <= 1000:
            rank = "🥇 طلایی"
        else:
            rank = "💎 الماسی"

        await q.message.reply_text(
            f"👥 تعداد کاربران ثبت‌شده: {count}\n"
            f"🏆 رتبه فروشگاه: {rank}"
        )

    elif data == "admin_orders":
        if uid != ADMIN_ID:
            return
        con = db()
        rows = con.execute(
            "SELECT id,uid,details,amount,status FROM orders "
            "WHERE status IN ('waiting','approved') ORDER BY id DESC LIMIT 15"
        ).fetchall()
        con.close()

        if not rows:
            await q.message.reply_text("سفارشی وجود ندارد.")
        else:
            for row in rows:
                if row[4] == "waiting":
                    keys = [
                        [InlineKeyboardButton("✅ تأیید", callback_data=f"ok_{row[0]}")],
                        [InlineKeyboardButton("❌ رد", callback_data=f"no_{row[0]}")]
                    ]
                else:
                    keys = [
                        [InlineKeyboardButton("📸 ارسال عکس رسید به مشتری", callback_data=f"photo_{row[0]}")]
                    ]
                await q.message.reply_text(
                    f"سفارش: {row[0]}\\nکاربر: {row[1]}\\n"
                    f"خدمت: {row[2]}\\nمبلغ: {row[3]:,} تومان\\nوضعیت: {row[4]}",
                    reply_markup=InlineKeyboardMarkup(keys)
                )

    elif data.startswith("ok_") or data.startswith("no_") or data.startswith("done_") or data.startswith("photo_"):
        if uid != ADMIN_ID:
            return

        action, order_text = data.split("_", 1)
        order_id = int(order_text)

        con = db()
        row = con.execute(
            "SELECT uid,kind,amount,method,status,details,web_user_id FROM orders WHERE id=?",
            (order_id,)
        ).fetchone()

        if not row or (action in ("ok", "no") and row[4] != "waiting") or (action in ("done", "photo") and row[4] != "approved"):
            con.close()
            await q.message.reply_text("این سفارش قبلاً بررسی شده است.")
            return

        user_id, kind, amount, method, status, details, web_user_id = row
        if user_id == 0:
            if action == "ok":
                if kind == "web_deposit" and web_user_id:
                    con.execute(
                        "UPDATE web_users SET wallet=wallet+? WHERE id=?",
                        (amount, web_user_id)
                    )
                con.execute("UPDATE orders SET status='approved' WHERE id=?", (order_id,))
                msg = "✅ سفارش سایت تأیید شد."
            elif action == "no":
                if method == "wallet" and web_user_id:
                    con.execute(
                        "UPDATE web_users SET wallet=wallet+? WHERE id=?",
                        (amount, web_user_id)
                    )
                    msg = "❌ سفارش رد شد؛ مبلغ به کیف پول مشتری برگشت."
                else:
                    msg = "❌ سفارش سایت رد شد."
                con.execute("UPDATE orders SET status='rejected' WHERE id=?", (order_id,))
            elif action == "done":
                con.execute("UPDATE orders SET status='completed' WHERE id=?", (order_id,))
                msg = "✅ سفارش سایت انجام‌شده ثبت شد. برای تحویل با مشتری تماس بگیر."
            else:
                con.close()
                await q.message.reply_text("مشتری سایت تلگرام ندارد؛ برای تحویل با شماره ثبت‌شده تماس بگیر.")
                return

            con.commit()
            con.close()
            await q.message.reply_text(msg)
            return


        if action == "photo":
            context.user_data["admin_receipt_order"] = order_id
            context.user_data["admin_receipt_user"] = user_id
            context.user_data["admin_receipt_details"] = details
            con.close()
            await q.message.reply_text(
                f"📸 حالا عکس رسید سفارش {order_id} را ارسال کن."
            )
            return

        if action == "done":
            await context.bot.send_message(
                user_id,
                f"✅ خرید شما با موفقیت انجام شد.\\n"
                f"شماره سفارش: {order_id}\\n"
                f"خدمت: {details}\\n"
                f"مبلغ: {amount:,} تومان\\n"
                f"وضعیت: انجام شد"
            )
            con.execute("UPDATE orders SET status='completed' WHERE id=?", (order_id,))
            con.commit()
            con.close()
            await q.message.reply_text("✅ رسید نهایی برای مشتری ارسال شد.")
            return

        if action == "no":
            if method == "wallet" and kind != "deposit":
                con.execute(
                    "UPDATE users SET wallet=wallet+? WHERE uid=?",
                    (amount, user_id)
                )
            con.execute(
                "UPDATE orders SET status='rejected' WHERE id=?",
                (order_id,)
            )
            con.commit()
            con.close()
            await context.bot.send_message(
                user_id,
                f"❌ سفارش شماره {order_id} رد شد."
                + ("\nمبلغ به کیف پول شما برگشت داده شد."
                   if method == "wallet" and kind != "deposit" else "")
            )
            await q.message.reply_text("درخواست رد شد.")
            return

        if kind == "deposit":
            con.execute(
                "UPDATE users SET wallet=wallet+? WHERE uid=?",
                (amount, user_id)
            )

        con.execute(
            "UPDATE orders SET status='approved' WHERE id=?",
            (order_id,)
        )
        con.commit()
        con.close()

        await context.bot.send_message(
            user_id,
            f"✅ سفارش شماره {order_id} تأیید شد."
            + (f"\nموجودی جدید: {wallet(user_id):,} تومان"
               if kind == "deposit" else "")
        )
        await q.message.reply_text("سفارش تأیید شد.")

# =====================================
# دریافت پیام‌ها و رسیدها
# =====================================

async def messages(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    text = update.message.text.strip()

    if context.user_data.get("waiting_internet_phone"):
        phone = text.replace(" ", "").replace("-", "")
        clean_phone = phone[1:] if phone.startswith("+") else phone
        if not clean_phone.isdigit() or not 9 <= len(clean_phone) <= 15:
            await update.message.reply_text("شماره موبایل معتبر نیست. دوباره وارد کنید:")
            return
        context.user_data.pop("waiting_internet_phone", None)
        context.user_data["internet_phone"] = phone
        key = context.user_data.get("selected_product")
        if not key:
            await update.message.reply_text("لطفاً بسته را دوباره انتخاب کنید.")
            return
        name = PRODUCTS[key][0]
        amount = price(key)
        await update.message.reply_text(
            f"🛍 خدمت: {name}\\n📱 شماره سیم‌کارت: {phone}\\n💰 قیمت: {amount:,} تومان\\n\\nروش پرداخت را انتخاب کنید:",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("👛 پرداخت از کیف پول", callback_data="pay_wallet")],
                [InlineKeyboardButton("💳 پرداخت کارت به کارت", callback_data="pay_card")],
                [InlineKeyboardButton("🔙 بازگشت", callback_data="home")]
            ])
        )
        return

    if context.user_data.get("waiting_charge_phone"):
        phone = text.replace(" ", "").replace("-", "")
        clean_phone = phone[1:] if phone.startswith("+") else phone

        if not clean_phone.isdigit() or not 9 <= len(clean_phone) <= 15:
            await update.message.reply_text("شماره موبایل معتبر نیست. دوباره وارد کنید:")
            return

        context.user_data.pop("waiting_charge_phone", None)
        context.user_data["charge_phone"] = phone
        context.user_data["waiting_charge_amount"] = True

        await update.message.reply_text(
            "مبلغ شارژ را به افغانی وارد کنید.\n"
            "از ۵۰ تا ۱۰۰۰ افغانی، فقط مضرب‌های ۵۰ مجاز است.\n"
            "مثال: ۵۰، ۱۰۰، ۱۵۰"
        )
        return

    if context.user_data.get("waiting_charge_amount"):
        try:
            afn = int(text.replace(",", "").replace("،", "").strip())
            if afn < 50 or afn > 1000 or afn % 50 != 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text(
                "مبلغ نامعتبر است. از ۵۰ تا ۱۰۰۰ افغانی، مضرب ۵۰ وارد کنید."
            )
            return

        context.user_data.pop("waiting_charge_amount", None)
        carrier = context.user_data.pop("charge_carrier", "نامشخص")
        phone = context.user_data.pop("charge_phone", "")
        toman = (afn // 50) * 270000
        details = f"شارژ {carrier} | شماره: {phone} | مبلغ: {afn} افغانی"

        order_id = new_order(uid, "charge", details, toman, "card")
        context.user_data["last_order"] = order_id

        await update.message.reply_text(
            f"🧾 سفارش شارژ ثبت شد.\n"
            f"اپراتور: {carrier}\n"
            f"شماره: {phone}\n"
            f"شارژ: {afn} افغانی\n"
            f"مبلغ پرداخت: {toman:,} تومان\n"
            f"شماره سفارش: {order_id}\n\n"
            f"💳 شماره کارت: {CARD_NUMBER}\n"
            f"به نام: {CARD_NAME}\n\n"
            "پس از پرداخت، تصویر رسید را ارسال کنید."
        )

        await context.bot.send_message(
            ADMIN_ID,
            f"📱 سفارش شارژ جدید\n"
            f"شماره سفارش: {order_id}\n"
            f"کاربر: {uid}\n"
            f"اپراتور: {carrier}\n"
            f"شماره: {phone}\n"
            f"شارژ: {afn} افغانی\n"
            f"مبلغ: {toman:,} تومان"
        )
        return

    if context.user_data.get("waiting_amount"):
        context.user_data.pop("waiting_amount", None)
        try:
            amount = int(text.replace(",", ""))
            if amount <= 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text("مبلغ معتبر وارد کنید.")
            return

        order_id = new_order(
            uid, "deposit", "افزایش موجودی کیف پول", amount, "card"
        )
        context.user_data["last_order"] = order_id

        await update.message.reply_text(
            f"💳 شماره کارت: {CARD_NUMBER}\n"
            f"به نام: {CARD_NAME}\n"
            f"مبلغ: {amount:,} تومان\n"
            f"شماره درخواست: {order_id}\n\n"
            "پس از پرداخت، تصویر رسید را ارسال کنید."
        )
        await context.bot.send_message(
            ADMIN_ID,
            f"💰 درخواست افزایش موجودی\n"
            f"شماره: {order_id}\nکاربر: {uid}\n"
            f"مبلغ: {amount:,} تومان"
        )
        return

    if context.user_data.get("set_price") and uid == ADMIN_ID:
        key = context.user_data.pop("set_price")
        try:
            amount = int(text.replace(",", ""))
            if amount < 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text("فقط عدد معتبر وارد کنید.")
            return

        con = db()
        con.execute(
            "INSERT OR REPLACE INTO prices(product_key,amount) VALUES(?,?)",
            (key, amount)
        )
        con.commit()
        con.close()
        await update.message.reply_text(
            f"✅ قیمت {PRODUCTS[key][0]} ثبت شد: {amount:,} تومان"
        )
        return

    if context.user_data.get("admin_wallet") and uid == ADMIN_ID:
        context.user_data.pop("admin_wallet", None)
        try:
            user_id, amount = map(int, text.split())
            if amount <= 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text(
                "فرمت اشتباه است. مثال:\n123456789 500000"
            )
            return

        con = db()
        con.execute("INSERT OR IGNORE INTO users(uid) VALUES(?)", (user_id,))
        con.execute(
            "UPDATE users SET wallet=wallet+? WHERE uid=?",
            (amount, user_id)
        )
        con.commit()
        con.close()

        await update.message.reply_text("✅ موجودی کاربر افزایش یافت.")
        await context.bot.send_message(
            user_id, f"💰 مبلغ {amount:,} تومان به کیف پول شما اضافه شد."
        )
        return

    if context.user_data.get("waiting_support"):
        context.user_data.pop("waiting_support", None)
        await context.bot.send_message(
            ADMIN_ID,
            f"🎧 پیام پشتیبانی جدید\nشناسه کاربر: {uid}\n\n{text}"
        )
        await update.message.reply_text(
            "✅ پیام شما برای پشتیبانی ارسال شد."
        )
        return

    if uid == ADMIN_ID and text.startswith("پاسخ "):
        parts = text.split(" ", 2)
        if len(parts) == 3:
            try:
                user_id = int(parts[1])
                await context.bot.send_message(
                    user_id, "🎧 پاسخ پشتیبانی:\n\n" + parts[2]
                )
                await update.message.reply_text("✅ پاسخ ارسال شد.")
            except Exception:
                await update.message.reply_text("ارسال پاسخ انجام نشد.")
        return

    await update.message.reply_text(
        "برای استفاده از خدمات، دستور /start را بزنید."
    )

async def setbanner(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    context.user_data["set_banner"] = True
    await update.message.reply_text("لطفاً عکس بنر جدید را ارسال کنید.")

async def receipts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    if uid == ADMIN_ID and context.user_data.get("admin_receipt_order"):
        order_id = context.user_data["admin_receipt_order"]
        con = db()
        row = con.execute(
            "SELECT uid,details,status FROM orders WHERE id=?",
            (order_id,)
        ).fetchone()

        if not row or row[2] != "approved":
            con.close()
            context.user_data.pop("admin_receipt_order", None)
            await update.message.reply_text("این سفارش دیگر در وضعیت تأییدشده نیست.")
            return

        user_id, details, status = row

        await context.bot.send_photo(
            chat_id=user_id,
            photo=update.message.photo[-1].file_id,
            caption=f"✅ رسید خرید شما\\nشماره سفارش: {order_id}\\nخدمت: {details}\\nخرید شما انجام شد."
        )

        con.execute(
            "UPDATE orders SET status='completed', receipt=2 WHERE id=?",
            (order_id,)
        )
        con.commit()
        con.close()

        context.user_data.pop("admin_receipt_order", None)
        await update.message.reply_text("✅ عکس رسید برای مشتری ارسال شد.")
        return
    if uid == ADMIN_ID and context.user_data.pop("set_banner", False):
        photo = await update.message.photo[-1].get_file()
        await photo.download_to_drive(custom_path="banner-final.png")
        await update.message.reply_text("✅ بنر جدید ذخیره شد.")
        return

    order_id = context.user_data.get("last_order")

    if not order_id:
        await update.message.reply_text(
            "ابتدا یک سفارش یا درخواست افزایش موجودی ثبت کنید."
        )
        return

    con = db()
    row = con.execute(
        "SELECT uid,status FROM orders WHERE id=?", (order_id,)
    ).fetchone()

    if not row or row[0] != uid or row[1] != "waiting":
        con.close()
        await update.message.reply_text("سفارش معتبر در انتظار رسید وجود ندارد.")
        return

    con.execute("UPDATE orders SET receipt=1 WHERE id=?", (order_id,))
    con.commit()
    con.close()

    await context.bot.send_photo(
        ADMIN_ID,
        photo=update.message.photo[-1].file_id,
        caption=f"🧾 رسید سفارش {order_id}\nشناسه کاربر: {uid}",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ تأیید", callback_data=f"ok_{order_id}")],
     
            [InlineKeyboardButton("❌ رد", callback_data=f"no_{order_id}")]
        ])
    )
    await update.message.reply_text(
        "✅ رسید دریافت شد و برای مدیریت ارسال گردید."
    )
    context.user_data.pop("last_order", None)


def main():
    setup()
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("setbanner", setbanner))
    app.add_handler(CommandHandler("admin", admin))
    app.add_handler(CallbackQueryHandler(buttons))
    app.add_handler(MessageHandler(filters.PHOTO, receipts))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, messages))

    print("ربات خدمات اینترنتی علیزاده فعال شد.")
    app.run_polling()


if __name__ == "__main__":
    main()


def main():
    setup()
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("setbanner", setbanner))
    app.add_handler(CommandHandler("admin", admin))
    app.add_handler(CallbackQueryHandler(buttons))
    app.add_handler(MessageHandler(filters.PHOTO, receipts))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, messages))

    print("ربات خدمات اینترنتی علیزاده فعال شد.")
    app.run_polling()


if __name__ == "__main__":
    main()
