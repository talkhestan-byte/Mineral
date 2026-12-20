# -*- coding: utf-8 -*-
"""HTTP smoke tests for the mobile manager portal; no GUI or real server required."""
import http.cookiejar
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import server_main
import manager_portal


class ManagerPortalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        server_main.DATA_DIR = Path(cls.temp.name)
        server_main.DB_PATH = Path(cls.temp.name) / "test.sqlite3"
        server_main.init_db()
        server_main.create_admin("manager-test", "Test-Password-2026!")
        server_main.store_case({
            "case_uuid": "test-uuid", "case_number": "T-001",
            "created_at": "2026-12-20T08:00:00",
            "customer": {"name": "مشتری آزمایشی"},
            "vehicle": {"plate": "12الف345"},
            "weighing": {"net_weight_kg": 12500}
        })
        server_main.save_master_records([{
            "record_type": "customers", "natural_key": "C-1",
            "data": {"name": "مشتری آزمایشی", "phone": "09120000000"}
        }])
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server_main.APIHandler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://127.0.0.1:%s" % cls.httpd.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.temp.cleanup()

    def test_manager_login_readonly_and_logout(self):
        jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        with opener.open(self.base + "/manager") as response:
            self.assertEqual(response.status, 200)
            self.assertIn("پنل نظارت", response.read().decode("utf-8"))
        with self.assertRaises(urllib.error.HTTPError) as denied:
            opener.open(self.base + "/manager-api/summary")
        self.assertEqual(denied.exception.code, 401)

        req = urllib.request.Request(
            self.base + "/manager-api/login",
            data=json.dumps({"username": "manager-test", "password": "Test-Password-2026!"}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with opener.open(req) as response:
            self.assertEqual(response.status, 200)
        with opener.open(self.base + "/manager-api/summary") as response:
            summary = json.loads(response.read().decode())
        self.assertEqual(len(summary["cases"]), 1)
        self.assertEqual(summary["total_tons"], 12.5)
        with opener.open(self.base + "/manager-api/audit") as response:
            audit = json.loads(response.read().decode())
        self.assertGreaterEqual(len(audit["events"]), 2)
        with self.assertRaises(Exception):
            with server_main.connect() as db:
                db.execute("UPDATE audit_events SET action='tampered' WHERE id=1")
        with self.assertRaises(Exception):
            with server_main.connect() as db:
                db.execute("DELETE FROM audit_events WHERE id=1")

        req = urllib.request.Request(
            self.base + "/manager-api/cases",
            data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
        with self.assertRaises(urllib.error.HTTPError) as readonly:
            opener.open(req)
        self.assertEqual(readonly.exception.code, 401)

        req = urllib.request.Request(self.base + "/manager-api/logout", data=b"{}", method="POST")
        with opener.open(req) as response:
            self.assertEqual(response.status, 200)
        with self.assertRaises(urllib.error.HTTPError) as logged_out:
            opener.open(self.base + "/manager-api/summary")
        self.assertEqual(logged_out.exception.code, 401)


if __name__ == "__main__":
    unittest.main(verbosity=2)
