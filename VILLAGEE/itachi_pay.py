#!/usr/bin/env python3
"""itachi_pay.py — the only deposit method: Itachi Pay (UPI, Binance Pay, crypto address)."""
import os, time, json, math, asyncio
from html import escape
import aiohttp
from telegram import InlineKeyboardMarkup

BASE = os.getenv("ITACHI_BASE", "https://itachi.pay-gateway.cyou").rstrip("/")
DEAD = ("expired", "failed", "cancelled", "canceled", "timeout")
_state = {}      # (bot, uid) -> pending text input
_coins = {}      # (bot, uid) -> coins list
_watchers = {}   # (bot, token) -> task

class ItachiError(Exception):
    pass

def init_table():
    cur.execute("""CREATE TABLE IF NOT EXISTS itachi_payments(
        token TEXT PRIMARY KEY, user_id INTEGER, price_inr INTEGER, method TEXT,
        pay_amount TEXT, currency TEXT, status TEXT DEFAULT 'pending', utr TEXT, txn_id TEXT,
        chat_id INTEGER, msg_id INTEGER, expires_at REAL, created_ts REAL)""")
    db.commit()

def keys():
    k = get_setting("itachi_key", "").strip(); s = get_setting("itachi_secret", "").strip()
    if current_ctx().is_master:                      # env keys belong to the main bot only
        k = k or os.getenv("ITACHI_KEY", "").strip(); s = s or os.getenv("ITACHI_SECRET", "").strip()
    return k, s

async def api(method, path, **kw):
    k, s = keys()
    if not (k and s): raise ItachiError("Itachi API keys missing")
    headers = {"X-API-KEY": k, "X-API-SECRET": s, "Accept": "application/json"}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=45, connect=15)) as ses:
            async with ses.request(method, BASE + path, headers=headers, **kw) as r:
                if r.status == 409: raise ItachiError("TxID already used")
                try: data = await r.json(content_type=None)
                except Exception: raise ItachiError(f"Itachi returned non-JSON (HTTP {r.status})")
    except asyncio.TimeoutError: raise ItachiError("Itachi timeout")
    except aiohttp.ClientError as ex: raise ItachiError(f"Itachi network error: {type(ex).__name__}")
    if not isinstance(data, dict) or data.get("success") is False:
        raise ItachiError(str(data.get("message") if isinstance(data, dict) else "Bad response"))
    return data

def merchant_chain(amount):
    if amount < 1000: return ("fampay", "amazonpay", "paytm")
    if amount <= 5000: return ("amazonpay", "fampay", "paytm")
    return ("paytm", "amazonpay", "fampay")

def crypto_amount(inr, coin):
    coin = coin.upper(); usdt = float(get_setting("usdt_rate", "") or os.getenv("INR_PER_USDT", "100"))
    try: rates = {k.upper(): float(v) for k, v in json.loads(os.getenv("CRYPTO_RATES", "{}")).items()}
    except Exception: rates = {}
    rate = usdt if coin == "USDT" else rates.get(coin)
    if not rate or rate <= 0: raise ItachiError(f"{coin} rate not configured")
    dec = 4 if coin == "USDT" else 6
    val = max(math.ceil(round(inr / rate * 10**dec, 6)) / 10**dec, 0.01)     # never round down
    return f"{val:.{dec}f}"

def kb(*rows):
    return InlineKeyboardMarkup(list(rows))

async def say(uid, text, markup=None):
    return await current_ctx().app.bot.send_message(uid, text, parse_mode="HTML", reply_markup=markup)

