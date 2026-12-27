#!/usr/bin/env python3
"""Tests use a temp data file + generic fixtures only (no personal data)."""
import json, os, tempfile, threading, unittest, urllib.request
from datetime import date, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path

_tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
_tmp.write(b'{"entries": []}'); _tmp.close()
os.environ["SUBSCRIPTION_TRACKER_DATA"] = _tmp.name
import server  # noqa: E402

class Logic(unittest.TestCase):
    def test_sort_dated_first_unknown_last(self):
        es = [{"name": "Zed", "renewal_date": None},
              {"name": "Later", "renewal_date": "2028-01-01"},
              {"name": "Soon", "renewal_date": "2027-01-01"}]
        self.assertEqual([e["name"] for e in server.sort_entries(es)],
                         ["Soon", "Later", "Zed"])

    def test_days_left(self):
        today = date(2027, 1, 1)
        self.assertEqual(server.days_left({"renewal_date": "2027-01-31"}, today), 30)
        self.assertEqual(server.days_left({"renewal_date": "2026-12-31"}, today), -1)
        self.assertIsNone(server.days_left({"renewal_date": None}, today))

    def test_validate_unknowns_stay_unknown(self):
        e = server.validate({"name": "Example", "cost": "", "renewal_date": None,
                             "auto_renew": None, "period": "unknown"})
        self.assertIsNone(e["cost"]); self.assertIsNone(e["renewal_date"])
        self.assertIsNone(e["auto_renew"])

    def test_validate_rejects_bad(self):
        for bad in ({"name": ""}, {"name": "x", "renewal_date": "2027-02-30"},
                    {"name": "x", "cost": -1}, {"name": "x", "period": "weekly"},
                    {"name": "x", "auto_renew": "yes"}):
            with self.assertRaises(Exception):
                server.validate(bad)

class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), server.H)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def req(self, method, path, body=None):
        r = urllib.request.Request(self.base + path, method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, json.loads(resp.read())

    def test_crud_roundtrip_and_persistence(self):
        soon = (date.today() + timedelta(days=10)).isoformat()
        code, d = self.req("POST", "/api/entries",
            {"name": "Example Plan", "cost": 12, "period": "month",
             "renewal_date": soon, "auto_renew": True, "notes": "fixture"})
        self.assertEqual(code, 201)
        eid = d["entry"]["id"]
        self.assertEqual(d["entry"]["days_left"], 10)
        # persisted to disk, not just memory
        on_disk = json.loads(Path(_tmp.name).read_text())["entries"]
        self.assertTrue(any(e["id"] == eid for e in on_disk))
        code, d = self.req("PUT", f"/api/entries/{eid}",
            {"name": "Example Plan v2", "cost": None, "period": "unknown",
             "renewal_date": None, "auto_renew": None})
        self.assertEqual(code, 200); self.assertIsNone(d["entry"]["days_left"])
        code, d = self.req("GET", "/api/entries")
        self.assertTrue(any(e["name"] == "Example Plan v2" for e in d["entries"]))
        code, _ = self.req("DELETE", f"/api/entries/{eid}")
        self.assertEqual(code, 200)
        code, d = self.req("GET", "/api/health")
        self.assertTrue(d["ok"])

class Page(unittest.TestCase):
    def test_page_is_its_own_scroll_container(self):
        # Regression (Dec 15, 2026): inside the Service Launcher's fixed
        # viewer iframe on iOS the list would not scroll at all. The page
        # must carry an explicit momentum scroll region, contain its
        # overscroll so the hub behind stays still, and clear the
        # launcher Awake/X row including the safe-area inset.
        html = (Path(__file__).parent / "public" / "index.html").read_text()
        self.assertIn("overflow-y:auto", html)
        self.assertIn("-webkit-overflow-scrolling:touch", html)
        self.assertIn("overscroll-behavior:contain", html)
        self.assertIn("touch-action:pan-y", html)
        self.assertIn("calc(env(safe-area-inset-top) + 76px)", html)

    def test_page_follows_auto_light_dark(self):
        # Regression (Dec 15, 2026): Andrew's phone cycles light/dark
        # automatically, so the tracker must follow it instead of staying
        # fixed navy. Pin the media query, native control scheme, and the
        # absence of the old navy surface colours.
        html = (Path(__file__).parent / "public" / "index.html").read_text()
        self.assertIn("color-scheme:light dark", html)
        self.assertIn("@media (prefers-color-scheme:dark)", html)
        self.assertIn("--bg:#f4f6f8", html)
        self.assertIn("--bg:#111418", html)
        for navy in ("#0f1420", "#161e30", "#1a2236", "#263453"):
            self.assertNotIn(navy, html)

    def test_page_is_app_not_webpage(self):
        # Andrew Dec 27, 2026: in Aero the shell title bar / phone app
        # already names it — no big title/subtitle, content fills window.
        html = (Path(__file__).parent / "public" / "index.html").read_text()
        self.assertNotIn("<h1>", html)
        self.assertNotIn("Sorted by next renewal", html)
        self.assertNotIn("max-width:760px", html)
        self.assertIn("grid-template-columns:repeat(2", html)
        self.assertIn("embedded-aero", html)
        self.assertIn('id="addBtn"', html)  # CRUD controls survive

if __name__ == "__main__":
    unittest.main(verbosity=2)
