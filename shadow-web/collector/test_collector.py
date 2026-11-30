import base64
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

os.environ.update(
    COLLECT_DB=os.path.join(tempfile.mkdtemp(), "test.db"),
    ALLOWED_ORIGINS="https://ai.shdw.co.in",
    STATS_PASSWORD="pw",
)

import collector  # noqa: E402

SITE = "https://ai.shdw.co.in"


class CollectorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = collector.ThreadingHTTPServer(("127.0.0.1", 0), collector.Handler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def call(self, path, body=None, origin=SITE, auth=None):
        headers = {"Origin": origin} if origin else {}
        if auth:
            headers["Authorization"] = "Basic " + base64.b64encode(auth.encode()).decode()
        req = urllib.request.Request(self.base + path, data=body, headers=headers)
        try:
            with urllib.request.urlopen(req) as res:
                return res.status, res.read().decode(), dict(res.headers)
        except urllib.error.HTTPError as err:
            return err.code, err.read().decode(), dict(err.headers)

    def test_signup_is_stored_once_and_cors_allowed(self):
        for _ in range(2):
            status, body, headers = self.call("/waitlist", b"form-name=waitlist&email=A%40b.co&computer=Linux")
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body), {"ok": True})
            self.assertEqual(headers["Access-Control-Allow-Origin"], SITE)
        self.assertEqual(collector.rows("select computer from waitlist where email='a@b.co'"), [("Linux",)])

    def test_bad_input_is_refused(self):
        self.assertEqual(self.call("/waitlist", b"email=not-an-email")[0], 400)
        self.assertEqual(self.call("/waitlist", b"email=x%40y.co", origin="https://evil.example")[0], 403)
        self.assertEqual(self.call("/e", b'{"n":"rm -rf"}')[0], 400)
        self.assertEqual(self.call("/e", b"x" * 5000)[0], 413)

    def test_honeypot_is_accepted_but_not_stored(self):
        self.assertEqual(self.call("/waitlist", b"email=bot%40spam.co&bot-field=hi")[0], 200)
        self.assertEqual(collector.rows("select * from waitlist where email='bot@spam.co'"), [])

    def test_unknown_computer_is_dropped(self):
        self.call("/waitlist", b"email=c%40d.co&computer=%3Cscript%3E")
        self.assertEqual(collector.rows("select computer from waitlist where email='c@d.co'"), [("",)])

    def test_events_keep_no_ip_and_show_in_stats(self):
        event = {"n": "pageview", "p": "/", "r": "https://news.ycombinator.com/item?id=1", "w": 390, "s": "hn"}
        self.assertEqual(self.call("/e", json.dumps(event).encode())[0], 204)
        stored = collector.rows("select referrer, source, device, visitor from events")[-1]
        self.assertEqual(stored[:3], ("news.ycombinator.com", "hn", "phone"))
        self.assertNotIn("127.0.0.1", stored[3])

        self.assertEqual(self.call("/stats", origin=None)[0], 401)
        self.assertEqual(self.call("/stats.json", origin=None, auth="u:wrong")[0], 401)
        status, body, _ = self.call("/stats.json?days=7", origin=None, auth="u:pw")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(len(data["days"]), 7)
        self.assertEqual(data["days"][-1]["views"], 1)
        self.assertIn(["news.ycombinator.com", 1], data["referrers"])
        self.assertEqual(self.call("/stats.json?days=x", origin=None, auth="u:pw")[0], 400)

    def test_dashboard_is_served_with_a_strict_policy(self):
        status, body, headers = self.call("/stats", origin=None, auth="u:pw")
        self.assertEqual(status, 200)
        self.assertIn("<title>Waitlist dashboard</title>", body)
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])

    def test_markup_is_not_an_email(self):
        self.assertEqual(self.call("/waitlist", b"email=%3Cimg%2Fsrc%3Dx%3E%40x.co")[0], 400)

    def test_csv_export_defuses_formulas(self):
        self.call("/waitlist", b"email=%3D1%2B1%40x.co")
        status, body, _ = self.call("/waitlist.csv", origin=None, auth="u:pw")
        self.assertEqual(status, 200)
        self.assertIn("'=1+1@x.co", body)


if __name__ == "__main__":
    unittest.main()
