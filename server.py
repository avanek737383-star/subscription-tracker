#!/usr/bin/env python3
"""Subscription & Renewal Tracker — tailnet-only, stdlib only.

Binds 127.0.0.1:8125; exposed tailnet-only via Tailscale Serve :8485.
Entries persist in data.json next to this file (gitignored, NUC-local only:
the code repo is public, personal renewal data never goes in it).
No bank/Plaid integration, no credentials, no external calls.
"""
import json, os, re, threading, uuid
from datetime import date
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

ROOT = Path(__file__).parent
PUB = ROOT / "public"
DATA = Path(os.environ.get("SUBSCRIPTION_TRACKER_DATA", ROOT / "data.json"))
PORT = int(os.environ.get("SUBSCRIPTION_TRACKER_PORT", "8125"))
VERSION = (ROOT / "VERSION").read_text().strip() if (ROOT / "VERSION").exists() else "1.0.0"
_lock = threading.Lock()
PERIODS = {"year", "month", "one-time", "unknown"}

def load():
    if not DATA.exists():
        return []
    try:
        d = json.loads(DATA.read_text())
        return d.get("entries", []) if isinstance(d, dict) else d
    except Exception:
        return []

def save(entries):
    tmp = DATA.with_suffix(".tmp")
    tmp.write_text(json.dumps({"entries": entries}, indent=1))
    os.replace(tmp, DATA)

def days_left(entry, today=None):
    d = entry.get("renewal_date")
    if not d:
        return None
    try:
        return (date.fromisoformat(d) - (today or date.today())).days
    except ValueError:
        return None

def sort_entries(entries):
    # Dated first, soonest renewal first; unknown dates last (alphabetical).
    return sorted(entries, key=lambda e: (e.get("renewal_date") is None,
                                          e.get("renewal_date") or "9999-12-31",
                                          (e.get("name") or "").lower()))

def enrich(entry, today=None):
    return {**entry, "days_left": days_left(entry, today)}

def validate(raw):
    if not isinstance(raw, dict):
        raise ValueError("entry must be an object")
    name = str(raw.get("name") or "").strip()
    if not name:
        raise ValueError("name is required")
    if len(name) > 120:
        raise ValueError("name too long")
    rd = raw.get("renewal_date") or None
    if rd is not None:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(rd)):
            raise ValueError("renewal_date must be YYYY-MM-DD or null")
        date.fromisoformat(rd)  # raises on impossible dates
    cost = raw.get("cost")
    if cost in ("", None):
        cost = None
    else:
        cost = float(cost)
        if cost < 0 or cost > 1_000_000:
            raise ValueError("cost out of range")
    period = raw.get("period") or "unknown"
    if period not in PERIODS:
        raise ValueError("period must be year, month, one-time, or unknown")
    auto = raw.get("auto_renew")
    if auto not in (True, False, None):
        raise ValueError("auto_renew must be true, false, or null (unknown)")
    return {
        "name": name,
        "category": str(raw.get("category") or "Subscription").strip()[:60] or "Subscription",
        "provider": str(raw.get("provider") or "").strip()[:80],
        "cost": cost,
        "period": period,
        "renewal_date": rd,
        "auto_renew": auto,
        "notes": str(raw.get("notes") or "").strip()[:1000],
    }

class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(PUB), **k)

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 65536:
            raise ValueError("body too large")
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        if self.path == "/api/health":
            return self._json(200, {"ok": True, "service": "subscription-tracker",
                                    "version": VERSION, "entries": len(load())})
        if self.path == "/api/entries":
            entries = [enrich(e) for e in sort_entries(load())]
            return self._json(200, {"entries": entries, "today": date.today().isoformat(),
                                    "version": VERSION})
        if self.path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def do_POST(self):
        if self.path != "/api/entries":
            return self._json(404, {"error": "not found"})
        try:
            entry = validate(self._body())
        except Exception as e:
            return self._json(400, {"error": str(e)})
        entry["id"] = uuid.uuid4().hex[:12]
        with _lock:
            entries = load(); entries.append(entry); save(entries)
        return self._json(201, {"entry": enrich(entry)})

    def do_PUT(self):
        m = re.fullmatch(r"/api/entries/([A-Za-z0-9_-]+)", self.path)
        if not m:
            return self._json(404, {"error": "not found"})
        try:
            updated = validate(self._body())
        except Exception as e:
            return self._json(400, {"error": str(e)})
        updated["id"] = m.group(1)
        with _lock:
            entries = load()
            if not any(e.get("id") == m.group(1) for e in entries):
                return self._json(404, {"error": "entry not found"})
            save([updated if e.get("id") == m.group(1) else e for e in entries])
        return self._json(200, {"entry": enrich(updated)})

    def do_DELETE(self):
        m = re.fullmatch(r"/api/entries/([A-Za-z0-9_-]+)", self.path)
        if not m:
            return self._json(404, {"error": "not found"})
        with _lock:
            entries = load()
            kept = [e for e in entries if e.get("id") != m.group(1)]
            if len(kept) == len(entries):
                return self._json(404, {"error": "entry not found"})
            save(kept)
        return self._json(200, {"ok": True, "deleted": m.group(1)})

    def log_message(self, *a):
        pass

if __name__ == "__main__":
    print(f"subscription-tracker v{VERSION} 127.0.0.1:{PORT} data={DATA}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
