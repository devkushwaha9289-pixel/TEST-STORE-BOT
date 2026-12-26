#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
VILLAGEE SMS SHOP v28.6 — api_store.py
APIs SERVICE (mock/demo API store):
  * built-in mock API catalog (one auto category + one plan per API)
  * auto-sync into custom_categories / file_products  (section = 'OSINT APIS')
  * local mock key generation + storage (api_keys table)
  * mock/demo response payload for the public /openapi/<slug> endpoint

All responses are DEMO/MOCK data only — not real records.
"""

import os, re, time, json, random, hashlib, secrets, logging
from datetime import datetime, timedelta

API_SECTION = 'OSINT APIS'          # DB section key (kept stable)
API_SECTION_LABEL = 'APIs SERVICE'   # what users see
DEFAULT_API_PRICE = 49
DEFAULT_API_DAYS = 30

# ============================================================
# MOCK API CATALOG  (auto-fetched: 1 category + 1 plan per API)
# ============================================================
MOCK_APIS = [
    {
        "name": "MOBILE TO PAN", "endpoint": "/mobile2pan", "icon": "📱", "param": "mobile",
        "description": "Mobile number se linked PAN card details (mock/demo data)",
        "fields": ["name", "pan", "father_name", "dob", "gender", "aadhaar_linked", "address"],
        "price": 49, "days": 30,
    },
    {
        "name": "AADHAR TO PAN", "endpoint": "/aadhar2pan", "icon": "🪪", "param": "aadhaar",
        "description": "Aadhaar number se linked PAN details (mock/demo data)",
        "fields": ["name", "pan", "aadhaar", "dob", "gender", "status"],
        "price": 59, "days": 30,
    },
    {
        "name": "PAN TO AADHAR", "endpoint": "/pan2aadhar", "icon": "🔄", "param": "pan",
        "description": "PAN se linked Aadhaar details (mock/demo data)",
        "fields": ["name", "pan", "aadhaar", "dob", "gender", "linked_mobile"],
        "price": 59, "days": 30,
    },
    {
        "name": "MOBILE TO NAME", "endpoint": "/mobile2name", "icon": "👤", "param": "mobile",
        "description": "Mobile number se owner ka naam (mock/demo data)",
        "fields": ["name", "first_name", "father_name", "age", "gender", "city", "state"],
        "price": 39, "days": 30,
    },
    {
        "name": "MOBILE TO ADDRESS", "endpoint": "/mobile2address", "icon": "🏠", "param": "mobile",
        "description": "Mobile number se address details (mock/demo data)",
        "fields": ["name", "address", "city", "state", "pincode", "lat", "lng"],
        "price": 49, "days": 30,
    },
    {
        "name": "MOBILE TO UPI", "endpoint": "/mobile2upi", "icon": "💳", "param": "mobile",
        "description": "Mobile number se linked UPI / bank details (mock/demo data)",
        "fields": ["name", "upi", "bank", "ifsc", "account_number"],
        "price": 39, "days": 30,
    },
    {
        "name": "MOBILE TO EMAIL", "endpoint": "/mobile2email", "icon": "📧", "param": "mobile",
        "description": "Mobile number se linked email (mock/demo data)",
        "fields": ["name", "email", "alt_email"],
        "price": 29, "days": 30,
    },
    {
        "name": "MOBILE TO TRUECALLER", "endpoint": "/mobile2truecaller", "icon": "📞", "param": "mobile",
        "description": "Truecaller style name lookup (mock/demo data)",
        "fields": ["name", "tag", "email", "city", "score", "number_type"],
        "price": 29, "days": 30,
    },
    {
        "name": "PAN TO MOBILE", "endpoint": "/pan2mobile", "icon": "📞", "param": "pan",
        "description": "PAN se linked mobile numbers (mock/demo data)",
        "fields": ["name", "mobile", "alt_mobile", "city", "state"],
        "price": 49, "days": 30,
    },
    {
        "name": "AADHAR TO MOBILE", "endpoint": "/aadhar2mobile", "icon": "📞", "param": "aadhaar",
        "description": "Aadhaar se linked mobile numbers (mock/demo data)",
        "fields": ["name", "mobile", "alt_mobile", "state"],
        "price": 49, "days": 30,
    },
    {
        "name": "AADHAR TO ADDRESS", "endpoint": "/aadhar2address", "icon": "🏠", "param": "aadhaar",
        "description": "Aadhaar se address details (mock/demo data)",
        "fields": ["name", "address", "city", "state", "pincode", "dob"],
        "price": 49, "days": 30,
    },
    {
        "name": "AADHAR TO RATION CARD", "endpoint": "/aadhar2ration", "icon": "🍚", "param": "aadhaar",
        "description": "Aadhaar se ration card details (mock/demo data)",
        "fields": ["name", "ration_no", "ration_type", "address", "state"],
        "price": 49, "days": 30,
    },
    {
        "name": "VOTER ID INFO", "endpoint": "/voterinfo", "icon": "🗳", "param": "voter_id",
        "description": "Voter ID / EPIC details (mock/demo data)",
        "fields": ["name", "epic_no", "father_name", "age", "gender", "address", "state"],
        "price": 39, "days": 30,
    },
    {
        "name": "VEHICLE RC INFO", "endpoint": "/vehiclerc", "icon": "🚗", "param": "vehicle",
        "description": "Vehicle RC / owner details (mock/demo data)",
        "fields": ["owner_name", "vehicle", "vehicle_model", "maker", "fuel", "chassis",
                   "engine", "rc_status", "insurance", "address"],
        "price": 49, "days": 30,
    },
    {
        "name": "VEHICLE CHALLAN", "endpoint": "/vehiclechallan", "icon": "🚨", "param": "vehicle",
        "description": "Vehicle challan details (mock/demo data)",
        "fields": ["vehicle", "owner_name", "challan", "challan_count", "challan_amount", "status"],
        "price": 39, "days": 30,
    },
    {
        "name": "DRIVING LICENCE INFO", "endpoint": "/dlinfo", "icon": "🪪", "param": "dl_no",
        "description": "Driving licence details (mock/demo data)",
        "fields": ["name", "dl_no", "dob", "father_name", "address", "dl_status", "valid_till"],
        "price": 39, "days": 30,
    },
    {
        "name": "IFSC INFO", "endpoint": "/ifscinfo", "icon": "🏦", "param": "ifsc",
        "description": "Bank IFSC / branch details (mock/demo data)",
        "fields": ["ifsc", "bank", "branch", "address", "city", "state", "micr"],
        "price": 19, "days": 30,
    },
    {
        "name": "PINCODE INFO", "endpoint": "/pincodeinfo", "icon": "📮", "param": "pincode",
        "description": "Pincode / post office details (mock/demo data)",
        "fields": ["pincode", "city", "district", "state", "post_office"],
        "price": 19, "days": 30,
    },
    {
        "name": "PAN TO GST", "endpoint": "/pantogst", "icon": "🧾", "param": "pan",
        "description": "PAN se linked GST details (mock/demo data)",
        "fields": ["name", "pan", "gstin", "business_name", "gst_status", "registration_date", "address"],
        "price": 49, "days": 30,
    },
    {
        "name": "GST INFO", "endpoint": "/gstinfo", "icon": "🧾", "param": "gstin",
        "description": "GSTIN / business details (mock/demo data)",
        "fields": ["gstin", "business_name", "owner_name", "gst_status", "address", "state"],
        "price": 39, "days": 30,
    },
    {
        "name": "UAN / PF INFO", "endpoint": "/uaninfo", "icon": "👷", "param": "uan",
        "description": "UAN / PF details (mock/demo data)",
        "fields": ["name", "uan", "member_id", "last_employer", "dob"],
        "price": 39, "days": 30,
    },
    {
        "name": "BANK ACCOUNT VERIFY", "endpoint": "/bankverify", "icon": "✅", "param": "account",
        "description": "Bank account verification (mock/demo data)",
        "fields": ["account_number", "ifsc", "bank", "name", "status"],
        "price": 29, "days": 30,
    },
    {
        "name": "PASSPORT INFO", "endpoint": "/passportinfo", "icon": "🛂", "param": "passport_no",
        "description": "Passport details (mock/demo data)",
        "fields": ["name", "passport_no", "dob", "father_name", "issue_date",
                   "expiry_date", "passport_status", "address"],
        "price": 49, "days": 30,
    },
    {
        "name": "ELECTRICITY BILL INFO", "endpoint": "/electricitybill", "icon": "💡", "param": "consumer_no",
        "description": "Electricity consumer bill details (mock/demo data)",
        "fields": ["name", "consumer_no", "bill_month", "amount", "due_date", "state"],
        "price": 29, "days": 30,
    },
    {
        "name": "EMAIL TO PHONE", "endpoint": "/email2phone", "icon": "📧", "param": "email",
        "description": "Email se linked mobile number (mock/demo data)",
        "fields": ["name", "email", "mobile", "alt_mobile", "city"],
        "price": 29, "days": 30,
    },
    {
        "name": "IP TO LOCATION", "endpoint": "/ip2location", "icon": "🌐", "param": "ip",
        "description": "IP address se location / ISP (mock/demo data)",
        "fields": ["ip", "country", "state", "city", "isp", "lat", "lng"],
        "price": 19, "days": 30,
    },
    {
        "name": "TELEGRAM TO NUMBER", "endpoint": "/tg2number", "icon": "✈️", "param": "tg_id",
        "description": "Telegram ID se linked number (mock/demo data)",
        "fields": ["name", "username", "tg_id", "mobile", "email"],
        "price": 39, "days": 30,
    },
    {
        "name": "VEHICLE OWNER INFO", "endpoint": "/vehicleowner", "icon": "👤", "param": "vehicle",
        "description": "Vehicle number se owner details (mock/demo data)",
        "fields": ["owner_name", "vehicle", "vehicle_model", "owner_city", "state", "rto"],
        "price": 49, "days": 30,
    },
]

# ============================================================
# MOCK DATA GENERATOR (deterministic per endpoint+input)
# ============================================================
_MOCK_FIRST = ["Rahul", "Priya", "Amit", "Neha", "Vikas", "Rohit", "Anjali", "Kiran",
               "Deepak", "Pooja", "Suresh", "Anil", "Ravi", "Meena", "Sanjay", "Kavita"]
_MOCK_LAST = ["Sharma", "Verma", "Gupta", "Patel", "Kumar", "Singh", "Yadav", "Mishra",
              "Jain", "Thakur", "Reddy", "Nair", "Das", "Bose", "Kaur"]
_MOCK_CITIES = ["Mumbai", "Delhi", "Jaipur", "Lucknow", "Patna", "Indore", "Surat",
                "Pune", "Bhopal", "Nagpur", "Kanpur", "Kolkata"]
_MOCK_STATES = ["Maharashtra", "Delhi", "Rajasthan", "Uttar Pradesh", "Bihar",
                "Madhya Pradesh", "Gujarat", "West Bengal"]
_MOCK_BANKS = ["State Bank of India", "HDFC Bank", "ICICI Bank", "Punjab National Bank",
               "Axis Bank", "Bank of Baroda", "Kotak Mahindra Bank"]
_MOCK_IFSC_PREFIX = ["SBIN", "HDFC", "ICIC", "PUNB", "AXIS", "BARB", "KKBK"]
_MOCK_MODELS = ["Maruti Swift", "Hyundai i20", "Tata Nexon", "Mahindra Bolero",
                "Honda City", "Bajaj Pulsar 150", "Hero Splendor Plus", "TVS Apache"]
_MOCK_UPI_HANDLES = ["okhdfcbank", "okicici", "oksbi", "okaxis", "ybl", "paytm"]
_MOCK_TAGS = ["Spam", "Sales", "Delivery", "Bank", "Customer Care", "Personal"]
_MOCK_ALPHA = "ABCDEFGHJKLMNPRSTUVWXYZ"

_SENSITIVE_PARAMS = {"key", "api_key", "apikey", "apiKey", "token", "secret"}


def _mock_rng(seed_text):
    return random.Random(int(hashlib.sha256(str(seed_text).encode("utf-8")).hexdigest()[:16], 16))


def _mock_pan(rng):
    return "".join(rng.choice(_MOCK_ALPHA) for _ in range(5)) + str(rng.randint(1000, 9999)) + rng.choice(_MOCK_ALPHA)


def _mock_value(field, rng, _params=None):
    first = rng.choice(_MOCK_FIRST)
    last = rng.choice(_MOCK_LAST)
    full = f"{first} {last}"
    city = rng.choice(_MOCK_CITIES)
    state = rng.choice(_MOCK_STATES)
    f = field
    if f in ("name", "owner_name"):
        return full.upper()
    if f == "first_name":
        return first
    if f == "father_name":
        return f"{rng.choice(_MOCK_FIRST)} {rng.choice(_MOCK_LAST)}".upper()
    if f == "pan":
        return _mock_pan(rng)
    if f == "aadhaar":
        return f"{rng.randint(2000, 9999)} {rng.randint(2000, 9999)} {rng.randint(1000, 9999)}"
    if f == "aadhaar_linked":
        return rng.choice([True, True, False])
    if f == "dob":
        return f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/{rng.randint(1970, 2003)}"
    if f == "gender":
        return rng.choice(["MALE", "FEMALE"])
    if f == "age":
        return rng.randint(21, 58)
    if f == "address":
        street = rng.choice(["MG Road", "Nehru Nagar", "Gandhi Chowk", "Shivaji Colony",
                             "Railway Road", "Sector 12", "Station Road", "Main Market"])
        return f"H.No. {rng.randint(1, 240)}, {street}, {city}, {state} - {rng.randint(110001, 799999)}"
    if f == "city":
        return city
    if f == "state":
        return state
    if f == "pincode":
        return str(rng.randint(110001, 799999))
    if f == "lat":
        return round(rng.uniform(8.0, 34.0), 4)
    if f == "lng":
        return round(rng.uniform(70.0, 90.0), 4)
    if f in ("mobile", "alt_mobile", "linked_mobile"):
        return f"{rng.choice('6789')}{rng.randint(100000000, 999999999)}"
    if f == "email":
        return f"{first.lower()}{rng.randint(10, 999)}@gmail.com"
    if f == "alt_email":
        return f"{first.lower()}.{rng.randint(1, 99)}@yahoo.in"
    if f == "upi":
        return f"{first.lower()}{rng.randint(10, 999)}@{rng.choice(_MOCK_UPI_HANDLES)}"
    if f == "bank":
        return rng.choice(_MOCK_BANKS)
    if f == "ifsc":
        return f"{rng.choice(_MOCK_IFSC_PREFIX)}0{rng.randint(100000, 999999)}"
    if f in ("account_number", "account"):
        return str(rng.randint(10000000000, 99999999999))
    if f == "branch":
        return f"{city} Main Branch"
    if f == "micr":
        return f"{rng.randint(100000, 999999)}{rng.randint(100, 999)}"
    if f == "district":
        return city
    if f == "post_office":
        return f"{city} Head Post Office"
    if f == "tag":
        return rng.choice(_MOCK_TAGS)
    if f == "score":
        return rng.randint(40, 99)
    if f == "number_type":
        return rng.choice(["Mobile", "Landline", "VoIP"])
    if f == "ration_no":
        return f"RC{rng.randint(100000000000, 999999999999)}"
    if f == "ration_type":
        return rng.choice(["APL", "BPL", "AAY"])
    if f in ("voter_id", "epic_no"):
        return f"{rng.choice(['ABC', 'XYZ', 'MNP', 'QRS'])}{rng.randint(1000000, 9999999)}"
    if f == "vehicle":
        st = rng.choice(["MH", "DL", "RJ", "UP", "MP", "GJ", "KA", "TN"])
        return f"{st}{rng.randint(10, 99)}{rng.choice(_MOCK_ALPHA)}{rng.choice(_MOCK_ALPHA)}{rng.randint(1000, 9999)}"
    if f == "vehicle_model":
        return rng.choice(_MOCK_MODELS)
    if f == "maker":
        return rng.choice(["Maruti Suzuki", "Hyundai", "Tata Motors", "Mahindra",
                           "Honda", "Bajaj", "Hero", "TVS"])
    if f == "fuel":
        return rng.choice(["PETROL", "DIESEL", "CNG", "ELECTRIC"])
    if f == "chassis":
        return "".join(rng.choice(_MOCK_ALPHA + "0123456789") for _ in range(17))
    if f == "engine":
        return "".join(rng.choice(_MOCK_ALPHA + "0123456789") for _ in range(12))
    if f == "rc_status":
        return rng.choice(["ACTIVE", "ACTIVE", "EXPIRED"])
    if f == "insurance":
        return f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/{rng.randint(2026, 2029)}"
    if f == "challan":
        return rng.choice(["Yes", "No"])
    if f == "challan_count":
        return rng.randint(0, 4)
    if f == "challan_amount":
        return rng.randint(0, 4) * 500
    if f == "status":
        return rng.choice(["ACTIVE", "VERIFIED", "VALID"])
    if f == "dl_no":
        st = rng.choice(["MH", "DL", "RJ", "UP", "MP"])
        return f"{st}{rng.randint(10, 99)}{rng.randint(20100000000, 20259999999)}"
    if f == "dl_status":
        return rng.choice(["ACTIVE", "ACTIVE", "EXPIRED"])
    if f == "valid_till":
        return f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/{rng.randint(2027, 2035)}"
    if f == "gstin":
        return (f"{rng.randint(10, 29)}{rng.choice(_MOCK_ALPHA)}{rng.choice(_MOCK_ALPHA)}"
                f"{rng.choice(_MOCK_ALPHA)}{rng.choice(_MOCK_ALPHA)}{rng.randint(1000, 9999)}"
                f"{rng.choice(_MOCK_ALPHA)}1Z{rng.choice(_MOCK_ALPHA)}")
    if f == "gst_status":
        return rng.choice(["ACTIVE", "ACTIVE", "SUSPENDED"])
    if f == "business_name":
        return f"{last} {rng.choice(['Enterprises', 'Traders', 'Services', 'Solutions', 'Store'])}"
    if f == "registration_date":
        return f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/{rng.randint(2015, 2024)}"
    if f == "uan":
        return str(rng.randint(100000000000, 999999999999))
    if f == "member_id":
        return f"{rng.choice(['MH', 'DL', 'UP'])}{rng.randint(1000000, 9999999)}"
    if f == "last_employer":
        return f"{rng.choice(_MOCK_LAST)} Industries Pvt Ltd"
    if f == "passport_no":
        return f"{rng.choice(_MOCK_ALPHA)}{rng.randint(1000000, 9999999)}"
    if f == "issue_date":
        return f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/{rng.randint(2015, 2023)}"
    if f == "expiry_date":
        return f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/{rng.randint(2027, 2034)}"
    if f == "passport_status":
        return rng.choice(["VALID", "VALID", "EXPIRED"])
    if f == "consumer_no":
        return str(rng.randint(100000000, 999999999))
    if f == "bill_month":
        return f"{rng.choice(['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'])} {rng.randint(2025, 2026)}"
    if f == "amount":
        return rng.randint(200, 4500)
    if f == "due_date":
        return f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026"
    if f == "country":
        return "India"
    if f == "isp":
        return rng.choice(["Reliance Jio", "Airtel", "BSNL", "ACT Fibernet", "BSNL Broadband"])
    if f == "ip":
        return f"{rng.randint(49, 203)}.{rng.randint(0, 255)}.{rng.randint(0, 255)}.{rng.randint(1, 254)}"
    if f == "tg_id":
        return str(rng.randint(100000000, 9999999999))
    if f == "username":
        return f"{first.lower()}_{rng.randint(100, 9999)}"
    if f == "rto":
        return f"{state} RTO"
    if f == "owner_city":
        return city
    return f"DEMO-{rng.randint(1000, 9999)}"


def _slug(endpoint):
    return str(endpoint or "").strip().strip("/").lower()


def catalog_by_endpoint(endpoint):
    want = _slug(endpoint)
    if not want:
        return None
    for a in MOCK_APIS:
        if _slug(a["endpoint"]) == want:
            return a
    return None


def catalog_by_slug(slug):
    return catalog_by_endpoint(slug)


def catalog_by_name(name):
    want = str(name or "").strip().upper()
    for a in MOCK_APIS:
        if a["name"].upper() == want:
            return a
    return None


def sample_value_for(api):
    param = str(api.get("param") or "query")
    return _mock_value(param, _mock_rng(f"{api['endpoint']}|sample"), {})


def sample_input_for(api):
    return {str(api.get("param") or "query"): sample_value_for(api)}


def mock_api_payload(api, params=None):
    params = {k: v for k, v in (params or {}).items()
              if str(k).lower() not in {x.lower() for x in _SENSITIVE_PARAMS}}
    seed = api["endpoint"] + "|" + "&".join(f"{k}={params.get(k, '')}" for k in sorted(params))
    rng = _mock_rng(seed)
    data = {f: _mock_value(f, rng, params) for f in (api.get("fields") or [])}
    param = str(api.get("param") or "")
    if param and str(params.get(param, "")).strip():
        data[param] = params[param]
    return {
        "success": True,
        "mock": True,
        "demo": True,
        "api": api["endpoint"],
        "api_name": api["name"],
        "category": api["name"],
        "input": params,
        "data": data,
        "note": "Demo/mock data only - not real records.",
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()) + " UTC",
    }


# ============================================================
# HELPERS
# ============================================================
def section_label(section):
    try:
        if str(section or "").strip().upper() == API_SECTION:
            return API_SECTION_LABEL
    except Exception:
        pass
    return section


def api_base_url():
    u = ""
    try:
        u = (get_setting('api_base_url', '') or '').strip()
    except Exception:
        u = ''
    if not u:
        u = (os.getenv('API_BASE_URL') or os.getenv('MINIAPP_URL') or '').strip()
    if not u:
        try:
            from config import PUBLIC_URL_DEFAULT
            u = PUBLIC_URL_DEFAULT
        except Exception:
            u = ''
    return (u or '').rstrip('/')


def api_usage_url(endpoint, key="YOUR_API_KEY", api=None, with_sample=True):
    slug = _slug(endpoint)
    url = f"{api_base_url()}/openapi/{slug}?key={key}"
    api = api or catalog_by_slug(slug)
    if with_sample and api:
        p = api.get("param")
        if p:
            url += f"&{p}={sample_value_for(api)}"
    return url


def api_key_prefix(api):
    base = re.sub(r'[^A-Za-z0-9]', '', _slug(api.get("endpoint") if isinstance(api, dict) else api))
    return (base or 'API').upper()[:14]


def expiry_text(ts):
    try:
        return datetime.fromtimestamp(float(ts), IST).strftime("%d-%m-%Y %H:%M")
    except Exception:
        return "—"


# ============================================================
# AUTO-SYNC CATALOG -> CATEGORIES + PLANS
# ============================================================
def sync_api_catalog():
    """Every catalog API gets its own category (custom_categories server=OSINT APIS)
    and its own product/plan (file_products section=OSINT APIS, api_endpoint set).
    Old non-catalog OSINT APIS products/categories are switched off (reactivatable)."""
    created_cats = created_prods = 0
    names, endpoints = [], []
    for idx, api in enumerate(MOCK_APIS):
        name = api["name"].upper()
        ep = api["endpoint"]
        names.append(name)
        endpoints.append(ep)

        row = cur.execute(
            "SELECT id FROM custom_categories WHERE server=? AND UPPER(name)=UPPER(?)",
            (API_SECTION, name)).fetchone()
        if row:
            cur.execute("UPDATE custom_categories SET emoji=?, active=1, sort_order=? WHERE id=?",
                        (api.get("icon", "🔌"), idx + 1, row["id"]))
        else:
            cur.execute(
                "INSERT INTO custom_categories (server, name, emoji, sort_order, active) VALUES (?,?,?,?,1)",
                (API_SECTION, name, api.get("icon", "🔌"), idx + 1))
            created_cats += 1

        prow = cur.execute(
            "SELECT id FROM file_products WHERE section=? AND "
            "(LTRIM(LOWER(TRIM(api_endpoint)), '/')=? OR UPPER(name)=UPPER(?))",
            (API_SECTION, _slug(ep), name)).fetchone()
        if prow:
            cur.execute("UPDATE file_products SET name=?, api_endpoint=?, active=1, sort_order=? WHERE id=?",
                        (name, ep, idx + 1, prow["id"]))
        else:
            cur.execute(
                """INSERT INTO file_products
                   (section, name, description, price, file_link, api_endpoint, sort_order, active, item_code)
                   VALUES (?,?,?,?,?,?,?,1,?)""",
                (API_SECTION, name, api.get("description", ""),
                 int(api.get("price", DEFAULT_API_PRICE)), "", ep, idx + 1, generate_item_code()))
            created_prods += 1

    # switch off OSINT APIS rows that are not part of the mock catalog anymore
    deactivated = 0
    try:
        ph = ",".join("?" * len(endpoints))
        r = cur.execute(
            f"UPDATE file_products SET active=0 WHERE section=? AND active=1 AND "
            f"(api_endpoint IS NULL OR LTRIM(LOWER(TRIM(api_endpoint)), '/') NOT IN ({ph}))",
            (API_SECTION, *[_slug(e) for e in endpoints]))
        deactivated = r.rowcount or 0
        phn = ",".join("?" * len(names))
        cur.execute(
            f"UPDATE custom_categories SET active=0 WHERE server=? AND active=1 AND UPPER(name) NOT IN ({phn})",
            (API_SECTION, *[n.upper() for n in names]))
    except Exception as e:
        log.warning(f"api catalog cleanup: {e}")

    db.commit()
    return {"categories_created": created_cats, "plans_created": created_prods,
            "old_products_off": deactivated, "total_apis": len(MOCK_APIS)}


def catalog_counts():
    try:
        active = cur.execute(
            "SELECT COUNT(*) FROM file_products WHERE section=? AND active=1", (API_SECTION,)).fetchone()[0]
    except Exception:
        active = 0
    return {"active_products": active, "total_apis": len(MOCK_APIS)}


# ============================================================
# API KEYS (local mock keys)
# ============================================================
def generate_mock_key(uid, product, api, days=None):
    days = int(days or api.get("days") or DEFAULT_API_DAYS)
    if days <= 0:
        days = DEFAULT_API_DAYS
    prefix = api_key_prefix(api)
    raw = secrets.token_hex(10).upper()
    key = f"{prefix}-{raw[:8]}-{raw[8:16]}"
    now = time.time()
    expires_ts = now + days * 86400
    try:
        exp_dt = now_ist() + timedelta(days=days)
    except Exception:
        exp_dt = datetime.utcnow() + timedelta(days=days)
    expiry = exp_dt.strftime("%d-%m-%Y %H:%M")
    product_id = 0
    product_name = product["name"] if product is not None else api["name"]
    try:
        product_id = int(product["id"])
    except Exception:
        product_id = 0
    cur.execute(
        """INSERT INTO api_keys
           (key, user_id, product_id, api_name, endpoint, days, created_ts, expires_ts, active, uses)
           VALUES (?,?,?,?,?,?,?,?,1,0)""",
        (key, int(uid), product_id, product_name, api["endpoint"], days, now, expires_ts))
    db.commit()
    return {"key": key, "prefix": prefix, "endpoint": api["endpoint"],
            "days": days, "expiry": expiry, "expires_ts": expires_ts}


def list_user_keys(uid, limit=20):
    try:
        return cur.execute(
            "SELECT * FROM api_keys WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (int(uid), int(limit))).fetchall()
    except Exception:
        return []


# ============================================================
# CROSS-MODULE IMPORTS (kept at bottom — project convention)
# ============================================================
from config import IST, log, now_ist
from context import cur, db
from database import get_setting
from utils import generate_item_code
