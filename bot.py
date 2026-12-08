"""Telegram bot: cek tanggal pembuatan akun MLBB via User ID + Server ID.

Run:  ./venv/bin/python bot.py
Config via .env (see .env.example). Needs BOT_TOKEN from @BotFather.
Data source: checker.check() (Ryzumi primary, GoPay fallback).
"""
from __future__ import annotations

import asyncio
import datetime as dt
import html
import logging
import os
import re
import sqlite3

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import Message
from dotenv import load_dotenv

import checker

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("mlbb-bot")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_IDS = {int(x) for x in re.findall(r"\d+", os.getenv("ADMIN_IDS", ""))}
FREE_DAILY_LIMIT = int(os.getenv("FREE_DAILY_LIMIT", "3"))
RYZUMI_BASE = os.getenv("RYZUMI_BASE", checker.RYZUMI_BASE).strip()
DB_PATH = os.getenv("DB_PATH", os.path.join(os.path.dirname(__file__), "bot.db"))
WIB = checker.WIB

dp = Dispatcher()


# ----------------------------- storage ------------------------------------
def db():
    con = sqlite3.connect(DB_PATH)
    con.execute("""CREATE TABLE IF NOT EXISTS checks(
        user_id INTEGER, day TEXT, n INTEGER DEFAULT 0,
        PRIMARY KEY(user_id, day))""")
    con.execute("""CREATE TABLE IF NOT EXISTS users(
        user_id INTEGER PRIMARY KEY, username TEXT, first_seen TEXT, checks INTEGER DEFAULT 0)""")
    return con


def today() -> str:
    return dt.datetime.now(WIB).strftime("%Y-%m-%d")


def is_admin(uid: int) -> bool:
    return uid in ADMIN_IDS


def quota_left(uid: int) -> int:
    if is_admin(uid):
        return 10**9
    with db() as con:
        row = con.execute("SELECT n FROM checks WHERE user_id=? AND day=?",
                          (uid, today())).fetchone()
    used = row[0] if row else 0
    return max(0, FREE_DAILY_LIMIT - used)


def consume(uid: int):
    with db() as con:
        con.execute("INSERT INTO checks(user_id,day,n) VALUES(?,?,1) "
                    "ON CONFLICT(user_id,day) DO UPDATE SET n=n+1", (uid, today()))
        con.execute("INSERT INTO users(user_id,first_seen,checks) VALUES(?,?,1) "
                    "ON CONFLICT(user_id) DO UPDATE SET checks=checks+1",
                    (uid, dt.datetime.now(WIB).isoformat()))


def touch_user(uid: int, username: str | None):
    with db() as con:
        con.execute("INSERT INTO users(user_id,username,first_seen) VALUES(?,?,?) "
                    "ON CONFLICT(user_id) DO UPDATE SET username=excluded.username",
                    (uid, username or "", dt.datetime.now(WIB).isoformat()))


# ----------------------------- formatting ---------------------------------
def esc(s: str) -> str:
    return html.escape(str(s))


def format_result(r: checker.CheckResult) -> str:
    lines = ["✅ <b>AKUN DITEMUKAN</b>", ""]
    lines.append(f"👤 <b>Nickname:</b> {esc(r.nickname)}")
    lines.append(f"🆔 <b>User ID:</b> <code>{esc(r.user_id)}</code>")
    lines.append(f"🌐 <b>Server ID:</b> <code>{esc(r.zone_id)}</code>")
    if r.has_creation_date:
        lines.append(f"📅 <b>Dibuat:</b> {esc(r.created_str())}")
        lines.append(f"⏳ <b>Usia akun:</b> {esc(r.age_str())}")
    if r.create_country:
        lines.append(f"🌍 <b>Negara dibuat:</b> {esc(checker.country_name(r.create_country))}")
    if r.last_login:
        ll = r.last_login.astimezone(WIB).strftime("%d-%m-%Y %H:%M")
        extra = f" ({esc(checker.country_name(r.last_login_country))})" if r.last_login_country else ""
        lines.append(f"🔑 <b>Login terakhir:</b> {esc(ll)} WIB{extra}")
    if not r.has_creation_date:
        lines.append("")
        lines.append("ℹ️ Tanggal pembuatan belum tersedia dari sumber cadangan. "
                     "Coba lagi nanti untuk hasil lengkap.")
    return "\n".join(lines)


