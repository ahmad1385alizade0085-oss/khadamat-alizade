from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs
import json
import sqlite3
import asyncio
import base64
import re
import os
import bot
import secrets
import hashlib
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash

DB_NAME = bot.DB_NAME
ADMIN_ID = bot.ADMIN_ID


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def get_web_user(handler):
    cookie = handler.headers.get("Cookie", "")
    match = re.search(r"session=([^;]+)", cookie)
    if not match:
        return None

    con = sqlite3.connect(DB_NAME)
    con.row_factory = sqlite3.Row
    row = con.execute("""
        SELECT web_users.id, web_users.phone, web_users.wallet
        FROM web_sessions
        JOIN web_users ON web_users.id = web_sessions.user_id
        WHERE web_sessions.token_hash = ?
        AND web_sessions.expires_at > ?
    """, (hash_token(match.group(1)), datetime.now().isoformat())).fetchone()
    con.close()
    return dict(row) if row else None


def create_session(user_id):
    token = secrets.token_urlsafe(32)
    expires = (datetime.now() + timedelta(days=30)).isoformat()
    con = sqlite3.connect(DB_NAME)
    con.execute(
        "INSERT INTO web_sessions(token_hash,user_id,expires_at) VALUES(?,?,?)",
        (hash_token(token), user_id, expires)
    )
    con.commit()
    con.close()
    return token


