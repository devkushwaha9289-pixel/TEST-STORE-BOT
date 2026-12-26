#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
VILLAGEE SMS SHOP v28.1 — bot_manager.py
Multi-bot manager (add/stop/start/remove bots).
"""

import os, re
import mongo_store
from html import escape
from telegram import InlineKeyboardMarkup

# ============================================================
# BOT MANAGER
# ============================================================
async def view_bot_manager(update):
    uid = update.effective_user.id
    if not is_master_owner(uid): return
    cfg = load_bots_config(); bots = cfg.get("bots", {})
    table = [["#","🤖 BOT","👤 OWNER","⚡ STATUS"]]; rows_btns = []
    for i, (tk, info) in enumerate(bots.items(), 1):
        un = info.get("username", "unknown")
        oids = MASTER_OWNER_IDS if info.get("is_master") else bot_info_owner_ids(info)
        ow = ", ".join(str(x) for x in oids) or "—"
        is_m = info.get("is_master", False)
        ctx = BOTS_BY_USERNAME.get(un)
        st = "🟢 ON" if ctx and ctx.started else "🔴 OFF"
        if is_m: st = "👑 MASTER"
        table.append([str(i), f"@{un}"[:24], ow, st])
        rows_btns.append([ibtn(f"@{un} ({len(oids)} owner{'s' if len(oids) != 1 else ''})", f"adm_bot_view|{tk[:15]}", emoji="🤖", style="primary")])
    if not table[1:]: table.append(["—","—","—","—"])
    kbr = [[ibtn("➕ ADD","adm_bot_add",emoji="➕",style="success"),
            ibtn("👑 MASTER OWNERS","adm_master_menu",emoji="👑",style="danger")]]
    if rows_btns: kbr.extend(rows_btns[:10])
    kbr.append([ibtn("🔄 Refresh","adm_bots_menu",emoji="🔄",style="primary")])
    kbr.append([ibtn("BACK","admin_panel",emoji="🔙",style="primary")])
    await send_rich_async(uid, [make_heading("🤖 BOT MANAGER", 2),
        make_paragraph("👑 Master: " + ", ".join(str(x) for x in MASTER_OWNER_IDS)),
        make_paragraph(f"🤖 Bots: {len(bots)}"),
        make_table(table)],
        reply_markup=InlineKeyboardMarkup(kbr).to_dict(),
        fallback_text=f"BOTS {len(bots)}", edit_query=_edit_query_of(update))

async def handle_add_bot_token(update, context, token):
    uid = update.effective_user.id
    if not is_master_owner(uid): return
    token = token.strip()
    if ":" not in token or len(token) < 20:
        await update.message.reply_text(f"{emo('❌')} Invalid token.", parse_mode="HTML"); return
    cfg = load_bots_config()
    if token in cfg.get("bots", {}):
        await update.message.reply_text(f"{emo('⚠️')} Already added.", parse_mode="HTML"); return
    await update.message.reply_text(f"{emo('⏳')} Fetching...", parse_mode="HTML")
    uname = await fetch_bot_username(token)
    if not uname:
        await update.message.reply_text(f"{emo('❌')} Invalid.", parse_mode="HTML"); return
    if uname in BOTS_BY_USERNAME:
        await update.message.reply_text(f"{emo('⚠️')} Already running.", parse_mode="HTML"); return
    temp_data[uid] = {'admin_action': 'adm_bot_add_owner', 'new_bot_token': token, 'new_bot_username': uname}
    await update.message.reply_text(f"{emo('✅')} <b>@{escape(uname)}</b>\n\n{emo('📝')} 1/6 Send OWNER ID (1 or more, space/comma separated):",
        parse_mode="HTML", reply_markup=InlineKeyboardMarkup([[ibtn("CANCEL","cancel",emoji="🚫",style="danger")]]))

_STEPS = {
    "admins": "2/6 ADMIN IDs bhejo (space/comma), ya - (skip)",
    "mongo":  "3/6 Is bot ka NAYA MongoDB URI bhejo (mongodb+srv://...)",
    "key":    "4/6 Itachi Pay API KEY bhejo, ya - (baad me set)",
    "secret": "5/6 Itachi Pay API SECRET bhejo, ya -",
    "support":"6/6 Support username bhejo (@name), ya -",
}

async def handle_add_bot_owner(update, context, text):
    """Wizard: owner -> admins -> MongoDB -> Itachi key/secret -> support -> create."""
    uid = update.effective_user.id
    if not is_master_owner(uid): return
    state = temp_data.get(uid, {})
    token = state.get('new_bot_token'); uname = state.get('new_bot_username')
    if not token or not uname: temp_data.pop(uid, None); return
    step = state.get('step', 'owner'); val = text.strip(); skip = val == "-"
    async def reply(msg):
        await context.bot.send_message(uid, msg, parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[ibtn("CANCEL","cancel",emoji="🚫",style="danger")]]))
    if step in ("mongo", "key", "secret"):
        try: await update.message.delete()          # do not leave secrets in chat
        except Exception: pass
    if step in ("owner", "admins"):
        ids = [] if (skip and step == "admins") else parse_ids(val)
        if not ids and not (skip and step == "admins"):
            await reply("❌ Invalid ID."); return
        state[step] = ids
        nxt = "admins" if step == "owner" else "mongo"
    elif step == "mongo":
        if not val.startswith(("mongodb://", "mongodb+srv://")):
            await reply("❌ Valid MongoDB URI bhejo."); return
        used = [i.get("mongo_uri") for i in load_bots_config().get("bots", {}).values()]
        if val == os.getenv("MONGO_URI", "").strip() or val in used:
            await reply("❌ Ye URI pehle se kisi bot me laga hai. Naya URI bhejo."); return
        try:
            mongo_store.remove_bot(uname)
            old = os.path.join("bots", uname, ".mongo_state.json")
            if os.path.exists(old): os.remove(old)
            mongo_store.add_bot(uname, val)
        except Exception as e:
            await reply(f"❌ MongoDB connect nahi hua ({type(e).__name__}). URI check karke phir bhejo."); return
        state["mongo"] = val; nxt = "key"
    elif step in ("key", "secret"):
        state[step] = "" if skip else val
        nxt = "secret" if step == "key" else "support"
    else:
        state["support"] = "" if skip else val.lstrip("@")
        await _create_bot(update, context, state); return
    state["step"] = nxt; temp_data[uid] = state
    await reply(_STEPS[nxt])

async def _create_bot(update, context, st):
    uid = update.effective_user.id
    token, uname, owners = st['new_bot_token'], st['new_bot_username'], st['owner']
    cfg = load_bots_config()
    cfg.setdefault("bots", {})[token] = {"owner_id": owners[0], "owner_ids": owners,
        "username": uname, "is_master": False, "mongo_uri": st["mongo"]}
    save_bots_config(cfg); temp_data.pop(uid, None)
    try:
        ctx = BotContext(token, uname, owners, is_master=False)
        cur_ = ctx.db.cursor()
        url = f"https://t.me/{st['support']}" if st['support'] else f"tg://user?id={owners[0]}"
        name = f"@{st['support']}" if st['support'] else "Owner"
        for k, v in (("itachi_key", st["key"]), ("itachi_secret", st["secret"]), ("support_url", url),
                     ("update_url", url), ("contact_1", name), ("contact_2", name), ("gmail_email", ""),
                     ("gmail_app_password", ""), ("fampay_upi_id", ""), ("manual_upi_id", "")):
            cur_.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?,?)", (k, v))
        for a in st["admins"]:
            cur_.execute("INSERT OR IGNORE INTO admins (user_id) VALUES (?)", (a,))
            cur_.execute("""UPDATE admins SET p_add_stock=1,p_manage_stock=1,p_stats=1,p_bal=1,p_settings=1,
                            p_users=1,p_broadcast=1,p_products=1,p_admin_mgmt=1 WHERE user_id=?""", (a,))
        ctx.db.commit()
        BOTS_BY_TOKEN[token] = ctx; BOTS_BY_USERNAME[uname] = ctx; BOT_CONTEXTS.append(ctx)
        await ctx.start()
        ids = lambda x: ", ".join(f"<code>{i}</code>" for i in x) or "—"
        await context.bot.send_message(uid,
            f"✅ <b>Bot ready: @{escape(uname)}</b>\n👤 Owners: {ids(owners)}\n🛡 Admins: {ids(st['admins'])}\n"
            f"🗄 MongoDB: connected (bot_{escape(uname)})\n💳 Itachi: {'SET' if st['key'] and st['secret'] else 'NOT SET'}\n"
            f"📞 Support: {escape(name)}", parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[ibtn("BOTS","adm_bots_menu",emoji="🔙",style="primary")]]))
    except Exception as e:
        log.error(f"start: {e}")
        await context.bot.send_message(uid, f"❌ Failed: {html_safe_error(e)}", parse_mode="HTML")

async def view_bot_detail(update, tp):
    uid = update.effective_user.id
    if not is_master_owner(uid): return
    cfg = load_bots_config()
    ft = next((tk for tk in cfg.get("bots", {}) if tk.startswith(tp)), None)
    if not ft:
        try: await update.callback_query.answer("Not found", show_alert=True)
        except: pass
        return
    info = cfg["bots"][ft]; un = info.get("username","unknown")
    is_m = info.get("is_master", False)
    oids = list(MASTER_OWNER_IDS) if is_m else bot_info_owner_ids(info)
    ow = ", ".join(str(x) for x in oids) or "—"
    ctx = BOTS_BY_USERNAME.get(un)
    st = "🟢 RUNNING" if ctx and ctx.started else "🔴 STOPPED"
    if is_m: st = "👑 MASTER"
    kbr = [
        [ibtn("👤 OWNERS","adm_bot_owners|"+ft[:15],emoji="👤",style="primary")],
        [ibtn("🛑 STOP","adm_bot_stop|"+ft[:15],emoji="🛑",style="danger")],
        [ibtn("▶️ START","adm_bot_start|"+ft[:15],emoji="▶️",style="success")],
        [ibtn("🗑️ REMOVE","adm_bot_remove_ask|"+ft[:15],emoji="🗑️",style="danger")],
        [ibtn("BACK","adm_bots_menu",emoji="🔙",style="primary")]]
    if is_m: kbr = [[ibtn("BACK","adm_bots_menu",emoji="🔙",style="primary")]]
    await send_rich_async(uid, [make_heading(f"🤖 @{un}", 2),
        make_table([["ℹ️ INFO","📋 VALUE"],["🤖", f"@{un}"],["👤 Owners", str(ow)],
                    ["👑 Master", "YES" if is_m else "NO"],["⚡ Status", st]])],
        reply_markup=InlineKeyboardMarkup(kbr).to_dict(),
        fallback_text=f"@{un} | {st}", edit_query=_edit_query_of(update))

async def stop_bot_by_token_prefix(tp):
    cfg = load_bots_config()
    ft = next((tk for tk in cfg.get("bots",{}) if tk.startswith(tp)), None)
    if not ft: return False, "Not found"
    info = cfg["bots"][ft]; un = info.get("username")
    ctx = BOTS_BY_USERNAME.get(un)
    if not ctx: return False, "Not running"
    if ctx.is_master: return False, "Cannot stop master"
    try: await ctx.stop(); return True, f"Stopped @{un}"
    except Exception as e: return False, str(e)

async def start_bot_by_token_prefix(tp):
    cfg = load_bots_config()
    ft = next((tk for tk in cfg.get("bots",{}) if tk.startswith(tp)), None)
    if not ft: return False, "Not found"
    info = cfg["bots"][ft]; un = info.get("username")
    ctx = BOTS_BY_USERNAME.get(un)
    if not ctx:
        try:
            if info.get("mongo_uri"): mongo_store.add_bot(un, info["mongo_uri"])
            ctx = BotContext(ft, un, bot_info_owner_ids(info) or info.get("owner_id",0), info.get("is_master",False))
            BOTS_BY_TOKEN[ft] = ctx; BOTS_BY_USERNAME[un] = ctx; BOT_CONTEXTS.append(ctx)
        except Exception as e: return False, str(e)
    if ctx.started: return False, "Already running"
    try: await ctx.start(); return True, f"Started @{un}"
    except Exception as e: return False, str(e)

async def remove_bot_by_token_prefix(tp):
    cfg = load_bots_config()
    ft = next((tk for tk in cfg.get("bots",{}) if tk.startswith(tp)), None)
    if not ft: return False, "Not found"
    info = cfg["bots"][ft]; un = info.get("username")
    if info.get("is_master"): return False, "Cannot remove master"
    ctx = BOTS_BY_USERNAME.get(un)
    if ctx:
        try: await ctx.stop()
        except: pass
        BOTS_BY_USERNAME.pop(un, None); BOTS_BY_TOKEN.pop(ft, None)
        try: BOT_CONTEXTS.remove(ctx)
        except: pass
    mongo_store.remove_bot(un)
    cfg["bots"].pop(ft, None); save_bots_config(cfg)
    return True, f"Removed @{un}"


# ============================================================
# MULTI OWNER MANAGEMENT (master owner only)
# ============================================================
def _find_token(tp):
    cfg = load_bots_config()
    return next((tk for tk in cfg.get("bots", {}) if tk.startswith(tp)), None), cfg

async def view_bot_owners(update, tp):
    uid = update.effective_user.id
    if not is_master_owner(uid): return
    ft, cfg = _find_token(tp)
    if not ft:
        try: await update.callback_query.answer("Not found", show_alert=True)
        except: pass
        return
    info = cfg["bots"][ft]; un = info.get("username", "unknown")
    if info.get("is_master"):
        await view_master_owners(update); return
    oids = bot_info_owner_ids(info)
    table = [["#", "👤 OWNER ID"]] + [[str(i), str(o)] for i, o in enumerate(oids, 1)]
    kbr = [[ibtn("➕ ADD OWNER", "adm_bot_addowner|" + ft[:15], emoji="➕", style="success")]]
    for o in oids:
        kbr.append([ibtn(f"➖ REMOVE {o}", f"adm_bot_rmowner|{ft[:15]}|{o}", emoji="🗑️", style="danger")])
    kbr.append([ibtn("BACK", "adm_bot_view|" + ft[:15], emoji="🔙", style="primary")])
    await send_rich_async(uid, [make_heading(f"👤 OWNERS — @{un}", 2), make_paragraph(f"Total: {len(oids)}"),
                                make_table(table)],
        reply_markup=InlineKeyboardMarkup(kbr).to_dict(),
        fallback_text=f"@{un} owners: {', '.join(map(str, oids))}", edit_query=_edit_query_of(update))

async def handle_add_extra_bot_owner(update, context, text):
    uid = update.effective_user.id
    if not is_master_owner(uid): return
    state = temp_data.get(uid, {}); token = state.get("owner_bot_token")
    ids = parse_ids(text)
    if not token or not ids:
        await update.message.reply_text(f"{emo('❌')} Invalid ID.", parse_mode="HTML"); return
    done, skipped = [], []
    for i in ids:
        ok, _m = add_bot_owner(token, i)
        (done if ok else skipped).append(i)
    temp_data.pop(uid, None)
    msg = f"{emo('✅')} Owner(s) added: " + (", ".join(f"<code>{i}</code>" for i in done) or "—")
    if skipped: msg += "\n⚠️ Already owner: " + ", ".join(f"<code>{i}</code>" for i in skipped)
    await update.message.reply_text(msg, parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([[ibtn("OWNERS", "adm_bot_owners|" + token[:15], emoji="👤", style="primary")]]))

async def view_master_owners(update):
    uid = update.effective_user.id
    if not is_master_owner(uid): return
    table = [["#", "👑 MASTER OWNER", "SOURCE"]]
    kbr = [[ibtn("➕ ADD MASTER OWNER", "adm_master_add", emoji="➕", style="success")]]
    for i, o in enumerate(MASTER_OWNER_IDS, 1):
        from_env = is_permanent_master_owner(o)
        table.append([str(i), str(o), "PERMANENT" if from_env else "ADDED"])
        if not from_env:
            kbr.append([ibtn(f"➖ REMOVE {o}", f"adm_master_rm|{o}", emoji="🗑️", style="danger")])
    kbr.append([ibtn("BACK", "adm_bots_menu", emoji="🔙", style="primary")])
    await send_rich_async(uid, [make_heading("👑 MASTER OWNERS", 2),
        make_paragraph("Master owners control every bot. PERMANENT ones are hardcoded in context.py (PERMANENT_OWNER_IDS) or set as config.py's MASTER_OWNER_ID, and can't be removed here."),
        make_table(table)],
        reply_markup=InlineKeyboardMarkup(kbr).to_dict(),
        fallback_text="MASTER OWNERS: " + ", ".join(map(str, MASTER_OWNER_IDS)), edit_query=_edit_query_of(update))

async def handle_add_master_owner(update, context, text):
    uid = update.effective_user.id
    if not is_master_owner(uid): return
    ids = parse_ids(text)
    if not ids:
        await update.message.reply_text(f"{emo('❌')} Invalid ID.", parse_mode="HTML"); return
    added = [i for i in ids if add_master_owner(i)]
    temp_data.pop(uid, None)
    await update.message.reply_text(
        f"{emo('✅')} Master owner(s) added: " + (", ".join(f"<code>{i}</code>" for i in added) or "— (already master)"),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([[ibtn("MASTER OWNERS", "adm_master_menu", emoji="👑", style="danger")]]))


# ============================================================
# CROSS-MODULE IMPORTS (kept at bottom so circular references between
# modules resolve safely — every definition above already exists).
# ============================================================
from buttons import ibtn
from config import log
from context import (
    BOTS_BY_TOKEN, BOTS_BY_USERNAME, BOT_CONTEXTS, BotContext, MASTER_OWNER_ID, MASTER_OWNER_IDS,
    add_bot_owner, add_master_owner, bot_info_owner_ids, fetch_bot_username, is_permanent_master_owner,
    load_bots_config, parse_ids, save_bots_config
)
from database import is_master_owner
from emojis import emo
from rich_ui import _edit_query_of, make_heading, make_paragraph, make_table, send_rich_async
from state import temp_data
from utils import html_safe_error