HELP_TEXT = (
    "🤖 <b>Cek Tanggal Pembuatan Akun MLBB</b>\n\n"
    "Cukup kirim <b>User ID</b> dan <b>Server ID</b> — tanpa login, tanpa kasih akun. "
    "Aman: kami hanya membaca data profil publik.\n\n"
    "<b>Cara pakai:</b>\n"
    "• <code>/check 12345678 2201</code>\n"
    "• atau langsung: <code>12345678 2201</code>\n"
    "• atau format game: <code>12345678 (2201)</code>\n\n"
    "ID & Server ada di profil MLBB kamu (pojok kiri atas).\n\n"
    f"🎁 Gratis {FREE_DAILY_LIMIT} cek/hari. Ketik /quota untuk sisa kuota.\n"
    "Butuh unlimited? Hubungi admin."
)


def parse_ids(text: str) -> tuple[str, str] | None:
    nums = re.findall(r"\d+", text or "")
    # drop a leading bot-command token like /check@name (no digits) automatically
    if len(nums) >= 2:
        return nums[0], nums[1]
    return None


# ----------------------------- handlers -----------------------------------
@dp.message(CommandStart())
async def cmd_start(m: Message):
    touch_user(m.from_user.id, m.from_user.username)
    await m.answer(HELP_TEXT)


@dp.message(Command("help"))
async def cmd_help(m: Message):
    await m.answer(HELP_TEXT)


@dp.message(Command("quota"))
async def cmd_quota(m: Message):
    left = quota_left(m.from_user.id)
    if is_admin(m.from_user.id):
        await m.answer("👑 Admin: kuota unlimited.")
    else:
        await m.answer(f"🎁 Sisa kuota gratis hari ini: <b>{left}</b> / {FREE_DAILY_LIMIT} cek.")


@dp.message(Command("stats"))
async def cmd_stats(m: Message):
    if not is_admin(m.from_user.id):
        return
    with db() as con:
        users = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        total = con.execute("SELECT COALESCE(SUM(checks),0) FROM users").fetchone()[0]
        today_n = con.execute("SELECT COALESCE(SUM(n),0) FROM checks WHERE day=?",
                              (today(),)).fetchone()[0]
    await m.answer(f"📊 <b>Statistik</b>\nUser: {users}\nTotal cek: {total}\nCek hari ini: {today_n}")


@dp.message(Command("check"))
async def cmd_check(m: Message):
    await do_check(m, m.text or "")


@dp.message(F.text & ~F.text.startswith("/"))
async def plain_text(m: Message):
    ids = parse_ids(m.text)
    if ids:
        await do_check(m, m.text)
    else:
        await m.answer("Kirim User ID + Server ID ya. Contoh: <code>12345678 2201</code>\n"
                       "Ketik /help untuk panduan.")


async def do_check(m: Message, text: str):
    uid = m.from_user.id
    touch_user(uid, m.from_user.username)
    ids = parse_ids(text)
    if not ids:
        await m.answer("Format: <code>/check UserID ServerID</code>\nContoh: <code>/check 12345678 2201</code>")
        return
    if quota_left(uid) <= 0:
        await m.answer(f"😅 Kuota gratis hari ini habis ({FREE_DAILY_LIMIT} cek/hari). "
                       "Coba lagi besok, atau hubungi admin untuk unlimited.")
        return

    user_id, zone_id = ids
    wait = await m.answer("🔎 Mengecek akun…")
    try:
        r = await asyncio.to_thread(checker.check, user_id, zone_id, 25.0, RYZUMI_BASE)
    except checker.WhitelistRequired as e:
        if is_admin(uid):
            await wait.edit_text(
                "⚙️ <b>Sumber data belum aktif.</b>\n\n"
                f"IP server <code>{esc(e.ip)}</code> belum di-whitelist di Ryzumi.\n"
                "1. Daftar/login di api.ryzumi.net\n"
                "2. Buka dashboard → Whitelist IP\n"
                f"3. Tambahkan <code>{esc(e.ip)}</code>\n\n"
                "Setelah itu cek langsung jalan.")
        else:
            await wait.edit_text("🙏 Layanan sedang dalam persiapan. Coba lagi nanti ya.")
        return
    except checker.AccountNotFound as e:
        await wait.edit_text(f"❌ {esc(e.message)}")
        return
    except checker.CheckError as e:
        await wait.edit_text(f"⚠️ {esc(e.message)}")
        return
    except Exception as e:
        log.exception("check failed")
        await wait.edit_text("⚠️ Terjadi kesalahan. Coba lagi sebentar.")
        return

    consume(uid)
    left = quota_left(uid)
    footer = "" if is_admin(uid) else f"\n\n🎁 Sisa kuota hari ini: {left}"
    try:
        await wait.edit_text(format_result(r) + footer)
    except Exception:
        await m.answer(format_result(r) + footer)


async def main():
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN kosong. Isi di .env (dapat dari @BotFather).")
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    me = await bot.get_me()
    log.info("Bot @%s started. admins=%s free_limit=%s", me.username, ADMIN_IDS, FREE_DAILY_LIMIT)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