class WebsiteHandler(BaseHTTPRequestHandler):

    def send_json(self, data, status=200):
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/api/me":
            user = get_web_user(self)
            if not user:
                return self.send_json({"error": "ابتدا وارد حساب شوید"}, 401)
            return self.send_json({"success": True, "user": user})

        if self.path == "/api/orders":
            user = get_web_user(self)
            if not user:
                return self.send_json({"error": "ابتدا وارد حساب شوید"}, 401)

            con = sqlite3.connect(DB_NAME)
            con.row_factory = sqlite3.Row
            rows = con.execute("""
                SELECT id, kind, details, amount, status, method, created_at
                FROM orders
                WHERE web_user_id = ?
                ORDER BY id DESC
            """, (user["id"],)).fetchall()
            con.close()
            return self.send_json([dict(row) for row in rows])

        if self.path == "/api/orders":
            user = get_web_user(self)
            if not user:
                return self.send_json({"error": "ابتدا وارد حساب شوید"}, 401)

            con = sqlite3.connect(DB_NAME)
            con.row_factory = sqlite3.Row
            rows = con.execute("""
                SELECT id, kind, details, amount, status, method, created_at
                FROM orders
                WHERE web_user_id=?
                ORDER BY id DESC
            """, (user["id"],)).fetchall()
            con.close()
            return self.send_json([dict(row) for row in rows])

        if self.path == "/api/products":
            products = []
            for key, info in bot.PRODUCTS.items():
                amount = bot.price(key)
                if amount > 0:
                    products.append({
                        "key": key,
                        "name": info[0],
                        "price": amount,
                        "type": info[2]
                    })
            return self.send_json(products)

        if self.path in ("/", "/order.html"):
            try:
                with open("order.html", "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except FileNotFoundError:
                self.send_error(404)
            return

        self.send_error(404)

    def do_POST(self):
        if self.path in ("/api/register", "/api/login"):
            try:
                length = int(self.headers.get("Content-Length", 0))
                if length > 10000:
                    return self.send_json({"error": "اطلاعات ارسالی بیش از حد است"}, 413)

                data = json.loads(self.rfile.read(length).decode("utf-8"))
                phone = str(data.get("phone", "")).strip()
                password = str(data.get("password", ""))

                if not re.fullmatch(r"\+?[0-9]{8,15}", phone):
                    return self.send_json({"error": "شماره تلفن معتبر نیست"}, 400)
                if len(password) < 8:
                    return self.send_json({"error": "رمز عبور باید حداقل ۸ حرف باشد"}, 400)

                con = sqlite3.connect(DB_NAME)

                if self.path == "/api/register":
                    try:
                        cur = con.execute(
                            "INSERT INTO web_users(phone,password_hash) VALUES(?,?)",
                            (phone, generate_password_hash(password))
                        )
                        user_id = cur.lastrowid
                        con.commit()
                    except sqlite3.IntegrityError:
                        con.close()
                        return self.send_json({"error": "این شماره قبلاً ثبت شده است"}, 409)
                else:
                    row = con.execute(
                        "SELECT id,password_hash FROM web_users WHERE phone=?",
                        (phone,)
                    ).fetchone()
                    if not row or not check_password_hash(row[1], password):
                        con.close()
                        return self.send_json({"error": "شماره یا رمز اشتباه است"}, 401)
                    user_id = row[0]

                con.close()
                token = create_session(user_id)

                raw = json.dumps(
                    {"success": True, "message": "ورود موفق بود"},
                    ensure_ascii=False
                ).encode("utf-8")

                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Set-Cookie", f"session={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age=2592000")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            except Exception as e:
                print("خطای ثبت‌نام یا ورود:", repr(e))
                return self.send_json({"error": "عملیات انجام نشد"}, 500)

        if self.path == "/api/buy":
            try:
                user = get_web_user(self)
                if not user:
                    return self.send_json({"error": "ابتدا وارد حساب شوید"}, 401)

                length = int(self.headers.get("Content-Length", 0))
                if length > 10000:
                    return self.send_json({"error": "اطلاعات ارسالی بیش از حد است"}, 413)

                data = json.loads(self.rfile.read(length).decode("utf-8"))
                key = str(data.get("product", "")).strip()
                target_phone = str(data.get("target_phone", "")).strip()

                if not re.fullmatch(r"07[0-9]{8}", target_phone):
                    return self.send_json({"error": "شماره مقصد باید دقیقاً ۱۰ رقم باشد و با 07 شروع شود"}, 400)

                product = bot.PRODUCTS.get(key)

                if not product:
                    return self.send_json({"error": "محصول معتبر نیست"}, 400)

                amount = bot.price(key)
                if amount <= 0:
                    return self.send_json({"error": "قیمت محصول مشخص نیست"}, 400)

                con = sqlite3.connect(DB_NAME)
                try:
                    con.execute("BEGIN IMMEDIATE")
                    cur = con.execute(
                        "UPDATE web_users SET wallet=wallet-? WHERE id=? AND wallet>=?",
                        (amount, user["id"], amount)
                    )
                    if cur.rowcount != 1:
                        con.rollback()
                        con.close()
                        return self.send_json({"error": "موجودی کیف پول کافی نیست"}, 400)

                    details = f"{product[0]} | مشتری: {user['phone']} | شماره مقصد: {target_phone}"
                    cur = con.execute(
                        """INSERT INTO orders
                           (uid,kind,details,amount,method,status,receipt,web_user_id,created_at)
                           VALUES(0,?,?,?,?, 'waiting',0,?,datetime('now','localtime'))""",
                        ("خرید اینترنتی", details, amount, "wallet", user["id"])
                    )
                    order_id = cur.lastrowid
                    con.commit()
                    balance = con.execute(
                        "SELECT wallet FROM web_users WHERE id=?",
                        (user["id"],)
                    ).fetchone()[0]
                except Exception:
                    con.rollback()
                    con.close()
                    raise
                con.close()

                async def notify_admin():
                    application = bot.Application.builder().token(bot.TOKEN).build()
                    await application.initialize()
                    try:
                        await application.bot.send_message(
                            chat_id=ADMIN_ID,
                            text=(
                                f"🛍 سفارش جدید سایت با کیف پول\n"
                                f"شماره سفارش: {order_id}\n"
                                f"مشتری: {user['phone']}\n"
                                f"شماره مقصد: {target_phone}\n"
                                f"خدمت: {product[0]}\n"
                                f"مبلغ: {amount:,} تومان\n"
                                f"روش پرداخت: کیف پول"
                            ),
                            reply_markup=bot.InlineKeyboardMarkup([
                                [bot.InlineKeyboardButton("✅ تأیید", callback_data=f"ok_{order_id}")],
                                [bot.InlineKeyboardButton("❌ رد و برگشت پول", callback_data=f"no_{order_id}")]
                            ])
                        )
                    finally:
                        await application.shutdown()

                asyncio.run(notify_admin())
                return self.send_json({
                    "success": True,
                    "order_id": order_id,
                    "wallet": balance,
                    "message": "سفارش ثبت شد و برای مدیریت ارسال گردید"
                })

            except Exception as e:
                print("خطای خرید کیف پول سایت:", repr(e))
                return self.send_json({"error": "ثبت خرید انجام نشد"}, 500)

        if self.path == "/api/deposit":
            try:
                user = get_web_user(self)
                if not user:
                    return self.send_json({"error": "ابتدا وارد حساب شوید"}, 401)

                length = int(self.headers.get("Content-Length", 0))
                if length > 7 * 1024 * 1024:
                    return self.send_json({"error": "حجم رسید بیش از حد است"}, 413)

                data = json.loads(self.rfile.read(length).decode("utf-8"))
                amount = int(data.get("amount", 0))
                receipt = str(data.get("receipt", ""))

                if amount < 1000:
                    return self.send_json({"error": "مبلغ باید حداقل ۱۰۰۰ تومان باشد"}, 400)

                match = re.match(r"data:image/(png|jpeg|jpg);base64,(.+)", receipt)
                if not match:
                    return self.send_json({"error": "عکس رسید معتبر نیست"}, 400)

                image_data = base64.b64decode(match.group(2), validate=True)
                if len(image_data) > 5 * 1024 * 1024:
                    return self.send_json({"error": "عکس باید کمتر از ۵ مگابایت باشد"}, 400)

                con = sqlite3.connect(DB_NAME)
                cur = con.execute(
                    """INSERT INTO orders
                       (uid,kind,details,amount,method,status,receipt,web_user_id,created_at)
                       VALUES(0,'web_deposit',?,?, 'card','waiting',1,?,datetime('now','localtime'))""",
                    (f"شارژ کیف پول سایت | شماره مشتری: {user['phone']}",
                     amount, user["id"])
                )
                order_id = cur.lastrowid
                con.commit()
                con.close()

                async def notify_admin():
                    application = bot.Application.builder().token(bot.TOKEN).build()
                    await application.initialize()
                    try:
                        await application.bot.send_message(
                            chat_id=ADMIN_ID,
                            text=(
                                f"💳 درخواست شارژ کیف پول سایت\n"
                                f"شماره سفارش: {order_id}\n"
                                f"مشتری: {user['phone']}\n"
                                f"مبلغ: {amount:,} تومان\n"
                                f"لطفاً رسید را بررسی کن."
                            ),
                            reply_markup=bot.InlineKeyboardMarkup([
                                [bot.InlineKeyboardButton("✅ تأیید شارژ", callback_data=f"ok_{order_id}")],
                                [bot.InlineKeyboardButton("❌ رد درخواست", callback_data=f"no_{order_id}")]
                            ])
                        )
                        await application.bot.send_photo(
                            chat_id=ADMIN_ID,
                            photo=image_data,
                            caption=f"🧾 رسید شارژ کیف پول سفارش سایت شماره {order_id}"
                        )
                    finally:
                        await application.shutdown()

                asyncio.run(notify_admin())
                return self.send_json({
                    "success": True,
                    "order_id": order_id,
                    "message": "رسید ارسال شد؛ پس از تأیید مدیریت کیف پول شارژ می‌شود."
                })

            except Exception as e:
                print("خطای شارژ کیف پول سایت:", repr(e))
                return self.send_json({"error": "ارسال درخواست شارژ انجام نشد"}, 500)

        if self.path == "/api/logout":
            cookie = self.headers.get("Cookie", "")
            match = re.search(r"session=([^;]+)", cookie)
            if match:
                con = sqlite3.connect(DB_NAME)
                con.execute(
                    "DELETE FROM web_sessions WHERE token_hash=?",
                    (hash_token(match.group(1)),)
                )
                con.commit()
                con.close()
            raw = b'{"success":true}'
            self.send_response(200)
            self.send_header("Set-Cookie", "session=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0")
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        if self.path != "/api/order":
            return self.send_json({"error": "آدرس نامعتبر است"}, 404)


        if self.path != "/api/order":
            return self.send_json({"error": "آدرس نامعتبر است"}, 404)

        try:
            length = int(self.headers.get("Content-Length", 0))
            if length > 7 * 1024 * 1024:
                return self.send_json({"error": "حجم فایل زیاد است"}, 413)

            raw = self.rfile.read(length)
            data = json.loads(raw.decode("utf-8"))

            customer = str(data.get("customer", "")).strip()
            phone = str(data.get("phone", "")).strip()
            key = str(data.get("product", "")).strip()
            receipt = str(data.get("receipt", ""))

            if not customer or not phone or not key or not receipt:
                return self.send_json({"error": "همه اطلاعات و عکس رسید لازم است"}, 400)

            product = bot.PRODUCTS.get(key)
            if not product:
                return self.send_json({"error": "بسته انتخاب‌شده معتبر نیست"}, 400)

            amount = bot.price(key)
            if amount <= 0:
                return self.send_json({"error": "قیمت این خدمت مشخص نیست"}, 400)

            if not receipt.startswith("data:image/"):
                return self.send_json({"error": "عکس رسید معتبر نیست"}, 400)

            match = re.match(r"data:image/(png|jpeg|jpg);base64,(.+)", receipt)
            if not match:
                return self.send_json({"error": "فرمت عکس باید JPG یا PNG باشد"}, 400)

            image_data = base64.b64decode(match.group(2), validate=True)
            if len(image_data) > 5 * 1024 * 1024:
                return self.send_json({"error": "عکس باید کمتر از ۵ مگابایت باشد"}, 400)

            user = get_web_user(self)
            if not user:
                return self.send_json({"error": "ابتدا وارد حساب مشتری شوید"}, 401)

            details = f"{product[0]} | نام: {customer} | شماره: {phone}"

            con = sqlite3.connect(DB_NAME)
            cur = con.execute(
                """INSERT INTO orders(uid,kind,details,amount,method,status,receipt,web_user_id,created_at)
                   VALUES(?,?,?,?,?,'waiting',1,?,datetime('now','localtime'))""",
                (0, "خرید اینترنتی", details, amount, "card", user["id"])
            )
            order_id = cur.lastrowid
            con.commit()
            con.close()

            async def notify_admin():
                application = bot.Application.builder().token(bot.TOKEN).build()
                await application.initialize()
                try:
                    await application.bot.send_message(
                        chat_id=ADMIN_ID,
                        text=(
                            f"🛍 سفارش جدید سایت\n"
                            f"شماره سفارش: {order_id}\n"
                            f"مشتری: {customer}\n"
                            f"شماره: {phone}\n"
                            f"خدمت: {product[0]}\n"
                            f"مبلغ: {amount:,} تومان\n"
                            f"روش پرداخت: کارت به کارت\n"
                            f"🧾 عکس رسید در پیام بعدی ارسال می‌شود."
                        )
                    )
                    await application.bot.send_photo(
                        chat_id=ADMIN_ID,
                        photo=image_data,
                        caption=f"🧾 رسید پرداخت سفارش سایت شماره {order_id}",
                        reply_markup=bot.InlineKeyboardMarkup([
                            [bot.InlineKeyboardButton("✅ تأیید", callback_data=f"ok_{order_id}")],
                            [bot.InlineKeyboardButton("❌ رد", callback_data=f"no_{order_id}")]
                        ])
                    )
                finally:
                    await application.shutdown()

            asyncio.run(notify_admin())

            return self.send_json({
                "success": True,
                "order_id": order_id,
                "message": "سفارش و رسید برای مدیریت ارسال شد"
            })

        except Exception as e:
            print("خطای سفارش سایت:", repr(e))
            return self.send_json({"error": "ثبت سفارش انجام نشد؛ لطفاً دوباره تلاش کنید"}, 500)

    def log_message(self, format, *args):
        print(format % args)


print("سایت خدمات اینترنتی علیزاده آماده است: http://127.0.0.1:8000")
port = int(os.environ.get("PORT", 8000))
HTTPServer(("0.0.0.0", port), WebsiteHandler).serve_forever()
