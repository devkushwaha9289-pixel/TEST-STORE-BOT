#!/usr/bin/env python3
"""
mongo_store.py — data storage in MongoDB (GridFS).

The main bot syncs to MONGO_URI (.env). Every bot created from Bot Manager has
its OWN MongoDB: only bots/<username>/ goes there, and nowhere else.
Run only ONE instance per database.
"""
import os, glob, hashlib, json, logging, shutil, signal, sqlite3, tempfile, threading, time, atexit

log = logging.getLogger("villagee.mongo")
ROOT = os.path.dirname(os.path.abspath(__file__))
_stores = {}                 # "" = main, else bot username
_lock = threading.RLock()

def _bots_cfg():
    try:
        with open(os.path.join(ROOT, "bots_config.json"), encoding="utf-8") as f:
            return json.load(f).get("bots", {})
    except (OSError, ValueError):
        return {}

def _read(path):
    """Consistent bytes of a file (SQLite files are copied with the backup API)."""
    with open(path, "rb") as f: head = f.read(16)
    if head != b"SQLite format 3\x00":
        with open(path, "rb") as f: return f.read()
    fd, tmp = tempfile.mkstemp(); os.close(fd)
    try:
        src, dst = sqlite3.connect(path, timeout=30), sqlite3.connect(tmp)
        try: src.backup(dst)
        finally: src.close(); dst.close()
        with open(tmp, "rb") as f: return f.read()
    finally:
        os.remove(tmp)

class Store:
    def __init__(self, bot, uri, dbname):
        import gridfs
        from pymongo import MongoClient
        client = MongoClient(uri, serverSelectionTimeoutMS=15000)
        client.admin.command("ping")       # fail loudly: never start empty over real data
        self.fs = gridfs.GridFS(client[dbname], collection="files")
        self.bot, self.hashes = bot, {}
        self.state = os.path.join(ROOT, "bots", bot, ".mongo_state.json") if bot else \
                     os.path.join(ROOT, ".mongo_sync_state.json")
        if os.path.exists(self.state):
            try:
                with open(self.state) as f: self.hashes = json.load(f)
            except ValueError: pass
        else:
            self.restore()

    def files(self):
        if self.bot:
            pats = [f"bots/{glob.escape(self.bot)}/**/*"]
        else:
            pats = ["bots_config.json", "security_guard.db"] + [
                f"bots/{glob.escape(i['username'])}/**/*" for i in _bots_cfg().values()
                if i.get("username") and not i.get("mongo_uri")]
        out = set()
        for pat in pats:
            for p in glob.glob(os.path.join(ROOT, pat), recursive=True):
                if os.path.isfile(p) and not p.endswith(("-wal", "-shm", "-journal", ".tmp")):
                    out.add(os.path.relpath(p, ROOT).replace(os.sep, "/"))
        return sorted(out)

    def sync(self):
        for name in self.files():
            try:
                data = _read(os.path.join(ROOT, name)); digest = hashlib.sha256(data).hexdigest()
                if self.hashes.get(name) == digest: continue
                self.fs.put(data, filename=name, sha=digest); self.hashes[name] = digest
                for old in list(self.fs.find({"filename": name}).sort("uploadDate", -1))[3:]:
                    self.fs.delete(old._id)                      # keep last 3 versions
            except Exception as ex:
                log.error(f"Mongo sync {name}: {ex}")
        try:
            os.makedirs(os.path.dirname(self.state), exist_ok=True)
            with open(self.state, "w") as f: json.dump(self.hashes, f)
        except OSError as ex: log.warning(f"state: {ex}")

    def restore(self):
        base = os.path.join(ROOT, "bots", self.bot) if self.bot else ROOT
        for name in self.fs.list():
            path = os.path.abspath(os.path.join(ROOT, name))
            if not path.startswith(base + os.sep): continue      # a bot DB can't write outside its folder
            os.makedirs(os.path.dirname(path), exist_ok=True)
            for side in ("-wal", "-shm", "-journal"):
                if os.path.exists(path + side): os.remove(path + side)
            data = self.fs.get_last_version(name).read()
            with open(path, "wb") as f: f.write(data)
            self.hashes[name] = hashlib.sha256(data).hexdigest()

def add_bot(username, uri):
    """Connect a child bot's own database (restores it on a fresh server). Raises on failure."""
    with _lock:
        if username not in _stores:
            _stores[username] = Store(username, uri, f"bot_{username}"[:60])
            _stores[username].sync()

def remove_bot(username):
    with _lock:
        s = _stores.pop(username, None)
        if s: s.sync()

def sync_now():
    with _lock:
        for s in list(_stores.values()): s.sync()

def start(interval=15):
    """Call BEFORE the bot opens any database."""
    uri = os.getenv("MONGO_URI", "").strip()
    if uri:
        _stores[""] = Store("", uri, os.getenv("MONGO_DB_NAME", "test_store_bot"))
        log.info("✅ MongoDB connected")
    else:
        log.warning("MONGO_URI not set — main bot data stays only on this server.")
    sync_now()

    def _loop():
        while True:
            time.sleep(interval); sync_now()
    threading.Thread(target=_loop, name="mongo-sync", daemon=True).start()
    atexit.register(sync_now)