# ---------------- create ----------------
async def create(uid, inr, method, coin="USDT", network=None):
    try:
        oid = f"O{current_ctx().token.split(':')[0]}{int(time.time()*1000)}"
        if method == "upi":
            errors = []
            for merchant in merchant_chain(inr):
                try:
                    res = await api("POST", "/api/create.php",
                                    data={"amount": inr, "merchant": merchant, "order_id": oid}); break
                except ItachiError as ex: errors.append(f"{merchant}: {ex}")
            else: raise ItachiError("; ".join(errors))
            pay, currency = str(res.get("pay_amount") or res.get("amount") or inr), "INR"
        else:
            amt = crypto_amount(inr, coin)
            body = {"amount": amt, "currency": coin, "order_id": oid}
            if network: body["network"] = network
            res = await api("POST", "/api/crypto_create.php", data=body)
            pay, currency = str(res.get("pay_amount") or amt), coin
        token = str(res.get("token") or "")
        if not token: raise ItachiError("No token in response")
        url = res.get("payment_url"); qr = res.get("qr_image_url") or f"{BASE}/qr.php?token={token}"
        lines = [f"<b>{'UPI' if method == 'upi' else 'Binance Pay' if method == 'uid' else 'Crypto'} Payment</b>", "",
                 f"Pay exactly: <b>{escape(pay)} {currency}</b>", f"Wallet credit: <b>₹{inr}</b>"]
        if method == "address":
            lines += [f"Coin: {escape(coin)} | Network: {escape(network or '')}",
                      f"Address: <code>{escape(str(res.get('address') or ''))}</code>"]
        lines += ["", "Payment auto-detect hoti hai."]
        rows = []
        if url: rows.append([ibtn("Open Payment Page", url=url)])
        if method != "upi": rows.append([ibtn("Enter TxID", f"itx|txid|{token}")])
        rows.append([ibtn("Check Status", f"itx|check|{token}"), ibtn("Cancel", f"itx|cancel|{token}")])
        text = "\n".join(lines)
        try:
            msg = await current_ctx().app.bot.send_photo(uid, qr, caption=text, parse_mode="HTML", reply_markup=kb(*rows))
        except Exception:
            msg = await say(uid, text, kb(*rows))
        now = time.time()
        expires = float(res.get("expires_at") or 0) or now + 1800
        cur.execute("""INSERT OR REPLACE INTO itachi_payments(token,user_id,price_inr,method,pay_amount,currency,
                       chat_id,msg_id,expires_at,created_ts) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (token, uid, inr, method, pay, currency, uid, msg.message_id, expires, now)); db.commit()
        watch(token)
    except ItachiError as ex:
        await say(uid, f"❌ Payment create nahi hua: {escape(str(ex)[:400])}",
                  kb([ibtn("Try again", "recharge")]))

def row_of(token):
    return cur.execute("SELECT * FROM itachi_payments WHERE token=?", (token,)).fetchone()

# ---------------- status / credit ----------------
async def credit(token, info=None):
    """Credit the wallet exactly once (no await between claim and commit)."""
    info = info or {}
    row = row_of(token)
    if not row: return False
    uid, amount = row["user_id"], int(row["price_inr"])
    before = safe_get(get_user(uid), "balance", 0)
    cur.execute("UPDATE itachi_payments SET status='success', utr=?, txn_id=? WHERE token=? AND status!='success'",
                (str(info.get("utr") or ""), str(info.get("txn_id") or info.get("txid") or ""), token))
    if cur.rowcount != 1: return False
    cur.execute("""UPDATE users SET balance=balance+?, total_deposited=total_deposited+?,
                   today_deposited=today_deposited+? WHERE user_id=?""", (amount, amount, amount, uid))
    db.commit()
    for step in (
        lambda: record_balance_history(uid, amount, "deposit", "itachi", f"Itachi {row['method']}", before, before + amount),
        lambda: log_deposit(uid, amount, f"Itachi {row['method']}", "approved", dep_id=token[:16], utr=info.get("utr")),
        lambda: process_referral_bonus(uid, amount),
        lambda: say(uid, f"✅ <b>Payment successful</b>\nAdded: ₹{amount}\nBalance: ₹{before + amount}"),
        lambda: current_ctx().app.bot.delete_message(row["chat_id"], row["msg_id"]),
    ):
        try:
            r = step()
            if asyncio.iscoroutine(r): await r
        except Exception as ex: log.warning(f"itachi post-credit: {ex}")
    return True

async def check(token):
    row = row_of(token)
    if not row: return "unknown"
    if row["status"] == "success": return "success"
    path = "/api/status.php" if row["method"] == "upi" else "/api/crypto_status.php"
    res = await api("GET", path, params={"token": token})
    status = str(res.get("status") or "pending").lower()
    if status == "success": await credit(token, res)
    return status

async def _watch(token):
    while True:
        row = row_of(token)
        if not row or row["status"] != "pending": return
        final = time.time() >= row["expires_at"]
        status = "pending"
        try: status = await check(token)
        except ItachiError as ex: log.warning(f"itachi status: {ex}")
        if status == "success": return
        if status in DEAD or (final and status == "pending"):
            cur.execute("UPDATE itachi_payments SET status='expired' WHERE token=? AND status='pending'", (token,))
            db.commit()
            try: await say(row["user_id"], "⌛ Payment expired.", kb([ibtn("Try again", "recharge")]))
            except Exception: pass
            return
        await asyncio.sleep(1)

def watch(token):
    key = (current_ctx().username, token)
    if key not in _watchers or _watchers[key].done():
        _watchers[key] = asyncio.create_task(_watch(token))

def resume():
    init_table()
    for r in cur.execute("SELECT token FROM itachi_payments WHERE status='pending'").fetchall():
        watch(r["token"])

def stop_watchers(username):
    for key, task in list(_watchers.items()):
        if key[0] == username: task.cancel(); _watchers.pop(key)

# ---------------- user UI ----------------
def clear(uid):
    try: _state.pop((current_ctx().username, uid), None)
    except RuntimeError: pass

async def view_recharge(update):
    u = update.effective_user
    ensure_user(u.id, u.first_name or "", u.username or "", u.last_name or "")
    clear(u.id)
    await say(u.id, f"<b>⚡ RECHARGE</b>\nBalance: ₹{safe_get(get_user(u.id), 'balance', 0)}\n"
                    f"Minimum: ₹{get_min_deposit()}",
              kb([ibtn("UPI (INR)", "itx|m|upi")], [ibtn("Binance Pay (UID)", "itx|m|uid")],
                 [ibtn("Crypto Address", "itx|m|address")], [ibtn("Main Menu", "home")]))

async def handle(update, data):
    q = update.callback_query; uid = update.effective_user.id; who = (current_ctx().username, uid)
    parts = data.split("|"); action = parts[1]
    try:
        if action == "m" and parts[2] == "address":
            coins = [(c.get("coin"), n) for c in (await api("GET", "/api/crypto_coins.php")).get("coins", [])
                     for n in c.get("networks", [])]
            _coins[who] = coins
            if not coins: raise ItachiError("No coins available")
            await say(uid, "Coin / network chuno:",
                      kb(*[[ibtn(f"{c} - {n}", f"itx|c|{i}")] for i, (c, n) in enumerate(coins[:40])]))
        elif action in ("m", "c"):
            st = {"method": "address" if action == "c" else parts[2]}
            if action == "c": st["coin"], st["net"] = _coins[who][int(parts[2])]
            _state[who] = st
            await say(uid, f"Amount (₹) bhejo. Minimum ₹{get_min_deposit()}", kb([ibtn("Cancel", "recharge")]))
        else:
            token = parts[2]; row = row_of(token)
            if not row or row["user_id"] != uid: return
            if action == "check":
                status = await check(token)
                await say(uid, "✅ Credited." if status == "success" else f"Status: {escape(status)}")
            elif action == "txid":
                _state[who] = {"token": token}
                await say(uid, "TxID bhejo:", kb([ibtn("Cancel", "recharge")]))
            elif action == "cancel":
                await say(uid, "Cancelled. Agar pay kar chuke ho to amount phir bhi auto-credit hoga.")
    except (ItachiError, KeyError, IndexError) as ex:
        await say(uid, f"❌ {escape(str(ex)[:300])}", kb([ibtn("Back", "recharge")]))

async def handle_text(update, context):
    """Returns True if the message was an input for this module."""
    uid = update.effective_user.id; who = (current_ctx().username, uid)
    st = _state.get(who)
    if not st: return False
    text = (update.message.text or "").strip()
    if "token" in st:
        _state.pop(who)
        try:
            res = await api("POST", "/api/crypto_verify.php", data={"token": st["token"], "txid": text})
            if res.get("verified") is True: await credit(st["token"], {**res, "txid": text})
            else: await say(uid, f"❌ {escape(str(res.get('message') or 'Not verified'))}")
        except ItachiError as ex: await say(uid, f"❌ {escape(str(ex))}")
        return True
    if st.get("admin"):
        _state.pop(who)
        if not is_owner(uid): return True
        key = st["admin"]
        if key in ("usdt_rate", "min_deposit"):
            try:
                if not float(text) > 0: raise ValueError
            except ValueError:
                await say(uid, "❌ Invalid number."); return True
        set_setting(key, text)
        if key.startswith("itachi_"):
            try: await update.message.delete()
            except Exception: pass
        await say(uid, "✅ Saved.", kb([ibtn("Payment Settings", "itxa|menu")]))
        return True
    if not text.isdigit():
        _state.pop(who); return False                 # menu button etc.: leave input mode
    if int(text) < get_min_deposit() or int(text) > 500000:
        await say(uid, f"❌ Amount ₹{get_min_deposit()} - ₹500000 ke beech bhejo."); return True
    _state.pop(who)
    await create(uid, int(text), st["method"], st.get("coin", "USDT"), st.get("net"))
    return True

# ---------------- admin UI ----------------
async def admin_menu(update, data="itxa|menu"):
    uid = update.effective_user.id
    if not is_owner(uid):
        await say(uid, "Sirf owner."); return
    parts = data.split("|")
    if parts[0] == "itxa" and parts[1] == "set":
        _state[(current_ctx().username, uid)] = {"admin": parts[2]}
        await say(uid, f"Naya {parts[2].replace('_', ' ')} bhejo:"); return
    k, s = keys()
    await say(uid, "<b>💳 ITACHI PAY</b>\n"
                   f"Key: <code>{'…' + k[-4:] if k else 'NOT SET'}</code>\n"
                   f"Secret: <code>{'SET' if s else 'NOT SET'}</code>\n"
                   f"USDT rate: ₹{get_setting('usdt_rate', '100')}\nMin deposit: ₹{get_min_deposit()}",
              kb([ibtn("Set API Key", "itxa|set|itachi_key"), ibtn("Set Secret", "itxa|set|itachi_secret")],
                 [ibtn("USDT Rate", "itxa|set|usdt_rate"), ibtn("Min Deposit", "itxa|set|min_deposit")],
                 [ibtn("Back", "admin_panel")]))

from buttons import ibtn
from config import log
from context import cur, db, current_ctx
from database import ensure_user, get_min_deposit, get_setting, set_setting, get_user, is_owner, safe_get
from history import record_balance_history
from logs import log_deposit
from payments import process_referral_bonus
