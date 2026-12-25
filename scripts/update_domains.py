#!/usr/bin/env python3
"""NK Flix — Auto Update Domains (array format)"""
from __future__ import annotations
import json, os, re, sys, tempfile, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOMAINS_FILE = os.path.join(ROOT, "domains.json")
MIRRORS_FILE = os.path.join(ROOT, "mirrors.txt")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
TIMEOUT = 12
REQUIRED = ("name", "base", "path", "type", "cat")

def log(*a): print(*a, flush=True)

def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f: return json.load(f)
    except Exception: return default

def atomic_write_json(path, data):
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    json.loads(text)                                  # validate
    d = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".domains-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f: f.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def http_ok(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            if r.status >= 400: return False
            head = r.read(8192).decode("utf-8", "ignore")
            if re.search(r"Just a moment|Performing security verification", head, re.I): return False
            if re.search(r"domain (is )?for sale|buy this domain|parked", head, re.I): return False
            return True
    except Exception: return False

def site_key(e):
    return re.sub(r"[^a-z0-9]", "", (e.get("name") or "").lower())

def candidates(e, extra):
    out, seen = [], set()
    def add(u):
        u = (u or "").strip().rstrip("/")
        if not u: return
        if not u.startswith("http"): u = "https://" + u
        if u not in seen: seen.add(u); out.append(u)
    add(e.get("base"))
    for m in e.get("mirrors") or []: add(m)
    for m in (extra.get(site_key(e)) or []): add(m)
    return out

def check_one(e, extra):
    e = dict(e)
    if not (e.get("path") or "").strip() or e.get("type") == "copy":
        e["status"] = "manual"; e["checkedAt"] = int(time.time()); return e
    for u in candidates(e, extra):
        if http_ok(u) or http_ok(u + "/?s=movie"):
            if u != e.get("base"):
                m = list(e.get("mirrors") or [])
                if e.get("base") and e["base"] not in m: m.insert(0, e["base"])
                e["mirrors"] = list(dict.fromkeys(m))[:6]
                e["base"] = u
            e["status"] = "ok"; e["checkedAt"] = int(time.time())
            log(f"  OK   {(e.get('name') or '?'):14s} -> {u}")
            return e
    e["status"] = e.get("status") or "unknown"; e["checkedAt"] = int(time.time())
    log(f"  FAIL {(e.get('name') or '?'):14s} -> purana rakha ({e.get('base','')})")
    return e

def normalize(e):
    out = {k: e.get(k, "") for k in REQUIRED}
    for k, v in e.items():
        if k not in out: out[k] = v
    if not out.get("path"): out["path"] = ""
    return out

def main():
    data = load_json(DOMAINS_FILE, None)
    if isinstance(data, dict): data = data.get("sites") or data.get("domains") or []
    if not isinstance(data, list) or not data:
        log("domains.json khaali/galat format — kuch nahi badla."); return 1
    extra = load_json(MIRRORS_FILE, {})
    if not isinstance(extra, dict): extra = {}
    entries = [normalize(e) for e in data if isinstance(e, dict)]
    log(f"Checking {len(entries)} sites...")
    with ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(lambda e: check_one(e, extra), entries))
    if not results:
        log("Koi result nahi — file chhedi nahi."); return 1
    atomic_write_json(DOMAINS_FILE, results)
    ok = sum(1 for e in results if e.get("status") == "ok")
    log(f"Wrote domains.json | {ok}/{len(results)} live")
    return 0

if __name__ == "__main__":
    sys.exit(main())
