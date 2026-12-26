#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
VILLAGEE SMS SHOP v28.1 — lzt_api.py
LZT Market API layer: rate-limit, sessions, requests, filters, pricing, OTP.
"""

import re, time, asyncio, socket, aiohttp, json, json as _json, logging as _logging
import os, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone

# Runtime state that is RE-ASSIGNED via `global` — it must live in the same module
# as the functions that assign it (Python `from x import y` would copy the value).
_lzt_missing_logged = False
_lzt_session = None
_lzt_rate_lock = asyncio.Lock()
_lzt_last_request_at = 0.0
_lzt_blocked_until = 0.0

def reset_lzt_missing_logged():
    """Used by admin text handler (other module) to reset the flag."""
    global _lzt_missing_logged
    _lzt_missing_logged = False

# ============================================================
# LZT
# ============================================================
LZT_COUNTRY_CATALOG = {
    "Argentina": ("AR","🇦🇷","54"),"Australia": ("AU","🇦🇺","61"),"Austria": ("AT","🇦🇹","43"),
    "Bangladesh": ("BD","🇧🇩","880"),"Belgium": ("BE","🇧🇪","32"),"Brazil": ("BR","🇧🇷","55"),
    "Canada": ("CA","🇨🇦","1"),"Chile": ("CL","🇨🇱","56"),"China": ("CN","🇨🇳","86"),
    "Colombia": ("CO","🇨🇴","57"),"Egypt": ("EG","🇪🇬","20"),"France": ("FR","🇫🇷","33"),
    "Germany": ("DE","🇩🇪","49"),"Hong Kong": ("HK","🇭🇰","852"),"India": ("IN","🇮🇳","91"),
    "Indonesia": ("ID","🇮🇩","62"),"Iran": ("IR","🇮🇷","98"),"Iraq": ("IQ","🇮🇶","964"),
    "Italy": ("IT","🇮🇹","39"),"Japan": ("JP","🇯🇵","81"),"Kazakhstan": ("KZ","🇰🇿","7"),
    "Kenya": ("KE","🇰🇪","254"),"Malaysia": ("MY","🇲🇾","60"),"Mexico": ("MX","🇲🇽","52"),
    "Morocco": ("MA","🇲🇦","212"),"Nepal": ("NP","🇳🇵","977"),"Netherlands": ("NL","🇳🇱","31"),
    "Nigeria": ("NG","🇳🇬","234"),"Pakistan": ("PK","🇵🇰","92"),"Peru": ("PE","🇵🇪","51"),
    "Philippines": ("PH","🇵🇭","63"),"Poland": ("PL","🇵🇱","48"),"Portugal": ("PT","🇵🇹","351"),
    "Romania": ("RO","🇷🇴","40"),"Russia": ("RU","🇷🇺","7"),"Saudi Arabia": ("SA","🇸🇦","966"),
    "Singapore": ("SG","🇸🇬","65"),"South Africa": ("ZA","🇿🇦","27"),"South Korea": ("KR","🇰🇷","82"),
    "Spain": ("ES","🇪🇸","34"),"Sri Lanka": ("LK","🇱🇰","94"),"Thailand": ("TH","🇹🇭","66"),
    "Turkey": ("TR","🇹🇷","90"),"Ukraine": ("UA","🇺🇦","380"),
    "United Arab Emirates": ("AE","🇦🇪","971"),"United Kingdom": ("GB","🇬🇧","44"),
    "United States": ("US","🇺🇸","1"),"Uzbekistan": ("UZ","🇺🇿","998"),"Vietnam": ("VN","🇻🇳","84"),
}

# Extra Server 1 countries — kept in sync with tg sell.py.
MORE_SERVER1_COUNTRIES = """
Åland Islands|ALA|🇦🇽|358
American Samoa|ASM|🇦🇸|1
Andorra|AND|🇦🇩|376
Anguilla|AIA|🇦🇮|1
Antarctica|ATA|🇦🇶|672
Antigua and Barbuda|ATG|🇦🇬|1
Aruba|ABW|🇦🇼|297
Bahamas|BHS|🇧🇸|1
Barbados|BRB|🇧🇧|1
Belarus|BLR|🇧🇾|375
Benin|BEN|🇧🇯|229
Bermuda|BMU|🇧🇲|1
Bhutan|BTN|🇧🇹|975
Bolivia|BOL|🇧🇴|591
Bosnia and Herzegovina|BIH|🇧🇦|387
Bouvet Island|BVT|🇧🇻|47
British Indian Ocean Territory|IOT|🇮🇴|246
British Virgin Islands|VGB|🇻🇬|1
Brunei|BRN|🇧🇳|673
Bulgaria|BGR|🇧🇬|359
Burkina Faso|BFA|🇧🇫|226
Burundi|BDI|🇧🇮|257
Cambodia|KHM|🇰🇭|855
Cameroon|CMR|🇨🇲|237
Canary Islands|CNR|🇮🇨|34
Caribbean Netherlands|BES|🇧🇶|599
Cayman Islands|CYM|🇰🇾|1
Congo (DRC)|COD|🇨🇩|243
Cook Islands|COK|🇨🇰|682
Côte d’Ivoire|CIV|🇨🇮|225
Croatia|HRV|🇭🇷|385
Curaçao|CUW|🇨🇼|599
Cyprus|CYP|🇨🇾|357
Czechia|CZE|🇨🇿|420
Equatorial Guinea|GNQ|🇬🇶|240
Eritrea|ERI|🇪🇷|291
Eswatini|SWZ|🇸🇿|268
Ethiopia|ETH|🇪🇹|251
Falkland Islands|FLK|🇫🇰|500
Faroe Islands|FRO|🇫🇴|298
French Guiana|GUF|🇬🇫|594
French Polynesia|PYF|🇵🇫|689
French Southern Territories|ATF|🇹🇫|262
Gambia|GMB|🇬🇲|220
Gibraltar|GIB|🇬🇮|350
Guernsey|GGY|🇬🇬|44
Guinea|GIN|🇬🇳|224
Guinea-Bissau|GNB|🇬🇼|245
Heard Island and McDonald Islands|HMD|🇭🇲|672
Isle of Man|IMN|🇮🇲|44
Jersey|JEY|🇯🇪|44
Kosovo|XKX|🇽🇰|383
Liberia|LBR|🇱🇷|231
Liechtenstein|LIE|🇱🇮|423
Mali|MLI|🇲🇱|223
Marshall Islands|MHL|🇲🇭|692
Martinique|MTQ|🇲🇶|596
Mayotte|MYT|🇾🇹|262
Micronesia|FSM|🇫🇲|691
Monaco|MCO|🇲🇨|377
Mongolia|MNG|🇲🇳|976
Montenegro|MNE|🇲🇪|382
Montserrat|MSR|🇲🇸|1
Namibia|NAM|🇳🇦|264
Nauru|NRU|🇳🇷|674
New Caledonia|NCL|🇳🇨|687
Niue|NIU|🇳🇺|683
Norfolk Island|NFK|🇳🇫|672
North Korea|PRK|🇰🇵|850
North Macedonia|MKD|🇲🇰|389
Northern Mariana Islands|MNP|🇲🇵|1
Pitcairn Islands|PCN|🇵🇳|64
Réunion|REU|🇷🇪|262
Rwanda|RWA|🇷🇼|250
Saint Barthélemy|BLM|🇧🇱|590
Saint Helena|SHN|🇸🇭|290
Saint Kitts and Nevis|KNA|🇰🇳|1
Saint Lucia|LCA|🇱🇨|1
Saint Martin|MAF|🇲🇫|590
Saint Pierre and Miquelon|SPM|🇵🇲|508
Saint Vincent and the Grenadines|VCT|🇻🇨|1
San Marino|SMR|🇸🇲|378
São Tomé and Príncipe|STP|🇸🇹|239
Sint Maarten|SXM|🇸🇽|1
Slovakia|SVK|🇸🇰|421
South Georgia and South Sandwich Islands|SGS|🇬🇸|500
Svalbard and Jan Mayen|SJM|🇸🇯|47
Tanzania|TZA|🇹🇿|255
Tokelau|TKL|🇹🇰|690
Turks and Caicos Islands|TCA|🇹🇨|1
Tuvalu|TUV|🇹🇻|688
Vatican City|VAT|🇻🇦|379
Venezuela|VEN|🇻🇪|58
U.S. Virgin Islands|VIR|🇻🇮|1
Wallis and Futuna|WLF|🇼🇫|681
Western Sahara|ESH|🇪🇭|212
Zimbabwe|ZWE|🇿🇼|263
"""
for _line in MORE_SERVER1_COUNTRIES.strip().splitlines():
    _name, _code, _flag, _calling = _line.split("|")
    LZT_COUNTRY_CATALOG.setdefault(_name, (_code, _flag, _calling))
    

def resolve_lzt_token():
    env_token = (LZT_TOKEN or "").strip()
    if env_token and current_ctx().is_master:
        return env_token
    try:
        row = cur.execute("SELECT value FROM settings WHERE key='lzt_token'").fetchone()
        if row and str(row[0]).strip():
            return str(row[0]).strip()
    except Exception:
        pass
    return ""

def _normalize_daybreak(value):
    return normalize_daybreak(value)

def get_user_daybreak(uid):
    """Per-user daybreak choice; falls back to the admin default."""
    v = get_setting(f"lzt_daybreak_{uid}", "")
    if str(v).strip() == "":
        v = get_setting("lzt_default_daybreak", str(DEFAULT_DAYBREAK))
    return normalize_daybreak(v)

def set_user_daybreak(uid, value):
    set_setting(f"lzt_daybreak_{uid}", str(normalize_daybreak(value)))

def lzt_item_last_edited_ts(item):
    """Return the listing's last-edited timestamp as Unix seconds.

    Primary LZT field: edit_date. Several fallback field names are supported
    for compatibility with older API responses.
    """
    if not isinstance(item, dict):
        return None

    value = None
    for field in ("edit_date",) + tuple(LAST_EDIT_FIELD_CANDIDATES):
        candidate = item.get(field)
        if candidate not in (None, "", 0, "0", False):
            value = candidate
            break

    if value is None:
        return None

    try:
        if isinstance(value, (int, float)):
            ts = float(value)
        else:
            raw = str(value).strip()
            try:
                dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                ts = dt.timestamp()
            except Exception:
                ts = float(raw)

        if ts > 1e12:
            ts /= 1000.0

        return ts if ts > 0 else None
    except (TypeError, ValueError, OverflowError):
        return None


def lzt_item_last_edited_age_seconds(item, now=None):
    ts = lzt_item_last_edited_ts(item)
    if ts is None:
        return None

    if now is None:
        server_now = item.get("serverTime") if isinstance(item, dict) else None
        try:
            current = float(server_now) if server_now not in (None, "", 0, "0") else time.time()
        except (TypeError, ValueError):
            current = time.time()
    else:
        current = float(now)
    age = current - ts

    if age < 0:
        return None

    return age


def lzt_item_age_seconds(item):
    # Backward-compatible name used by the existing UI.
    return lzt_item_last_edited_age_seconds(item)


def lzt_item_is_eligible(item, daybreak="any"):
    """Eligible when the listing's last-edited age reaches the chosen daybreak
    (any = always, 1 = 86400s, 7 = 604800s ...). Returns (ok, age_seconds)."""
    age = lzt_item_last_edited_age_seconds(item)
    need = daybreak_seconds(daybreak)
    if need <= 0:
        return True, age
    if age is None:
        return (False, None)
    return (age >= need), age


def lzt_currency_to_inr_rate(currency):
    currency = str(currency or LZT_PRICE_CURRENCY).strip().lower()
    if currency == "usd":
        return get_usdt_rate()
    rate_defaults = {
        "rub": 1.05,
        "eur": 100.0,
        "gbp": 118.0,
        "cny": 13.0,
        "uah": 2.3,
        "kzt": 0.2,
        "byn": 29.0,
        "try": 2.9,
        "jpy": 0.62,
        "brl": 17.0,
    }
    return get_rate(f"{currency}_inr_rate", rate_defaults.get(currency, 1.05))

def lzt_price_currency(item):
    if isinstance(item, dict):
        for key in ("currency", "price_currency", "priceCurrency", "currency_code", "currencyCode"):
            value = item.get(key)
            if value:
                return str(value).strip().lower()
        price_data = item.get("price_data") or item.get("priceData")
        if isinstance(price_data, dict):
            for key in ("currency", "currency_code", "currencyCode"):
                value = price_data.get(key)
                if value:
                    return str(value).strip().lower()
    return LZT_PRICE_CURRENCY

def lzt_price_breakdown(item, markup_percent):
    raw_price = item.get("price_with_fee") or item.get("priceWithSellerFee") or item.get("price") or 0
    try:
        market_price = float(raw_price)
    except (TypeError, ValueError):
        market_price = 0.0
    currency = lzt_price_currency(item)
    inr_base = market_price * lzt_currency_to_inr_rate(currency)
    try:
        markup_percent = int(float(markup_percent))
    except (TypeError, ValueError):
        markup_percent = 20
    markup_amount = max(0, int(round(inr_base * (markup_percent / 100))))
    base_price = max(0, int(round(inr_base)))
    final_price = max(1, base_price + markup_amount)
    return {
        "market_price": market_price,
        "currency": currency.upper(),
        "base_inr": base_price,
        "markup_percent": markup_percent,
        "markup_inr": markup_amount,
        "final_inr": final_price,
    }

def lzt_final_inr_price(item, markup_percent):
    return lzt_price_breakdown(item, markup_percent)["final_inr"]

def get_lzt_markup(country_name):
    candidates = [country_name]
    if country_name in COUNTRY_CODES:
        iso = COUNTRY_CODES[country_name][0]
        candidates.extend([iso, iso.upper(), get_country_button_code(country_name)])
    row = None
    for candidate in dict.fromkeys(candidates):
        row = cur.execute("SELECT markup_percent FROM lzt_settings WHERE LOWER(country)=LOWER(?)", (candidate,)).fetchone()
        if row:
            break
    if not row:
        row = cur.execute("SELECT value FROM settings WHERE key='lzt_global_markup'").fetchone()
    try:
        return int(float(row[0])) if row else 20
    except (TypeError, ValueError):
        return 20

def clear_lzt_cache():
    cached_lzt_stock.clear()
    cached_lzt_stock_at.clear()
    cached_lzt_stock_responses.clear()
    cached_lzt_stock_response_at.clear()

def clean_lzt_params(params):
    if not params:
        return None
    clean_params = {}
    for key, value in params.items():
        if key is None or value is None:
            continue
        if isinstance(value, (list, tuple)):
            clean_list = [str(item) for item in value if item is not None]
            if clean_list:
                clean_params[str(key)] = clean_list
        else:
            clean_params[str(key)] = str(value)
    return clean_params or None

def parse_lzt_retry_after(headers):
    if not headers:
        return None
    raw_value = None
    try:
        raw_value = headers.get("Retry-After")
    except Exception:
        raw_value = None
    if not raw_value:
        return None
    try:
        return max(0.0, float(raw_value))
    except (TypeError, ValueError):
        pass
    try:
        retry_at = datetime.strptime(str(raw_value), "%a, %d %b %Y %H:%M:%S GMT").replace(tzinfo=timezone.utc)
        return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
    except Exception:
        return None

def parse_lzt_retry_after_body(text):
    if not text:
        return None
    text = str(text)
    minute_match = re.search(r"(\d+)\s*minute", text, re.IGNORECASE)
    if minute_match:
        return float(minute_match.group(1)) * 60
    second_match = re.search(r"(\d+)\s*second", text, re.IGNORECASE)
    if second_match:
        return float(second_match.group(1))
    return None

async def wait_lzt_rate_limit():
    """Throttle all Server 1 requests so one VPS/IP never exceeds API limits."""
    global _lzt_last_request_at
    async with _lzt_rate_lock:
        now = time.monotonic()
        blocked_wait = max(0.0, _lzt_blocked_until - now)
        spacing_wait = max(0.0, LZT_MIN_REQUEST_INTERVAL - (now - _lzt_last_request_at))
        wait_for = max(blocked_wait, spacing_wait)
        if wait_for > 0:
            await asyncio.sleep(wait_for)
        _lzt_last_request_at = time.monotonic()

async def apply_lzt_rate_limit_cooldown(retry_after=None):
    global _lzt_blocked_until
    wait_for = max(float(retry_after or 0), LZT_RATE_LIMIT_COOLDOWN)
    _lzt_blocked_until = max(_lzt_blocked_until, time.monotonic() + wait_for)
    logger.warning("Server 1 API rate limited; pausing Server 1 requests for %.1fs", wait_for)
    return wait_for

async def get_lzt_session():
    global _lzt_session
    current_loop = asyncio.get_running_loop()
    session_loop = getattr(_lzt_session, "_loop", None) if _lzt_session is not None else None
    if _lzt_session is None or _lzt_session.closed or session_loop is not current_loop:
        if _lzt_session is not None and not _lzt_session.closed:
            await close_lzt_session()
        connector_kwargs = {
            "limit": 5,
            "ttl_dns_cache": 300,
            "keepalive_timeout": 30,
            "enable_cleanup_closed": True,
        }
        if LZT_FORCE_IPV4:
            connector_kwargs["family"] = socket.AF_INET
        connector = aiohttp.TCPConnector(**connector_kwargs)
        _lzt_session = aiohttp.ClientSession(connector=connector, trust_env=True)
    return _lzt_session

async def close_lzt_session():
    global _lzt_session
    if _lzt_session is not None and not _lzt_session.closed:
        await _lzt_session.close()
    _lzt_session = None

async def lzt_request(method, endpoint, params=None, data=None, return_error=False, timeout_total=None, max_retries=None, notify_errors=True):
    global _lzt_missing_logged
    token_resolved = resolve_lzt_token()
    if not token_resolved:
        if not _lzt_missing_logged:
            _lzt_missing_logged = True
            logger.error("Server 1 API request blocked: token is missing for %s %s", method, endpoint)
            try:
                await send_admin_error("Server 1 token missing", f"Server 1 cannot submit {method} {endpoint} because no token is configured.")
            except Exception:
                pass
        return None
    token = token_resolved.replace("Bearer ", "").strip()
    method = str(method or "GET").upper()
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "TgsellBot/1.0 (+https://t.me)"
    }
    if not endpoint.startswith("/"):
        endpoint = "/" + endpoint
    url = f"{LZT_BASE_URL}{endpoint}"

    params = clean_lzt_params(params)

    is_stock_request = method == 'GET' and endpoint == '/telegram'
    cooldown_remaining = max(0.0, _lzt_blocked_until - time.monotonic())
    if cooldown_remaining > 0:
        if return_error:
            return {"error": "rate limited", "http_status": 429, "retry_after": cooldown_remaining}
        return None
    timeout_total = timeout_total if timeout_total is not None else (LZT_STOCK_TIMEOUT if is_stock_request else LZT_REQUEST_TIMEOUT)
    max_retries = max(1, int(max_retries if max_retries is not None else (LZT_STOCK_RETRIES if is_stock_request else LZT_MAX_RETRIES)))
    timeout = aiohttp.ClientTimeout(total=float(timeout_total), connect=min(2.0, float(timeout_total)), sock_connect=min(2.0, float(timeout_total)), sock_read=float(timeout_total))
    last_detail = ""
    masked_url = lzt_masked_url(endpoint, params)
    if LZT_REQUEST_DEBUG:
        logger.info("Server 1 API submit: %s %s via aiohttp timeout=%ss retries=%s", method, masked_url, timeout_total, max_retries)

    try:
        session = await get_lzt_session()
        for attempt in range(1, max_retries + 1):
            try:
                request_kwargs = {"headers": headers, "params": params, "timeout": timeout}
                if LZT_PROXY:
                    request_kwargs["proxy"] = LZT_PROXY
                if method == 'POST':
                    request_kwargs["json"] = data
                    request_ctx = session.post(url, **request_kwargs)
                elif method == 'GET':
                    request_ctx = session.get(url, **request_kwargs)
                else:
                    return None

                await wait_lzt_rate_limit()
                async with request_ctx as r:
                    try:
                        text = await r.text()
                    except (aiohttp.ClientPayloadError, asyncio.TimeoutError) as ex:
                        last_detail = f"{type(ex).__name__}: {ex!r}"
                        if attempt < max_retries:
                            await asyncio.sleep(0.15 * attempt)
                            continue
                        break
                    if r.status >= 500 and attempt < max_retries:
                        await asyncio.sleep(0.25 * attempt)
                        continue
                    if r.status == 429:
                        retry_after = parse_lzt_retry_after(r.headers) or parse_lzt_retry_after_body(text)
                        wait_for = await apply_lzt_rate_limit_cooldown(retry_after)
                        if LZT_REQUEST_DEBUG:
                            logger.warning("Server 1 API HTTP 429: %s %s retry_after=%s body=%s", method, masked_url, wait_for, text[:500])
                        # Do not hold a user request open for the whole Server 1 cooldown.
                        # The global limiter will pause later Server 1 calls; this call returns promptly.
                        if return_error:
                            try:
                                err = await r.json(content_type=None)
                            except Exception:
                                err = {"error": text or "rate limited"}
                            if not isinstance(err, dict):
                                err = {"error": str(err)}
                            err["http_status"] = r.status
                            err["retry_after"] = wait_for
                            return err
                        return None
                    if r.status >= 400:
                        if LZT_REQUEST_DEBUG:
                            logger.warning("Server 1 API HTTP error: %s %s status=%s body=%s", method, masked_url, r.status, text[:500])
                        if notify_errors:
                            await send_admin_error(f"Server 1 API HTTP {r.status} {method} {endpoint}", text[:2000])
                        if return_error:
                            try:
                                err = await r.json(content_type=None)
                            except Exception:
                                err = {"error": text}
                            if not isinstance(err, dict):
                                err = {"error": str(err)}
                            err["http_status"] = r.status
                            return err
                        return None
                    try:
                        parsed = await r.json(content_type=None)
                        if LZT_REQUEST_DEBUG:
                            logger.info("Server 1 API success: %s %s status=%s %s", method, masked_url, r.status, lzt_response_summary(parsed))
                        return parsed
                    except Exception as ex:
                        last_detail = f"{type(ex).__name__}: {ex!r}"
                        if notify_errors:
                            await send_admin_error(f"Server 1 API {method} {endpoint} JSON Parse Fail", f"{last_detail}\n\n{text[:2000]}")
                        return None
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                last_detail = f"{type(e).__name__}: {e!r}"
                if isinstance(e, (aiohttp.ClientConnectorError, aiohttp.ServerDisconnectedError, aiohttp.ClientOSError)):
                    await close_lzt_session()
                    session = await get_lzt_session()
                if attempt < max_retries:
                    await asyncio.sleep(0.15 * attempt)
                    continue
        detail = last_detail or f"Timeout after {timeout_total}s"
        if LZT_HTTP_FALLBACK:
            try:
                if LZT_REQUEST_DEBUG:
                    logger.info("Server 1 API fallback submit: %s %s via urllib timeout=%ss", method, masked_url, timeout_total)
                fallback_res = await lzt_fallback_request(method, url, headers, params=params, data=data, timeout_total=timeout_total, return_error=return_error)
                if isinstance(fallback_res, dict) and fallback_res.get("http_status") == 429:
                    await apply_lzt_rate_limit_cooldown(fallback_res.get("retry_after"))
                if LZT_REQUEST_DEBUG:
                    logger.info("Server 1 API fallback success: %s %s %s", method, masked_url, lzt_response_summary(fallback_res))
                return fallback_res
            except Exception as fallback_ex:
                detail = f"{detail} | fallback {type(fallback_ex).__name__}: {fallback_ex!r}"
        if LZT_REQUEST_DEBUG:
            logger.warning("Server 1 API failed: %s %s %s", method, masked_url, detail)
        if notify_errors:
            await send_admin_error(f"Server 1 API Client/Timeout Error: {method} {endpoint}", detail)
        if return_error:
            return {"error": detail, "exception": detail.split(':', 1)[0]}
        return None
    except Exception as e:
        detail = f"{type(e).__name__}: {e!r}"
        if LZT_HTTP_FALLBACK:
            try:
                if LZT_REQUEST_DEBUG:
                    logger.info("Server 1 API fallback submit after general fail: %s %s via urllib timeout=%ss", method, masked_url, timeout_total)
                fallback_res = await lzt_fallback_request(method, url, headers, params=params, data=data, timeout_total=timeout_total, return_error=return_error)
                if isinstance(fallback_res, dict) and fallback_res.get("http_status") == 429:
                    await apply_lzt_rate_limit_cooldown(fallback_res.get("retry_after"))
                if LZT_REQUEST_DEBUG:
                    logger.info("Server 1 API fallback success: %s %s %s", method, masked_url, lzt_response_summary(fallback_res))
                return fallback_res
            except Exception as fallback_ex:
                detail = f"{detail} | fallback {type(fallback_ex).__name__}: {fallback_ex!r}"
        if LZT_REQUEST_DEBUG:
            logger.warning("Server 1 API failed: %s %s %s", method, masked_url, detail)
        if notify_errors:
            await send_admin_error(f"Server 1 API Request General Fail: {method} {endpoint}", detail)
        if return_error:
            return {"error": detail, "exception": type(e).__name__}
        return None

def lzt_stock_request_key(params):
    clean = clean_lzt_params(params) or {}
    items = []
    for key, value in sorted(clean.items()):
        if isinstance(value, list):
            items.append((key, tuple(value)))
        else:
            items.append((key, value))
    return tuple(items)

def lzt_is_rate_limited_response(res):
    return isinstance(res, dict) and int(res.get("http_status") or 0) == 429

def lzt_retry_after_text(res):
    if not lzt_is_rate_limited_response(res):
        return "a few minutes"
    retry_after = res.get("retry_after")
    try:
        seconds = max(0, int(float(retry_after)))
    except (TypeError, ValueError):
        seconds = 0
    if seconds <= 0:
        return "a few minutes"
    minutes = max(1, (seconds + 59) // 60)
    return f"about {minutes} minute{'s' if minutes != 1 else ''}"

def lzt_rate_limited_message(res=None):
    return (
        f"{P_WARN} <b>Stock refresh temporarily limited.</b>\n\n"
        f"Showing cached values. Try again in {lzt_retry_after_text(res)}.\n\n"
        f"The bot paused refreshes to protect this VPS IP from being blocked."
    )

async def fetch_lzt_stock_response(params, timeout_total=None, max_retries=None):
    key = lzt_stock_request_key(params)
    now = time.monotonic()
    cached = cached_lzt_stock_responses.get(key)
    cached_at = cached_lzt_stock_response_at.get(key, 0.0)
    if cached is not None and now - cached_at <= STOCK_CACHE_TTL:
        return cached

    existing_task = active_lzt_stock_requests.get(key)
    if existing_task and not existing_task.done():
        return await existing_task

    async def _fetch():
        res = await lzt_request(
            'GET',
            '/telegram',
            params=params,
            timeout_total=timeout_total or LZT_STOCK_TIMEOUT,
            max_retries=max_retries if max_retries is not None else LZT_STOCK_RETRIES,
            notify_errors=False,
            return_error=True
        )
        if isinstance(res, dict) and 'items' in res:
            cached_lzt_stock_responses[key] = res
            cached_lzt_stock_response_at[key] = time.monotonic()
        elif lzt_is_rate_limited_response(res) and cached is not None:
            return cached
        return res

    task = asyncio.create_task(_fetch())
    active_lzt_stock_requests[key] = task
    try:
        return await task
    finally:
        if active_lzt_stock_requests.get(key) is task:
            active_lzt_stock_requests.pop(key, None)

def as_boolish(value):
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, (int, float)):
        return value not in (0, -1)
    return str(value).strip().lower() in ("1", "true", "yes", "y", "on")

def lzt_item_has_spam(item):
    if not isinstance(item, dict): return False
    v = item.get("telegram_spam_block", item.get("spam", -1))
    return str(v) not in ("-1","0","False","false","None","")

def lzt_item_has_premium(item):
    return as_boolish(item.get("telegram_premium", item.get("premium"))) if isinstance(item, dict) else False

def lzt_item_has_mail(item):
    if not isinstance(item, dict): return False
    return as_boolish(item.get("login_mail", item.get("email", item.get("has_email", item.get("telegram_email")))))

def lzt_item_has_geoblock(item):
    if not isinstance(item, dict): return False
    return as_boolish(item.get("telegram_geo_block", item.get("geo_block", item.get("geoblock"))))

def lzt_item_matches_filters(item, flt):
    spam_pref = flt.get("spam", "any")
    if spam_pref != "any":
        spam_value = item.get("telegram_spam_block", item.get("spam", -1))
        has_spam = str(spam_value) not in ("-1", "0", "False", "false", "None", "")
        if spam_pref == "no" and has_spam:
            return False
        if spam_pref == "yes" and not has_spam:
            return False

    premium_pref = flt.get("premium", "any")
    if premium_pref != "any":
        has_premium = as_boolish(item.get("telegram_premium", item.get("premium")))
        if premium_pref == "yes" and not has_premium:
            return False
        if premium_pref == "no" and has_premium:
            return False

    geo_pref = flt.get("geoblock", "any")
    if geo_pref != "any":
        geo_value = item.get("telegram_geo_block", item.get("geo_block", item.get("geoblock")))
        has_geo = as_boolish(geo_value)
        if geo_pref == "no" and has_geo:
            return False
        if geo_pref == "yes" and not has_geo:
            return False

    mail_pref = flt.get("login_mail", "any")
    if mail_pref != "any":
        mail_value = item.get("login_mail", item.get("email", item.get("has_email", item.get("telegram_email"))))
        has_mail = as_boolish(mail_value)
        if mail_pref == "yes" and not has_mail:
            return False
        if mail_pref == "no" and has_mail:
            return False

    return True

def filter_lzt_items(items, flt):
    return [item for item in items if lzt_item_matches_filters(item, flt)]

def filter_lzt_eligible(items, daybreak="any"):
    out = []
    for it in items:
        ok, _ = lzt_item_is_eligible(it, daybreak)
        if ok: out.append(it)
    return out

def get_user_filters(uid):
    default = {"spam": "no", "geoblock": "no", "offline": "any", "login_mail": "any", "premium": "any", "sort": "az", "item_sort": "price_low"}
    if uid not in user_filters:
        load_user_preferences(uid)
    if uid not in user_filters:
        user_filters[uid] = default.copy()
    else:
        for key, value in default.items():
            user_filters[uid].setdefault(key, value)
    return user_filters[uid]

def get_filter_key(flt):
    return "_".join(str(flt.get(k, "any")) for k in ("spam", "geoblock", "offline", "login_mail", "premium"))

def _safe_daybreak(v):
    return _normalize_daybreak(v)

async def cache_lzt_stock_loop():
    global cached_lzt_stock
    sem = asyncio.Semaphore(max(1, LZT_CACHE_CONCURRENCY))

    async def fetch_and_cache(country_name, fkey):
        async with sem:
            try:
                parts = fkey.split("_")
                spam, geoblock, offline, login_mail, premium = parts[0], parts[1], parts[2], parts[3], parts[4]
                data = await fetch_lzt_country_data_with_filters(country_name, spam, geoblock, offline, login_mail, premium)

                if fkey not in cached_lzt_stock:
                    cached_lzt_stock[fkey] = {}

                # Keep older cached values when Server 1 is rate-limited or unavailable.
                # Overwriting with zero/empty data during cooldown makes stock disappear.
                if data is not None:
                    cached_lzt_stock[fkey][country_name] = (data[1], data[2])
                    cached_lzt_stock_at.setdefault(fkey, {})[country_name] = time.monotonic()
                elif _lzt_blocked_until > time.monotonic():
                    active_lzt_cache_targets.add(country_name)
            except Exception:
                if fkey not in cached_lzt_stock:
                    cached_lzt_stock[fkey] = {}

    while True:
        try:
            keys_to_update = list(active_filter_keys)
            country_batch_size = max(1, LZT_CACHE_BATCH_SIZE // max(1, len(keys_to_update)))
            countries_to_update = list(active_lzt_cache_targets)[:country_batch_size]
            if not countries_to_update:
                await asyncio.sleep(max(5, LZT_CACHE_IDLE_SECONDS))
                continue

            for country in countries_to_update:
                active_lzt_cache_targets.discard(country)

            tasks = []
            for fkey in keys_to_update:
                for country in countries_to_update:
                    tasks.append(fetch_and_cache(country, fkey))
            await asyncio.gather(*tasks)
        except Exception as e:
            logger.error(f"Background Server 1 cache index failed: {e}")
        await asyncio.sleep(max(5, LZT_CACHE_IDLE_SECONDS))

def lzt_market_price(item):
    if not isinstance(item, dict):
        return None
    raw_price = item.get("price_with_fee") or item.get("priceWithSellerFee") or item.get("price")
    try:
        price = float(raw_price)
    except (TypeError, ValueError):
        return None
    return price if price > 0 else None

def lzt_item_requires_password(item):
    if not isinstance(item, dict):
        return False
    password_keys = (
        "password", "login_password", "telegram_password", "telegram_login_password",
        "has_password", "hasPassword", "twofa", "two_fa", "2fa"
    )
    for key in password_keys:
        value = item.get(key)
        if value in (None, "", 0, "0", False, "None", "none", "no", "NO"):
            continue
        return True
    return False

def lzt_item_country_name(item, fallback=None):
    if isinstance(item, dict):
        for key in ("country", "telegram_country", "country_name", "countryName"):
            value = item.get(key)
            if value:
                value = str(value).strip()
                for name, (iso, _flag) in COUNTRY_CODES.items():
                    if value.lower() in (name.lower(), iso.lower()):
                        return name
                matches = find_country_matches(value)
                if matches:
                    return matches[0]
        phone = item.get("phone") or item.get("telegram_phone") or item.get("login")
        if phone:
            return get_country_info(str(phone))[0]
    return fallback or "Unknown"

def lzt_error_text(res):
    if not isinstance(res, dict):
        return str(res or "")
    parts = []
    for key in ("error", "errors", "error_description", "message", "detail"):
        value = res.get(key)
        if value:
            parts.append(str(value))
    return " | ".join(parts)

def lzt_purchase_has_error(res):
    if not res:
        return True
    if not isinstance(res, dict):
        return False
    for key in ("error", "errors", "error_description"):
        value = res.get(key)
        if value:
            return True
    return False

def lzt_purchase_item_id(res, fallback_item_id):
    if isinstance(res, dict):
        item = res.get("item") or res.get("account") or res.get("telegram")
        if isinstance(item, dict):
            return str(item.get("item_id") or item.get("id") or fallback_item_id)
        for key in ("item_id", "id"):
            if res.get(key):
                return str(res.get(key))
    return str(fallback_item_id)

def lzt_updated_market_price_from_error(res):
    text = lzt_error_text(res)
    match = re.search(r"costs now\s+([0-9]+(?:\.[0-9]+)?)", text, re.IGNORECASE)
    if match:
        try:
            return float(match.group(1))
        except (TypeError, ValueError):
            return None
    return None

def lzt_should_retry_purchase(res):
    text = lzt_error_text(res).lower()
    return "retry_request" in text or "retry request" in text

async def lzt_fast_buy_item(item_id, market_price):
    current_price = market_price
    last_res = None
    for attempt in range(1, max(1, LZT_FAST_BUY_RETRIES) + 1):
        body = {"price": current_price} if current_price is not None else None
        last_res = await lzt_request('POST', f"/{item_id}/fast-buy", params=lzt_currency_params(), data=body, return_error=True)
        if last_res and not lzt_purchase_has_error(last_res):
            return last_res

        updated_price = lzt_updated_market_price_from_error(last_res)
        if updated_price and updated_price > 0:
            current_price = updated_price
            await asyncio.sleep(0.5)
            continue

        if not lzt_should_retry_purchase(last_res):
            return last_res
        await asyncio.sleep(min(3, 0.5 + (attempt * 0.1)))
    return last_res

def normalize_lzt_phone(raw_phone, fallback_item_id):
    phone = str(raw_phone or "").strip()
    if not phone or phone.startswith("LZT_"):
        return f"Hidden-{fallback_item_id}"
    compact = phone.replace(" ", "")
    return f"+{compact.lstrip('+')}" if compact.lstrip("+").isdigit() else phone

async def try_lzt_reset_authorizations(item_id):
    try:
        res = await lzt_request('POST', f"/{item_id}/telegram-reset-authorizations")
        if isinstance(res, dict) and res.get('errors'):
            logger.info("Server 1 authorization reset skipped for item %s: %s", item_id, res.get('errors'))
            return False
        return bool(res)
    except Exception as ex:
        logger.info("Server 1 authorization reset failed for item %s: %s", item_id, ex)
        return False

async def get_verified_lzt_otp(item_id, attempts=3, delay=1.5):
    """Fetch Server 1 OTP more than once and always return a found code.

    A code seen twice is marked verified. If Server 1 only returns it once
    before a transient error/rate-limit, the bot still returns that latest code
    instead of hiding it from the buyer.
    """
    seen = []
    last_response = None
    for _ in range(max(1, attempts)):
        res = await lzt_request('GET', f"/{item_id}/telegram-login-code")
        last_response = res
        code = extract_lzt_otp(res)
        if code:
            seen.append(code)
            if seen.count(code) >= 2 or attempts == 1:
                return code, True, res
        await asyncio.sleep(delay)
    return (seen[-1], False, last_response) if seen else (None, False, last_response)

def country_slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")

def find_country_by_slug(slug):
    normalized = slug.strip().lower().replace("_", "-")
    for name in COUNTRY_CODES:
        if country_slug(name) == normalized:
            return name
    matches = find_country_matches(normalized.replace("-", " "))
    return matches[0] if matches else None

def get_country_button_code(name):
    special = {"India": "IND"}
    if name in special:
        return special[name]
    return COUNTRY_CODES.get(name, ("", ""))[0] or name[:3].upper()

def country_button_label(name, price_text=None, include_phone=True):
    iso_code, flag = COUNTRY_CODES.get(name, ("", "🌍"))
    short_name = get_country_button_code(name)
    calling = CALLING_CODES.get(name, "")
    parts = [flag, short_name]
    if include_phone and calling:
        parts.append(f"+{calling}")
    label = " ".join(parts)
    if price_text is not None:
        label = f"{label} | {price_text}"
    return label

def find_country_matches(query):
    q = query.strip().lower().replace("+", "")
    if not q:
        return []
    exact, partial = [], []
    for name, (iso, flag) in COUNTRY_CODES.items():
        calling = CALLING_CODES.get(name, "")
        tokens = {name.lower(), iso.lower(), calling.lower()}
        if q in tokens or (q.isdigit() and calling.startswith(q)):
            exact.append(name)
        elif q in name.lower() or iso.lower().startswith(q) or (q.isdigit() and q in calling):
            partial.append(name)
    return sorted(dict.fromkeys(exact + partial))

def resolve_lzt_user_refresh(uid, key):
    now = time.monotonic(); ck = (uid, key)
    last = user_refresh_cooldown.get(ck, 0.0)
    rem = USER_REFRESH_COOLDOWN - (now - last)
    if rem > 0: return rem
    user_refresh_cooldown[ck] = now
    return 0.0


# ============================================================
# CROSS-MODULE IMPORTS (kept at bottom so circular references between
# modules resolve safely — every definition above already exists).
# ============================================================
# tg_sell.py Server 1 logic (same functions) + small adapters
# ============================================================

def lzt_currency_params(extra=None):
    params = dict(extra or {})
    params.setdefault("currency", LZT_PRICE_CURRENCY)
    return params

def lzt_candidate_timestamp(container):
    if not isinstance(container, dict):
        return 0
    for key in ("date", "time", "created_at", "createdDate", "timestamp"):
        value = container.get(key)
        try:
            return int(float(value))
        except (TypeError, ValueError):
            continue
    return 0

def collect_lzt_otp_candidates(value, parent_key="", candidates=None, depth=0):
    """Collect OTP candidates from Server 1 response without matching phones/dates.

    Server 1 can return codes as top-level fields, nested data/result dictionaries, or
    as a `codes` list like: {"codes": [{"code": "48492", "date": ...}]}.
    This walker only scans trusted OTP/message fields, so large item payloads do
    not accidentally turn phone numbers, Telegram IDs, or dates into OTPs.
    """
    if candidates is None:
        candidates = []
    if value is None or depth > 8:
        return candidates

    trusted_keys = {"code", "otp", "login_code", "telegram_login_code", "telegramLoginCode"}
    text_keys = {"message", "text", "sms", "telegram_message"}
    container_keys = {"data", "item", "telegram", "response", "result", "codes"}
    key_name = str(parent_key or "")

    if isinstance(value, dict):
        ts = lzt_candidate_timestamp(value)
        for key, nested in value.items():
            key_str = str(key)
            if key_str in trusted_keys or key_str in text_keys:
                before = len(candidates)
                collect_lzt_otp_candidates(nested, key_str, candidates, depth + 1)
                if ts:
                    for pos in range(before, len(candidates)):
                        code_ts, priority, code = candidates[pos]
                        if code_ts == 0:
                            candidates[pos] = (ts, priority, code)
            elif key_str in container_keys:
                collect_lzt_otp_candidates(nested, key_str, candidates, depth + 1)
        return candidates

    if isinstance(value, (list, tuple)):
        if key_name in container_keys or key_name in trusted_keys or key_name in text_keys:
            for index, item in enumerate(value):
                before = len(candidates)
                collect_lzt_otp_candidates(item, key_name, candidates, depth + 1)
                # Preserve API order as a weak freshness signal if no date exists.
                for pos in range(before, len(candidates)):
                    ts, priority, code = candidates[pos]
                    if ts == 0:
                        candidates[pos] = (index + 1, priority, code)
        return candidates

    if key_name not in trusted_keys and key_name not in text_keys and key_name != "codes":
        return candidates

    text_val = str(value)
    if "login detected" in text_val.lower():
        return candidates
    match = re.search(OTP_REGEX, text_val)
    if match:
        priority = 100 if key_name in trusted_keys else 50
        candidates.append((0, priority, match.group(0)))
    return candidates

def extract_lzt_otp(res):
    candidates = collect_lzt_otp_candidates(res)
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return candidates[0][2]

def lzt_masked_url(endpoint, params=None):
    query = urllib.parse.urlencode(params or {}, doseq=True)
    return f"{endpoint}?{query}" if query else endpoint

def lzt_response_summary(res):
    if not isinstance(res, dict):
        return type(res).__name__
    parts = []
    if "items" in res and isinstance(res.get("items"), list):
        parts.append(f"items={len(res.get('items') or [])}")
    for key in ("totalItems", "total", "count", "item_id", "id", "http_status"):
        if key in res:
            parts.append(f"{key}={res.get(key)}")
    if not parts and "item" in res:
        parts.append("item=yes")
    if not parts and any(k in res for k in ("error", "errors", "message")):
        parts.append("error=yes")
    return ", ".join(parts) if parts else "ok"

def lzt_sync_request(method, url, headers, params=None, data=None, timeout_total=None, return_error=False, proxy=None):
    method = str(method or "GET").upper()
    timeout_total = float(timeout_total or LZT_REQUEST_TIMEOUT)
    request_url = url
    if params:
        request_url = f"{url}?{urllib.parse.urlencode(params, doseq=True)}"
    body = None
    if method != "GET" and data is not None:
        body = json.dumps(data).encode("utf-8")
    req = urllib.request.Request(request_url, data=body, headers=headers, method=method)
    opener = None
    if proxy:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    try:
        open_call = opener.open if opener else urllib.request.urlopen
        with open_call(req, timeout=timeout_total) as response:
            text = response.read().decode("utf-8", errors="replace")
            return json.loads(text) if text else {}
    except urllib.error.HTTPError as ex:
        text = ex.read().decode("utf-8", errors="replace")
        if return_error:
            try:
                err = json.loads(text) if text else {}
            except Exception:
                err = {"error": text}
            if not isinstance(err, dict):
                err = {"error": str(err)}
            err["http_status"] = ex.code
            if ex.code == 429:
                err["retry_after"] = parse_lzt_retry_after(ex.headers) or parse_lzt_retry_after_body(text) or LZT_RATE_LIMIT_COOLDOWN
            return err
        raise

async def lzt_fallback_request(method, url, headers, params=None, data=None, timeout_total=None, return_error=False):
    await wait_lzt_rate_limit()
    try:
        return await asyncio.to_thread(
            lzt_sync_request, method, url, headers, params, data, timeout_total, return_error, LZT_PROXY or None
        )
    except urllib.error.HTTPError as ex:
        if ex.code == 429:
            wait_for = await apply_lzt_rate_limit_cooldown(parse_lzt_retry_after(ex.headers))
            if return_error:
                return {"error": "rate limited", "http_status": 429, "retry_after": wait_for}
            return None
        raise

async def fetch_lzt_country_data_with_filters(country_name, spam, geoblock, offline, login_mail, premium):
    iso_code = COUNTRY_CODES.get(country_name, ("US", "🇺🇸"))[0]
    params = {
        "country[]": iso_code,
        "spam": spam if spam != "any" else None,
        "nsb": 1,
        "pmin": 0.01,
        "pmax": 1000,
        "page": 1,
        "per_page": 40,
        "password": "no",
        "currency": LZT_PRICE_CURRENCY
    }
    if offline != "any":
        params["daybreak"] = int(offline)
    if premium != "any":
        params["premium"] = premium

    res = await fetch_lzt_stock_response(params, timeout_total=LZT_STOCK_TIMEOUT, max_retries=LZT_STOCK_RETRIES)
    if lzt_is_rate_limited_response(res):
        return None
    if isinstance(res, dict) and 'items' in res and not res.get('items') and iso_code:
        params["country[]"] = country_name
        res = await fetch_lzt_stock_response(params, timeout_total=LZT_STOCK_TIMEOUT, max_retries=1)
        if lzt_is_rate_limited_response(res):
            return None

    if not res or 'items' not in res:
        return None
    if len(res.get('items') or []) == 0:
        return (country_name, 0, 0.0)

    flt = {"spam": spam, "geoblock": geoblock, "offline": offline, "login_mail": login_mail, "premium": premium}
    filtered_items = filter_lzt_items(res['items'], flt)
    if not filtered_items:
        return (country_name, 0, 0.0)
    count = res.get('totalItems', len(filtered_items)) if len(filtered_items) == len(res['items']) else len(filtered_items)
    parsed_items = sorted(filtered_items, key=lambda x: float(x.get('price') or x.get('priceWithSellerFee') or x.get('price_with_fee') or 99999))
    item0 = parsed_items[0]

    markup = get_lzt_markup(country_name)
    final_price = lzt_final_inr_price(item0, markup)
    return (country_name, count, final_price)

logger = _logging.getLogger("villagee.server1")
_off = ("0", "false", "no", "off")
LZT_HTTP_FALLBACK = os.getenv("LZT_HTTP_FALLBACK", "1").strip().lower() not in _off
LZT_REQUEST_DEBUG = os.getenv("LZT_REQUEST_DEBUG", "1").strip().lower() not in _off
P_WARN = "⚠️"

def get_usdt_rate():
    return float(_db_get_rate())

def get_rate(key, default):
    try: return float(get_setting(key, default) or default)
    except (TypeError, ValueError): return default

async def send_admin_error(msg, trace=""):
    logger.error("%s | %s", msg, str(trace)[:500])
def user_refresh_wait(uid, key):
    now = time.monotonic()
    cooldown_key = (uid, key)
    last = user_refresh_cooldown.get(cooldown_key, 0.0)
    remaining = USER_REFRESH_COOLDOWN - (now - last)
    if remaining > 0:
        return remaining
    user_refresh_cooldown[cooldown_key] = now
    return 0.0

def load_user_preferences(uid):
    try:
        raw = get_setting(f"lzt_pref_{uid}", "")
        if raw: user_filters[uid] = _json.loads(raw)
    except Exception as e:
        logger.warning("load prefs: %s", e)

def save_user_preferences(uid):
    try: set_setting(f"lzt_pref_{uid}", _json.dumps(user_filters.get(uid, {})))
    except Exception as e: logger.warning("save prefs: %s", e)

# ============================================================
from config import (
    DAYBREAK_OPTIONS, DEFAULT_DAYBREAK, LAST_EDIT_MIN_AGE_SECONDS,
    daybreak_label, daybreak_seconds, normalize_daybreak,
    LAST_EDIT_FIELD_CANDIDATES, LZT_BASE_URL, LZT_CACHE_BATCH_SIZE, LZT_CACHE_CONCURRENCY,
    LZT_CACHE_IDLE_SECONDS, LZT_FAST_BUY_RETRIES, LZT_FORCE_IPV4, LZT_MAX_RETRIES,
    LZT_MIN_REQUEST_INTERVAL, LZT_PRICE_CURRENCY, LZT_PROXY, LZT_RATE_LIMIT_COOLDOWN,
    LZT_REQUEST_TIMEOUT, LZT_RESET_AUTH_RETRIES, LZT_RESET_AUTH_WAIT, LZT_STOCK_RETRIES,
    LZT_STOCK_TIMEOUT, LZT_TOKEN, OTP_REGEX, STOCK_CACHE_TTL, USER_REFRESH_COOLDOWN, log
)
from context import cur, current_ctx
from countries import get_country_info
from database import get_rate as _db_get_rate, get_setting, set_setting
from emojis import emo
from state import (
    active_filter_keys, active_lzt_cache_targets, active_lzt_stock_requests,
    cached_lzt_stock, cached_lzt_stock_at, cached_lzt_stock_response_at,
    cached_lzt_stock_responses, user_lzt_filters, user_refresh_cooldown
)


# Names used by the tg_sell.py functions
COUNTRY_CODES = {n: (v[0], v[1]) for n, v in LZT_COUNTRY_CATALOG.items()}
CALLING_CODES = {n: v[2] for n, v in LZT_COUNTRY_CATALOG.items()}
user_filters = user_lzt_filters
