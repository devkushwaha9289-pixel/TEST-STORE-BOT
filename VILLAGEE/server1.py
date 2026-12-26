#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
server1.py — SERVER 1, taken from tg_sell.py.
The view / buy / OTP code below is tg_sell.py's own code. The top part only
adapts its Telethon style calls (e.edit, p_btn, bot.send_message) to
python-telegram-bot.
"""
import re, time, html, itertools
from telegram import InlineKeyboardMarkup

P_STORE = "<tg-emoji emoji-id='5920332557466997677'>🏪</tg-emoji>"
P_CASH = "<tg-emoji emoji-id='5904359114531675993'>💰</tg-emoji>"
P_PHONE = "<tg-emoji emoji-id='6039605143601680423'>📞</tg-emoji>"
P_TIME = "<tg-emoji emoji-id='5983150113483134607'>⏰️</tg-emoji>"
P_YES = "<tg-emoji emoji-id='5938252440926163756'>✅</tg-emoji>"
P_SHIELD = "<tg-emoji emoji-id='6030537007350944596'>🛡</tg-emoji>"
P_CARD, P_WARN, P_NO, P_INR = "💳", "⚠️", "❌", "₹"

s1_orders = {}                     # LZT_<id> -> order (for Get OTP)
_long_data, _seq = {}, itertools.count()
_TARGETS = {"menu_main": "home", "menu_buy": "home", "menu_deposit": "recharge",
            "adm_setlzttoken": "adm_setlzt_token"}

class MessageNotModifiedError(Exception):
    pass

def format_price(uid, amount):
    return f"₹{float(amount or 0):.0f}"

def p_btn(text, data=None, url=None, style=None):
    data = _TARGETS.get(data, data)
    if data and len(data.encode()) > 64:          # Telegram callback_data limit
        key = f"s1k|{next(_seq)}"
        _long_data[key] = data
        if len(_long_data) > 5000: _long_data.pop(next(iter(_long_data)))
        data = key
    return ibtn(text, data, url=url, style=style)

def _plain(text):
    return re.sub(r"</?tg-emoji[^>]*>", "", text)

async def _send(method, payload, text):
    """Send/edit; retry without premium emoji if Telegram rejects them."""
    for body in (text, _plain(text)):
        try:
            return await method(text=body, parse_mode="HTML", **payload)
        except Exception as ex:
            if "not modified" in str(ex).lower(): return True
            last = ex
    log.warning(f"server1 send: {last}")
    return None

def _kb(buttons):
    return InlineKeyboardMarkup(buttons) if buttons else None

class _Msg:
    def __init__(self, mid): self.id = mid

class Event:
    def __init__(self, update):
        self.update, self.q = update, update.callback_query
        self.sender_id = update.effective_user.id
        self.answered = False

    async def edit(self, text, buttons=None):
        if self.q and self.q.message:
            ok = await _send(self.q.edit_message_text,
                             {"reply_markup": _kb(buttons), "disable_web_page_preview": True}, text)
            if ok: return _Msg(self.q.message.message_id)
        m = await bot.send_message(self.sender_id, text, buttons=buttons)
        return _Msg(getattr(m, "message_id", 0))

    reply = edit

    async def answer(self, text=None, alert=False):
        if self.q and not self.answered:
            self.answered = True
            try: await self.q.answer(text, show_alert=alert); return
            except Exception: pass
        if text and alert:                       # query already answered: send as message
            await bot.send_message(self.sender_id, html.escape(text))

class _Bot:
    async def send_message(self, uid, text, buttons=None, link_preview=False):
        return await _send(current_ctx().app.bot.send_message,
                           {"chat_id": uid, "reply_markup": _kb(buttons),
                            "disable_web_page_preview": not link_preview}, text)
    async def get_me(self):
        return current_ctx()                     # has .username

bot = _Bot()

async def safe_show_message(e, text, buttons=None, link_preview=False):
    return await e.edit(text, buttons=buttons)

async def safe_answer_cb(e, text=None, alert=False):
    await e.answer(text, alert=alert)

async def log_primary_purchase(uid, country, price, paid, year, qty, phone=None, server=None):
    try:
        bal = safe_get(get_user(uid), "balance", 0)
        record_balance_history(uid, -int(paid), "purchase", "server1", f"SERVER 1 {phone}", bal + paid, bal)
        oid = f"S1{int(time.time())}"
        await log_purchase_both(uid, oid, country, paid, phone, "N/A", "None", bal, status="Completed",
                                is_file=False, deep_link=build_deep_link_s1("Telegram", country))
    except Exception as ex:
        log.warning(f"server1 purchase log: {ex}")

# ============================================================
# FROM tg_sell.py
# ============================================================
async def render_server1_country_page(e, uid, page):
    if not resolve_lzt_token():
        if is_admin(uid):
            await bot.send_message(uid, f"{P_WARN} <b>Server 1 token missing.</b>\nPlease set token first.", buttons=[[p_btn("Set Token", "adm_setlzttoken")]])
        return await safe_answer_cb(e, "Server 1 credentials missing. Please notify admin.", alert=True)
    if not is_server1_online():
        return await safe_answer_cb(e, "Server 1 is under maintenance!", alert=True)

    limit = 20
    flt = get_user_filters(uid)
    fkey = get_filter_key(flt)
    active_filter_keys.add(fkey)
    stock_dict = cached_lzt_stock.get(fkey, cached_lzt_stock.get("no_no_any_any_any", {}))

    sorted_countries = sorted(COUNTRY_CODES.keys())
    sort_mode = flt.get("sort", "az")
    if sort_mode == "stock_high":
        sorted_countries.sort(key=lambda n: (stock_dict.get(n, (0, 0))[0], n), reverse=True)
    elif sort_mode == "stock_low":
        sorted_countries.sort(key=lambda n: (0 if stock_dict.get(n, (0, 0))[0] > 0 else 1, stock_dict.get(n, (0, 0))[0], n))
    elif sort_mode == "price_low":
        sorted_countries.sort(key=lambda n: (stock_dict.get(n, (0, 0))[1] or 10**9, n))
    elif sort_mode == "price_high":
        sorted_countries.sort(key=lambda n: (stock_dict.get(n, (0, 0))[1], n), reverse=True)

    total = len(sorted_countries)
    total_pages = max(1, (total + limit - 1) // limit)
    page = min(max(1, page), total_pages)
    offset = (page - 1) * limit
    page_countries = sorted_countries[offset:offset + limit]
    now = time.monotonic()
    cache_times = cached_lzt_stock_at.get(fkey, {})
    active_lzt_cache_targets.update(
        name for name in page_countries
        if name not in stock_dict or now - cache_times.get(name, 0.0) > STOCK_CACHE_TTL
    )
    total_bal = cur.execute("SELECT balance FROM users WHERE user_id=?", (uid,)).fetchone()[0]

    me = await bot.get_me()
    all_link = f"https://t.me/{me.username}?start=AllServer1"
    msg = (f"<b>Click country to view price and stock:</b>\n"
           f"––––––––––––————––•\n"
           f"✅ Total balance: {format_price(uid, total_bal)} \n"
           f"✅ Server: Server (1)\n"
           f"✅ Page {page} of {total_pages}\n"
           f'✅ View all <a href="{all_link}">countries</a>\n'
           f"➖➖➖➖➖➖➖➖➖➖")

    sort_labels = {"az": "A-Z", "stock_high": "Stock High-Low", "stock_low": "Stock Low-High", "price_low": "Price Low-High", "price_high": "Price High-Low"}
    btns, row = [[p_btn("⚙️ Filters", "lzt_toggle_filters", style="primary"), p_btn(f"↕️ {sort_labels.get(sort_mode, 'A-Z')}", "lzt_sort_menu", style="primary")]], []
    for name in page_countries:
        iso_code, flag = COUNTRY_CODES[name]
        ccode = CALLING_CODES.get(name, "")
        cached_entry = stock_dict.get(name)
        count, min_p = cached_entry or (0, 0.0)
        price_part = format_price(uid, min_p) if count else ("…" if cached_entry is None else "0")
        label = country_button_label(name, price_part)
        row.append(p_btn(label, f"lzt_chk|{iso_code}|1"))
        if len(row) == 2:
            btns.append(row)
            row = []
    if row:
        btns.append(row)

    page_row = []
    window_start = max(1, min(page - 2, total_pages - 4))
    window_end = min(total_pages, window_start + 4)
    for pg in range(window_start, window_end + 1):
        text = f"[{pg}]" if pg != page else f"·{pg}·"
        page_row.append(p_btn(text, f"srv_1_pg|{pg}"))
    if page_row:
        btns.append(page_row)

    btns.append([p_btn("⛶ Show All", "lzt_all_countries", style="danger"), p_btn("ᯤ Search", "lzt_search_country", style="primary")])
    btns.append([p_btn("Back", "menu_buy")])
    await safe_show_message(e, msg, buttons=btns)

async def render_lzt_product(e, uid, item_id, country=None):
    res = await lzt_request('GET', f"/{item_id}", params=lzt_currency_params())
    if not res or 'item' not in res:
        return await safe_show_message(e, "❌ Unable to load Server 1 product. It may be sold or unavailable.", buttons=[[p_btn("Server 1", "srv_1_pg|1")]])
    item = res['item']
    country = country or lzt_item_country_name(item, "Unknown")
    price_info = lzt_price_breakdown(item, get_lzt_markup(country))
    final_price = price_info["final_inr"]
    spam = item.get("telegram_spam_block", -1)
    premium = item.get("telegram_premium", 0)
    contacts = item.get("telegram_contacts_count", 0)
    chats = item.get("telegram_chats_count", 0)
    channels = item.get("telegram_channels_count", 0)
    conv = item.get("telegram_conversations_count", 0)
    bal = cur.execute("SELECT balance FROM users WHERE user_id=?", (uid,)).fetchone()[0]
    diff = final_price - bal
    password_required = lzt_item_requires_password(item)
    msg = (f"{P_STORE} <b>Confirm Server 1 Purchase</b>\n\n"
           f"{P_CASH} <b>Price:</b> {format_price(uid, final_price)}\n"
           f"{P_CARD} <b>Your Balance:</b> {format_price(uid, bal)}\n"
           f"<tg-emoji emoji-id='5778613750688911681'>🪙</tg-emoji> <b>Country:</b> {html.escape(country)}\n"
           f"<tg-emoji emoji-id='6035191085452497972'>👤</tg-emoji> <b>ID:</b> <code>{item_id}</code>\n\n"
           f" <tg-emoji emoji-id='6037175527846975726'>🎁</tg-emoji> Premium: <b>{'YES' if premium else 'NO'}</b>\n"
           f"<tg-emoji emoji-id='6037254263187443802'>💬</tg-emoji> SpamBlock: <b>{'NO' if spam == -1 else 'YES'}</b>\n"
           f" <tg-emoji emoji-id='5767388406984216738'>💬</tg-emoji> Chats: <b>{chats}</b>\n"
           f"<tg-emoji emoji-id='6039422865189638057'>📣</tg-emoji> Channels: <b>{channels}</b>\n"
           f"<tg-emoji emoji-id='6032594876506312598'>👥</tg-emoji> Contacts: <b>{contacts}</b>\n"
           f" <tg-emoji emoji-id='5776233299424843260'>🌐</tg-emoji> Conversations: <b>{conv}</b>\n\n"
           f"<tg-emoji emoji-id='5920332557466997677'>🏪</tg-emoji> <b>Mass Buy:</b> tries this ID first, then same-price IDs until one succeeds or all fail.")
    btns = []
    iso_code = COUNTRY_CODES.get(country, ("US", "🇺🇸"))[0]
    if password_required:
        btns.append([p_btn("🔐 Password Account - Cannot Buy", "noop")])
    elif diff > 0:
        btns.append([p_btn("Need Recharge", "menu_deposit")])
    else:
        btns.append([p_btn("✅ Purchase", f"lzt_buy|{item_id}|{final_price}|{country}")])
        btns.append([p_btn("🛒 Mass Buy Same Price", f"lzt_mass_buy|{item_id}|{final_price}|{country}")])
    btns.extend([
        [p_btn("⬅ Back to Stocks", f"lzt_chk|{iso_code}|1")],
        [p_btn("Back to Menu", "menu_main")]
    ])
    return await safe_show_message(e, msg, buttons=btns)

async def get_lzt_candidate_items(country, target_final_price, preferred_item_id=None, max_pages=2):
    # Use safe default Server 1 filters and exact displayed INR price for mass-buy candidates.
    iso_code = COUNTRY_CODES.get(country, ("US", "🇺🇸"))[0]
    seen = set()
    candidates = []

    async def add_candidate(item):
        if not isinstance(item, dict):
            return
        item_id = str(item.get('item_id') or item.get('id') or '')
        if not item_id or item_id in seen:
            return
        seen.add(item_id)
        candidates.append(item)

    if preferred_item_id:
        res = await lzt_request('GET', f"/{preferred_item_id}", params=lzt_currency_params())
        if isinstance(res, dict) and isinstance(res.get('item'), dict):
            await add_candidate(res['item'])

    params_base = {
        "country[]": iso_code,
        "nsb": 1,
        "pmin": 0.01,
        "pmax": 1000,
        "per_page": 40,
        "password": "no",
        "currency": LZT_PRICE_CURRENCY,
    }
    for page in range(1, max_pages + 1):
        params = dict(params_base, page=page)
        res = await fetch_lzt_stock_response(params, timeout_total=LZT_STOCK_TIMEOUT, max_retries=LZT_STOCK_RETRIES)
        if isinstance(res, dict) and 'items' in res and not res.get('items') and params["country[]"] != country:
            params["country[]"] = country
            res = await fetch_lzt_stock_response(params, timeout_total=LZT_STOCK_TIMEOUT, max_retries=1)
        for item in (res or {}).get('items', [])[:40]:
            if lzt_final_inr_price(item, get_lzt_markup(country)) == int(target_final_price):
                await add_candidate(item)
    return candidates

async def finish_lzt_purchase_success(uid, item_id, country, final_price):
    res = await lzt_request('GET', f"/{item_id}", params=lzt_currency_params())
    phone_num = f"LZT_{item_id}"
    if res and 'item' in res:
        item = res['item']
        phone_num = item.get('phone') or item.get('telegram_phone') or item.get('login') or f"LZT_{item_id}"
    display_phone = normalize_lzt_phone(phone_num, item_id)
    phone = f"LZT_{item_id}"
    cur.execute(
        "INSERT INTO orders (user_id, country, year, price, phone, otp, section) VALUES (?,?,?,?,?,?,?)",
        (uid, country, 2024, final_price, display_phone, None, "SERVER1")
    )
    db.commit()
    await log_primary_purchase(uid, country, final_price, final_price, 2024, 1, display_phone, "SERVER1")
    await try_lzt_reset_authorizations(item_id)
    return phone, display_phone

async def send_all_countries_list(uid):
    flt = get_user_filters(uid)
    fkey = get_filter_key(flt)
    sort_mode = flt.get("sort", "az")
    stock_dict = cached_lzt_stock.get(fkey, cached_lzt_stock.get("no_no_any_any_any", {}))
    me = await bot.get_me()
    bot_username = me.username or ""

    rows = []
    for name, (iso, flag) in COUNTRY_CODES.items():
        ccode = CALLING_CODES.get(name, "")
        if not ccode:
            continue
        count, min_p = stock_dict.get(name, (0, 0.0))
        slug = country_slug(name)
        rows.append((count, name, iso, flag, ccode, min_p, slug))

    if sort_mode == "price_low":
        rows.sort(key=lambda item: (item[5] or 10**9, item[1]))
    elif sort_mode == "price_high":
        rows.sort(key=lambda item: (item[5], item[1]), reverse=True)
    elif sort_mode == "stock_low":
        rows.sort(key=lambda item: (0 if item[0] > 0 else 1, item[0], item[1]))
    elif sort_mode == "stock_high":
        rows.sort(key=lambda item: (item[0], item[1]), reverse=True)
    else:
        rows.sort(key=lambda item: item[1])
    lines = ["All Server 1 countries [tap a country link to open]"]
    for count, name, iso, flag, ccode, min_p, slug in rows:
        label = f"{flag} +{ccode} {get_country_button_code(name)} ({iso}) {format_price(uid, min_p)} → {count}"
        if bot_username:
            lines.append(f'<a href="https://t.me/{bot_username}?start=server1-{slug}">{html.escape(label)}</a>')
        else:
            lines.append(html.escape(label))

    chunks, current = [], []
    for line in lines:
        projected = "\n".join(current + [line])
        if len(projected) > 3500 and current:
            chunks.append("\n".join(current))
            current = [line]
        else:
            current.append(line)
    if current:
        chunks.append("\n".join(current))

    for idx, chunk in enumerate(chunks, start=1):
        title = f"<b>Server 1 countries P{idx}/{len(chunks)}</b>"
        text = f"{title}\n<blockquote expandable>{chunk}</blockquote>"
        await bot.send_message(uid, text, link_preview=False)


async def s1_callback(e, uid, data):
    if data.startswith("srv_1_pg|"):
        page = int(data.split("|")[1])
        await render_server1_country_page(e, uid, page)

    elif data == "lzt_all_countries":
        await e.answer("Sending Server 1 country list...", alert=False)
        await send_all_countries_list(uid)

    elif data == "lzt_search_country":
        lzt_search_state[uid] = True
        await e.edit(
            "<tg-emoji emoji-id='6032850693348399258'>🔎</tg-emoji> <b>Search Server 1 Country</b>\n\n"
            "Send a country key now. Examples: <code>+91</code>, <code>Ind</code>, <code>US</code>",
            buttons=[[p_btn("Back", "srv_1_pg|1")]]
        )

    elif data == "lzt_refresh_cache":
        wait_left = user_refresh_wait(uid, "stock:manual_refresh")
        if wait_left > 0:
            return await safe_answer_cb(e, f"Showing cached values. Try refresh again in {int(wait_left) + 1}s.", alert=True)
        await e.answer("Queued visible stock refresh. Showing cached values while the bot updates safely.", alert=True)
        flt = get_user_filters(uid)
        fkey = get_filter_key(flt)
        active_filter_keys.add(fkey)
        active_lzt_cache_targets.update(list(COUNTRY_CODES.keys())[:20])

        class FakeEv:
            data = b"srv_1_pg|1"
            sender_id = uid
            async def edit(self, text, buttons): await e.edit(text, buttons=buttons)
            async def answer(self, text=None, alert=False): pass
        await render_server1_country_page(FakeEv(), uid, 1)

    elif data == "lzt_toggle_filters":
        flt = get_user_filters(uid)
        msg = (f"⚙️ <b>Server 1 Search Filter Configurations</b>\n\n"
               f"Select search properties to apply on catalog lookups:")

        spam_st = "🟢 NO SPAM" if flt["spam"] == "no" else ("🔴 ALLOW SPAM" if flt["spam"] == "yes" else "🔵 ANY")
        geo_st = "🟢 NO GEO-BLOCK" if flt["geoblock"] == "no" else ("🔴 BLOCKED" if flt["geoblock"] == "yes" else "🔵 ANY")
        mail_st = "🟢 MAIL INCLUDED" if flt["login_mail"] == "yes" else ("🔴 NO MAIL" if flt["login_mail"] == "no" else "🔵 ANY")
        offline_st = f"🔵 ≥{flt['offline']} Days" if flt['offline'] != "any" else "🔵 ANY"
        prem_st = "🟢 PREMIUM ONLY" if flt["premium"] == "yes" else ("🔴 NON-PREMIUM ONLY" if flt["premium"] == "no" else "🔵 ANY")

        btns = [
            [p_btn(f"Spam filter: {spam_st}", "flt_chg|spam")],
            [p_btn(f"Geo-block filter: {geo_st}", "flt_chg|geoblock")],
            [p_btn(f"Login Mail: {mail_st}", "flt_chg|login_mail")],
            [p_btn(f"Premium filter: {prem_st}", "flt_chg|premium")],
            [p_btn(f"Offline filter: {offline_st}", "flt_chg|offline")],
            [p_btn("✅ Apply Filters and Back", "srv_1_pg|1"), p_btn("🔄 Refresh", "lzt_refresh_cache")]
        ]
        await e.edit(msg, buttons=btns)


    elif data == "lzt_sort_menu":
        flt = get_user_filters(uid)
        current = flt.get("sort", "az")
        labels = {"az": "A-Z", "price_low": "Price Low To High", "price_high": "Price High To Low", "stock_low": "Stock Low To High", "stock_high": "Stock High To Low"}
        def mark(mode):
            return "✅ " if current == mode else ""
        btns = [
            [p_btn(f"{mark('az')}A-Z", "lzt_sort|az")],
            [p_btn(f"{mark('price_low')}Price Low To High", "lzt_sort|price_low")],
            [p_btn(f"{mark('price_high')}Price High To Low", "lzt_sort|price_high")],
            [p_btn(f"{mark('stock_low')}Stock Low To High", "lzt_sort|stock_low")],
            [p_btn(f"{mark('stock_high')}Stock High To Low", "lzt_sort|stock_high")],
            [p_btn("Back", "srv_1_pg|1")]
        ]
        await e.edit("↕️ <b>Choose Server 1 Sorting</b>\n\nThis changes the country list order only.", buttons=btns)

    elif data.startswith("lzt_sort|"):
        mode = data.split("|", 1)[1]
        if mode not in ("az", "price_low", "price_high", "stock_low", "stock_high"):
            return await safe_answer_cb(e, "Invalid sorting option.", alert=True)
        get_user_filters(uid)["sort"] = mode
        save_user_preferences(uid)
        await render_server1_country_page(e, uid, 1)

    elif data.startswith("flt_chg|"):
        attrib = data.split("|")[1]
        flt = get_user_filters(uid)

        if attrib == "spam":
            flt["spam"] = "yes" if flt["spam"] == "no" else ("any" if flt["spam"] == "yes" else "no")
        elif attrib == "geoblock":
            flt["geoblock"] = "yes" if flt["geoblock"] == "no" else ("any" if flt["geoblock"] == "yes" else "no")
        elif attrib == "login_mail":
            flt["login_mail"] = "no" if flt["login_mail"] == "yes" else ("any" if flt["login_mail"] == "no" else "yes")
        elif attrib == "premium":
            flt["premium"] = "no" if flt["premium"] == "yes" else ("any" if flt["premium"] == "no" else "yes")
        elif attrib == "offline":
            flt["offline"] = "7" if flt["offline"] == "1" else ("14" if flt["offline"] == "7" else ("30" if flt["offline"] == "14" else ("any" if flt["offline"] == "30" else "1")))
        elif attrib == "sort":
            order = ["az", "stock_high", "stock_low", "price_low", "price_high"]
            flt["sort"] = order[(order.index(flt.get("sort", "az")) + 1) % len(order)] if flt.get("sort", "az") in order else "az"

        fkey = get_filter_key(flt)
        active_filter_keys.add(fkey)
        save_user_preferences(uid)

        flt = get_user_filters(uid)
        msg = (f"⚙️ <b>Server 1 Search Filter Configurations</b>\n\n"
               f"Select search properties to apply on catalog lookups:")

        spam_st = "🟢 NO SPAM" if flt["spam"] == "no" else ("🔴 ALLOW SPAM" if flt["spam"] == "yes" else "🔵 ANY")
        geo_st = "🟢 NO GEO-BLOCK" if flt["geoblock"] == "no" else ("🔴 BLOCKED" if flt["geoblock"] == "yes" else "🔵 ANY")
        mail_st = "🟢 MAIL INCLUDED" if flt["login_mail"] == "yes" else ("🔴 NO MAIL" if flt["login_mail"] == "no" else "🔵 ANY")
        offline_st = f"🔵 ≥{flt['offline']} Days" if flt['offline'] != "any" else "🔵 ANY"
        prem_st = "🟢 PREMIUM ONLY" if flt["premium"] == "yes" else ("🔴 NON-PREMIUM ONLY" if flt["premium"] == "no" else "🔵 ANY")

        btns = [
            [p_btn(f"Spam filter: {spam_st}", "flt_chg|spam")],
            [p_btn(f"Geo-block filter: {geo_st}", "flt_chg|geoblock")],
            [p_btn(f"Login Mail: {mail_st}", "flt_chg|login_mail")],
            [p_btn(f"Premium filter: {prem_st}", "flt_chg|premium")],
            [p_btn(f"Offline filter: {offline_st}", "flt_chg|offline")],
            [p_btn("✅ Apply Filters and Back", "srv_1_pg|1"), p_btn("🔄 Refresh", "lzt_refresh_cache")]
        ]
        await safe_show_message(e, msg, buttons=btns)

    elif data.startswith("lzt_item_sort|") or data.startswith("lzt_chk|"):
        if data.startswith("lzt_item_sort|"):
            parts = data.split("|")
            iso_code = parts[1]
            page = int(parts[2]) if len(parts) > 2 else 1
            mode = parts[3] if len(parts) > 3 else "price_low"
            if mode not in ("price_low", "price_high"):
                mode = "price_low"
            flt = get_user_filters(uid)
            flt["item_sort"] = mode
            flt["item_sort_explicit"] = True
            save_user_preferences(uid)
            user_refresh_cooldown.pop((uid, f"stock:{iso_code}:{page}"), None)
        else:
            parts = data.split("|")
            iso_code = parts[1]
            page = int(parts[2]) if len(parts) > 2 else 1

        await safe_answer_cb(e, "Loading interactive catalog...", alert=False)

        country = next((k for k, v in COUNTRY_CODES.items() if v[0] == iso_code), "United States")
        flag = COUNTRY_CODES.get(country, ("US", "🇺🇸"))[1]
        # Do not block UI navigation; fetch_lzt_stock_response already serves cached responses safely.
        user_refresh_wait(uid, f"stock:{iso_code}:{page}")

        flt = get_user_filters(uid)
        item_sort = flt.get("item_sort", "price_low")
        if flt.get("sort") in ("price_low", "price_high") and "item_sort_explicit" not in flt:
            item_sort = flt["sort"]
        params = {
            "country[]": iso_code,
            "spam": flt["spam"] if flt["spam"] != "any" else None,
            "nsb": 1,
            "pmin": 0.01,
            "pmax": 1000,
            "page": page,
            "per_page": 40,
            "password": "no",
            "order_by": "price_to_down" if item_sort == "price_high" else "price_to_up",
            "currency": LZT_PRICE_CURRENCY
        }
        if flt["offline"] != "any":
            params["daybreak"] = int(flt["offline"])
        if flt["premium"] != "any":
            params["premium"] = flt["premium"]

        res = await fetch_lzt_stock_response(params, timeout_total=LZT_STOCK_TIMEOUT, max_retries=LZT_STOCK_RETRIES)
        if lzt_is_rate_limited_response(res):
            await e.edit(lzt_rate_limited_message(res), buttons=[[p_btn("Try Again Later", f"lzt_chk|{iso_code}|1")], [p_btn("Change Country", "srv_1_pg|1")]])
            return
        if isinstance(res, dict) and 'items' in res and len(res['items']) == 0 and params["country[]"] != country:
            params["country[]"] = country
            res = await fetch_lzt_stock_response(params, timeout_total=LZT_STOCK_TIMEOUT, max_retries=1)
            if lzt_is_rate_limited_response(res):
                await e.edit(lzt_rate_limited_message(res), buttons=[[p_btn("Try Again Later", f"lzt_chk|{iso_code}|1")], [p_btn("Change Country", "srv_1_pg|1")]])
                return

        if not res or 'items' not in res or len(res['items']) == 0:
            empty_msg = (f"❌ <b>Stock Empty!</b>\n\n"
                         f"There are currently no active listings for <b>{country} {flag}</b> on Server 1.\n"
                         f"Please choose another country or check back soon.")
            btns = [
                [p_btn("🔄 Refresh Catalog Info", f"lzt_chk|{iso_code}|1")],
                [p_btn("Change Country", "srv_1_pg|1")]
            ]
            await e.edit(empty_msg, buttons=btns)
            return

        matched_items = filter_lzt_items(res.get('items', []), flt)
        if not matched_items:
            empty_msg = (f"❌ <b>Stock Empty!</b>\n\n"
                         f"No listings matched your active filters for <b>{country} {flag}</b>.\n"
                         f"Try changing filters or choose another country.")
            btns = [
                [p_btn("⚙️ Change Filters", "lzt_toggle_filters")],
                [p_btn("🔄 Refresh Catalog Info", f"lzt_chk|{iso_code}|1")],
                [p_btn("Change Country", "srv_1_pg|1")]
            ]
            await e.edit(empty_msg, buttons=btns)
            return
        items = sorted(
            matched_items,
            key=lambda x: float(x.get('price_with_fee') or x.get('priceWithSellerFee') or x.get('price') or 99999),
            reverse=(item_sort == "price_high")
        )[:40]
        total_items = res.get('totalItems', len(items)) if len(matched_items) == len(res.get('items', [])) else len(matched_items)
        total_pages = max(1, (total_items + 39) // 40)

        markup = get_lzt_markup(country)
        starting_price = lzt_final_inr_price(items[0], markup) if items else 0
        sort_tag = "📊 Price High→Low" if item_sort == "price_high" else "📊 Price Low→High"
        next_item_sort = "price_high" if item_sort == "price_low" else "price_low"
        next_sort_label = "⬇️ Price High→Low" if item_sort == "price_low" else "⬆️ Price Low→High"

        msg = (f"📦 Found: {total_items} | Page {page}/{total_pages}\n"
               f"💰 {'Highest' if item_sort == 'price_high' else 'Starting'} Price: {format_price(uid, starting_price)}\n"
               f"🔽 Filters: {country} {flag} | {sort_tag} | "
               f"Spam: {flt['spam']} | Geo: {flt['geoblock']} | Mail: {flt['login_mail']} | "
               f"Premium: {flt['premium']} | Offline: {flt['offline']}\n\n"
               f"Tap an account to view details & buy:\n")

        grid_buttons = [[
            p_btn("⚙️ Change Filters", "lzt_toggle_filters"),
            p_btn(next_sort_label, f"lzt_item_sort|{iso_code}|{page}|{next_item_sort}")
        ]]
        grid_row = []

        for index, item in enumerate(items, start=1):
            final_price = lzt_final_inr_price(item, markup)
            global_index = (page - 1) * 40 + index

            item_id = int(item.get('item_id') or item.get('id'))
            btn_lbl = f"[{country_button_label(country, include_phone=False)} #{global_index}] - {format_price(uid, final_price)}"
            grid_row.append(p_btn(btn_lbl, f"lzt_view|{item_id}|{country}|{final_price}"))
            if len(grid_row) == 2:
                grid_buttons.append(grid_row)
                grid_row = []
        if grid_row:
            grid_buttons.append(grid_row)

        nav = []
        if page > 1: nav.append(p_btn("⬅️ Prev Page", f"lzt_chk|{iso_code}|{page-1}"))
        if total_items > (page * 40): nav.append(p_btn("Next Page ➡️", f"lzt_chk|{iso_code}|{page+1}"))
        if nav: grid_buttons.append(nav)

        grid_buttons.append([p_btn("Change Country", "srv_1_pg|1")])
        await e.edit(msg, buttons=grid_buttons)

    elif data.startswith("lzt_view|"):
        _, item_id, country, _price_hint = data.split("|")
        await render_lzt_product(e, uid, item_id, country)


    elif data.startswith("lzt_mass_buy|"):
        _, first_item_id, price_str, country = data.split("|", 3)
        if uid in user_lzt_purchases and (time.time() - user_lzt_purchases[uid]) < 180:
            return await safe_answer_cb(e, "⏳ Please wait. Your previous Server 1 purchase is still processing.", alert=True)
        user_lzt_purchases[uid] = time.time()
        iso_code = COUNTRY_CODES.get(country, ("US", "🇺🇸"))[0]
        target_price = int(float(price_str))
        reserve_done = False
        tried = 0
        skipped = 0
        last_error = "No matching accounts found."
        try:
            async with get_user_lock(uid):
                bal_row = cur.execute("SELECT balance FROM users WHERE user_id=?", (uid,)).fetchone()
                current_bal = bal_row[0] if bal_row else 0
                if current_bal < target_price:
                    return await safe_answer_cb(e, f"❌ Insufficient Balance! Need {P_INR}{target_price}", alert=True)
                cur.execute("UPDATE users SET balance = balance - ? WHERE user_id=? AND balance >= ?", (target_price, uid, target_price))
                if cur.rowcount == 0:
                    return await safe_answer_cb(e, f"❌ Insufficient Balance! Need {P_INR}{target_price}", alert=True)
                db.commit()
                reserve_done = True

            await e.edit(
                f"{P_TIME} <b>Mass Buy Started (Server 1)</b>\n\n"
                f"Target price: {format_price(uid, target_price)}\n"
                f"How it works: bot tries selected ID first, then other same-price IDs from this country until one purchase succeeds or all fail. Your balance is reserved now and refunded if all fail."
            )

            candidates = await get_lzt_candidate_items(country, target_price, preferred_item_id=first_item_id, max_pages=3)
            if not candidates:
                last_error = "No same-price Server 1 accounts were found."

            for item in candidates:
                candidate_id = str(item.get('item_id') or item.get('id') or '')
                if not candidate_id:
                    skipped += 1
                    continue
                latest_res = await lzt_request('GET', f"/{candidate_id}", params=lzt_currency_params())
                latest_item = latest_res.get('item') if isinstance(latest_res, dict) else item
                if not latest_item or lzt_item_requires_password(latest_item):
                    skipped += 1
                    last_error = "Skipped password-required account."
                    continue
                candidate_price = lzt_final_inr_price(latest_item, get_lzt_markup(country))
                if candidate_price != target_price:
                    skipped += 1
                    last_error = "Skipped account because price changed."
                    continue
                market_price = lzt_market_price(latest_item)
                if market_price is None:
                    skipped += 1
                    last_error = "Skipped account because Server 1 price was unavailable."
                    continue

                tried += 1
                try:
                    await e.edit(
                        f"{P_TIME} <b>Mass Buy Running...</b>\n\n"
                        f"Trying ID: <code>{candidate_id}</code>\n"
                        f"Tried: <b>{tried}</b> | Skipped: <b>{skipped}</b>\n"
                        f"Target price: {format_price(uid, target_price)}"
                    )
                except MessageNotModifiedError:
                    pass

                buy_res = await lzt_fast_buy_item(candidate_id, market_price)
                if buy_res and not lzt_purchase_has_error(buy_res):
                    purchased_id = lzt_purchase_item_id(buy_res, candidate_id)
                    phone, display_phone = await finish_lzt_purchase_success(uid, purchased_id, country, target_price)
                    reserve_done = False
                    msg = (f"{P_YES} <b>Mass Buy Success (Server 1)!</b>\n\n"
                           f"{P_PHONE} <b>Phone:</b> <code>{display_phone}</code>\n"
                           f"<tg-emoji emoji-id='5776233299424843260'>🌐</tg-emoji> <b>Country:</b> {country}\n"
                           f"<tg-emoji emoji-id='6028435952299413210'>ℹ</tg-emoji> <b>Purchased ID:</b> <code>{purchased_id}</code>\n"
                           f" <tg-emoji emoji-id='6030657343744644592'>🔁</tg-emoji> <b>Attempts:</b> {tried} tried, {skipped} skipped\n\n"
                           f"<i>Click Get OTP when you need the latest login code.</i>")
                    btns = [
                        [p_btn("🔄 Get OTP", f"lzt_get_otp|{phone}")],
                        [p_btn("⬅ Back", f"lzt_chk|{iso_code}|1"), p_btn("Back to Menu", "menu_main")]
                    ]
                    sent_msg = await e.edit(msg, buttons=btns)
                    s1_orders[phone] = {
                        'uid': uid, 'start_time': time.time(), 'paid': True, 'otp_sent': False,
                        'price': target_price, 'country': country, 'year': 2024,
                        'msg_id': sent_msg.id, 'phone_num': display_phone
                    }
                    return

                last_error = lzt_error_text(buy_res) or "Purchase failed for this ID."

            if reserve_done:
                async with get_user_lock(uid):
                    cur.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (target_price, uid))
                    db.commit()
                reserve_done = False
            return await e.edit(
                f"{P_NO} <b>Mass Buy Failed</b>\n\n"
                f"Tried: <b>{tried}</b> | Skipped: <b>{skipped}</b>\n"
                f"Reason: <code>{html.escape(str(last_error)[:500])}</code>\n\n"
                f"Your reserved balance was refunded.",
                buttons=[[p_btn("Back", f"lzt_chk|{iso_code}|1")], [p_btn("Change Country", "srv_1_pg|1")]]
            )
        finally:
            if reserve_done:
                async with get_user_lock(uid):
                    cur.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (target_price, uid))
                    db.commit()
            user_lzt_purchases.pop(uid, None)

    elif data.startswith("lzt_buy|"):
        _, item_id, price_str, country = data.split("|")
        if uid in user_lzt_purchases and (time.time() - user_lzt_purchases[uid]) < 180:
            return await safe_answer_cb(e, "⏳ Please wait. Your previous Server 1 purchase is still processing.", alert=True)
        user_lzt_purchases[uid] = time.time()
        final_price = float(price_str)
        iso_code = COUNTRY_CODES.get(country, ("US", "🇺🇸"))[0]
        try:
            latest_res = await lzt_request('GET', f"/{item_id}", params=lzt_currency_params())
            latest_item = latest_res.get('item') if isinstance(latest_res, dict) else None
            market_price = lzt_market_price(latest_item)
            if not latest_item or market_price is None:
                return await e.edit(f"{P_WARN} <b>Unable to load latest Server 1 price.</b>\nPlease refresh the stock and try again.", buttons=[[p_btn("Back", f"lzt_chk|{iso_code}|1")]])
            if lzt_item_requires_password(latest_item):
                return await e.edit(
                    f"{P_WARN} <b>Cannot buy this Server 1 account.</b>\nThis listing requires a seller login password, so the bot skipped it before charging your wallet.",
                    buttons=[[p_btn("Back", f"lzt_chk|{iso_code}|1")], [p_btn("Change Country", "srv_1_pg|1")]]
                )
            final_price = lzt_final_inr_price(latest_item, get_lzt_markup(country))

            async with get_user_lock(uid):
                bal_row = cur.execute("SELECT balance FROM users WHERE user_id=?", (uid,)).fetchone()
                current_bal = bal_row[0] if bal_row else 0
                if current_bal < final_price:
                    return await safe_answer_cb(e, f"❌ Insufficient Balance! Need {P_INR}{final_price}", alert=True)
                cur.execute("UPDATE users SET balance = balance - ? WHERE user_id=? AND balance >= ?", (final_price, uid, final_price))
                if cur.rowcount == 0:
                    return await safe_answer_cb(e, f"❌ Insufficient Balance! Need {P_INR}{final_price}", alert=True)
                db.commit()

            await e.edit(f"{P_TIME} <b>Purchasing from Server 1...</b>\n\nPlease wait for this purchase to finish before buying another account.")

            buy_res = await lzt_fast_buy_item(item_id, market_price)

            if lzt_purchase_has_error(buy_res):
                async with get_user_lock(uid):
                    cur.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (final_price, uid))
                    db.commit()
                err_text = lzt_error_text(buy_res)
                if "password" in err_text.lower():
                    return await e.edit(f"{P_WARN} <b>Purchase skipped and refunded.</b>\nServer 1 says this account requires a seller login password, so it cannot be bought safely by the bot.", buttons=[[p_btn("Back", f"lzt_chk|{iso_code}|1")], [p_btn("Change Country", "srv_1_pg|1")]])
                if "balance" in err_text.lower() or "средств" in err_text.lower() or "not enough" in err_text.lower():
                    return await e.edit(f"{P_WARN} <b>Server 1 Maintenance.</b>\nBalance refunded. Server 1 balance is not enough; please notify admin or use Server 2.", buttons=[[p_btn("Back", "menu_buy")]])
                if "timeout" in err_text.lower():
                    return await e.edit(f"{P_WARN} <b>Server 1 is slow right now.</b>\nMoney refunded. Please try again in a minute.", buttons=[[p_btn("Back", f"lzt_chk|{iso_code}|1")]])
                return await e.edit(f"{P_NO} <b>Purchase Failed!</b> Account was sold or API busy. Money refunded.", buttons=[[p_btn("Back", f"lzt_chk|{iso_code}|1")]])

            item_id = lzt_purchase_item_id(buy_res, item_id)
            res = await lzt_request('GET', f"/{item_id}", params=lzt_currency_params())
            phone_num = f"LZT_{item_id}"
            if res and 'item' in res:
                item = res['item']
                phone_num = item.get('phone') or item.get('telegram_phone') or item.get('login') or f"LZT_{item_id}"

            display_phone = normalize_lzt_phone(phone_num, item_id)
            phone = f"LZT_{item_id}"

            async with get_user_lock(uid):
                cur.execute(
                    "INSERT INTO orders (user_id, country, year, price, phone, otp, section) VALUES (?,?,?,?,?,?,?)",
                    (uid, country, 2024, final_price, display_phone, None, "SERVER1")
                )
                db.commit()
            await log_primary_purchase(uid, country, final_price, final_price, 2024, 1, display_phone, "SERVER1")
            await try_lzt_reset_authorizations(item_id)

            msg = (f"{P_YES} <b>Account Purchased (Server 1)!</b>\n\n"
                   f"{P_PHONE} <b>Phone:</b> <code>{display_phone}</code>\n"
                   f"🏳️ <b>Country:</b> {country}\n\n"
                   f"<i>Click Get OTP when you need the latest login code.</i>")

            btns = [
                [p_btn("🔄 Get OTP", f"lzt_get_otp|{phone}")],
                [p_btn("⬅ Back", f"lzt_chk|{iso_code}|1"), p_btn("Back to Menu", "menu_main")]
            ]
            sent_msg = await e.edit(msg, buttons=btns)
            s1_orders[phone] = {
                'uid': uid,
                'start_time': time.time(),
                'paid': True,
                'otp_sent': False,
                'price': final_price,
                'country': country,
                'year': 2024,
                'msg_id': sent_msg.id,
                'phone_num': display_phone
            }
        finally:
            user_lzt_purchases.pop(uid, None)

    elif data.startswith("lzt_get_otp|"):
        phone = data.split("|")[1]
        if phone not in s1_orders: return await safe_answer_cb(e, "Session Expired.", alert=True)
        order = s1_orders[phone]
        item_id = phone.split("_")[1]
        country = order['country']
        iso_code = COUNTRY_CODES.get(country, ("US", "🇺🇸"))[0]

        await e.answer("Fetching OTP from Server 1...", alert=False)
        code, verified, res = await get_verified_lzt_otp(item_id, attempts=3, delay=1.5)

        display_phone = order.get('phone_num') or normalize_lzt_phone(None, item_id)

        if code:
            async with get_user_lock(uid):
                cur.execute("UPDATE orders SET otp=? WHERE phone=? AND user_id=? AND section='SERVER1'", (code, display_phone, uid))
                db.commit()
            msg = (f"{P_YES} <b>Latest OTP Fetched!</b>\n\n"
                   f"{P_PHONE} <b>Phone:</b> <code>{display_phone}</code>\n"
                   f"🏳️ <b>Country:</b> {country}\n"
                   f"{P_TIME} <b>OTP:</b> <code>{code}</code>\n\n"
                   f"{P_SHIELD} <b>Server 1 double-check:</b> {'Verified' if verified else 'Best latest code'}\n\n"
                   f"<i>Use this code to login.</i>")
            btns = [
                [p_btn("🔄 Get OTP Again", f"lzt_get_otp|{phone}")],
                [p_btn("⬅ Back", f"lzt_chk|{iso_code}|1"), p_btn("Back to Menu", "menu_main")]
            ]
            try: await e.edit(msg, buttons=btns)
            except MessageNotModifiedError: pass
        else:
            await e.answer("⏳ OTP not available yet. Wait and retry.", alert=True)

    elif data.startswith("lzt_logout|"):
        phone = data.split("|")[1]
        if phone in s1_orders:
            order = s1_orders.pop(phone)
            item_id = phone.split("_")[1]
            reset_res = await lzt_request('POST', f"/{item_id}/telegram-reset-authorizations")
            reset_errors = reset_res.get('errors', []) if isinstance(reset_res, dict) else []
            if reset_errors:
                err_txt = str(reset_errors[0])
                if "24 hour" in err_txt.lower() or "24 hours" in err_txt.lower() or "too new authorization" in err_txt.lower():
                    return await e.edit("⚠️ <b>Logout scheduled later.</b>\nTelegram limits reset for ~24h after new authorization.\n\nYou can come back later and press logout again.", buttons=[[p_btn("Back to Menu", "menu_main")]])
        await e.edit(f"{P_YES} <b>Session Closed from Server 1 successfully.</b>", buttons=[[p_btn("Back to Menu", "menu_main")]])


# ============================================================
# ENTRY POINTS used by the rest of this bot
# ============================================================
async def view_buy1_lzt(update, page=1):
    e, uid = Event(update), update.effective_user.id
    if not (is_buy1_online() or is_admin(uid)):
        await show_maintenance(uid, "buy1"); return
    await render_server1_country_page(e, uid, page)

async def view_lzt_all_countries(update):
    await send_all_countries_list(update.effective_user.id)

async def handle_server1(update, data):
    e, uid = Event(update), update.effective_user.id
    data = _long_data.get(data, data)
    if data == "buy1" or data.startswith("lzt_pg|"):
        data = "srv_1_pg|" + (data.split("|")[1] if "|" in data else "1")
    if (data.startswith(("lzt_buy|", "lzt_mass_buy|")) and not is_admin(uid)
            and not (is_buy1_online() and is_server1_online())):
        await e.answer("Server 1 is under maintenance!", alert=True); return
    await s1_callback(e, uid, data)

# ---- cross-module imports (bottom, same as the rest of the project) ----
from buttons import ibtn
from config import LZT_PRICE_CURRENCY, LZT_STOCK_RETRIES, LZT_STOCK_TIMEOUT, STOCK_CACHE_TTL, log
from context import cur, current_ctx, db
from database import get_user, is_admin, is_buy1_online, is_server1_online, safe_get
from history import record_balance_history
from logs import log_purchase_both
from lzt_api import (
    CALLING_CODES, COUNTRY_CODES, country_button_label, country_slug, fetch_lzt_stock_response,
    filter_lzt_items, find_country_matches, get_country_button_code, get_filter_key, get_lzt_markup,
    get_user_filters, get_verified_lzt_otp, lzt_currency_params, lzt_error_text, lzt_fast_buy_item,
    lzt_final_inr_price, lzt_is_rate_limited_response, lzt_item_country_name, lzt_item_requires_password,
    lzt_market_price, lzt_price_breakdown, lzt_purchase_has_error, lzt_purchase_item_id,
    lzt_rate_limited_message, lzt_request, normalize_lzt_phone, resolve_lzt_token,
    save_user_preferences, try_lzt_reset_authorizations, user_refresh_wait
)
from rich_ui import build_deep_link_s1
from state import (
    active_filter_keys, active_lzt_cache_targets, cached_lzt_stock, cached_lzt_stock_at,
    get_user_lock, lzt_search_state, user_lzt_purchases, user_refresh_cooldown
)
from views import show_maintenance
