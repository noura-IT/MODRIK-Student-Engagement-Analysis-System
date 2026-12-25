"""Security hardening found or confirmed during the Phase 8 review."""
import os
import unittest
from urllib.parse import quote
from fastapi.testclient import TestClient
from sqlalchemy import select, func
from modrik.api.app import create_app
from modrik.config import Settings
from modrik.db.models import Student
from modrik.security import passwords
from modrik.services.util import like_prefix
from .support import TempDB, seed_small

DEV = {"X-Requested-With": "modrik", "X-Dev-User": "admin"}


class HardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tdb = TempDB()
        with cls.tdb.session() as db:
            seed_small(db)
        cls.app = create_app(Settings(cls.tdb.url, "dev_header", env="test"), engine=cls.tdb.engine)
        cls.client = TestClient(cls.app, headers=DEV)

    @classmethod
    def tearDownClass(cls):
        cls.client.close(); cls.tdb.close()

    def test_api_documentation_is_hidden_in_production(self):
        prod = TestClient(create_app(Settings(self.tdb.url, "session", env="production"), engine=self.tdb.engine))
        for path in ("/api/docs", "/api/openapi.json", "/api/redoc", "/docs", "/openapi.json"):
            self.assertEqual(prod.get(path).status_code, 404, path)
        self.assertEqual(self.client.get("/api/openapi.json").status_code, 200)                  # still available while developing

    def test_oversized_and_malformed_requests_are_refused(self):
        big = self.client.post("/api/v1/auth/login", content=b"x" * 1_048_577, headers={"Content-Type": "application/json"})
        self.assertEqual(big.status_code, 413)
        ok = self.client.post("/api/v1/auth/login", json={"username": "admin", "password": "x"})
        self.assertEqual(ok.status_code, 401)
        bad = self.client.post("/api/v1/auth/login", content=b"{}", headers={"Content-Type": "application/json", "Content-Length": "abc"})
        self.assertIn(bad.status_code, (400, 422))
        self.assertEqual(self.client.post("/api/v1/auth/login", content=b"{not json", headers={"Content-Type": "application/json"}).status_code, 422)
        self.assertEqual(self.client.post("/api/v1/auth/login", json={"username": "a" * 5000, "password": "x"}).status_code, 422)

    def test_security_headers_and_hsts_only_over_https(self):
        r = self.client.get("/api/v1/health")
        self.assertIn("camera=()", r.headers["permissions-policy"]); self.assertNotIn("strict-transport-security", r.headers)
        https = TestClient(self.app, base_url="https://testserver", headers=DEV)
        self.assertIn("max-age=", https.get("/api/v1/health").headers["strict-transport-security"])

    def test_search_wildcards_are_literal(self):
        for term, expected in (("%", 0), ("S000_", 0), ("S000", 6), ("name1", 1), ("S0001", 1), ("\\", 0)):
            r = self.client.get("/api/v1/students", params={"search": term})
            self.assertEqual(r.status_code, 200, term)
            self.assertEqual(r.json()["total"], expected, term)
        self.assertEqual(like_prefix("50%_off"), "50\\%\\_off%")
        self.assertEqual(self.client.get("/api/v1/recommendations", params={"search": "%", "status": "all"}).json()["total"], 0)

    def test_injection_and_odd_input_never_change_data(self):
        payloads = ["' OR 1=1 --", '"; DROP TABLE students; --', "S0001' UNION SELECT password_hash FROM users --", "<script>alert(1)</script>",
                    "名前", "\u0000", "a" * 100]
        for p in payloads:
            r = self.client.get("/api/v1/students", params={"search": p})
            self.assertIn(r.status_code, (200, 422), p)
            if r.status_code == 200:
                self.assertEqual(r.json()["total"], 0, p)
            self.assertIn(self.client.get("/api/v1/students", params={"level": p}).status_code, (422,))
            self.assertIn(self.client.get("/api/v1/students/" + quote(p, safe="")).status_code, (404, 422))
        with self.tdb.session() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Student)), 6)
        self.assertEqual(self.client.get("/api/v1/students", params={"search": "a" * 101}).status_code, 422)
        self.assertEqual(self.client.get("/api/v1/students", params={"page": 0}).status_code, 422)
        self.assertEqual(self.client.get("/api/v1/students", params={"page": 10 ** 9}).json()["items"], [])

    def test_markup_in_data_is_returned_as_plain_text(self):
        payload = "<img src=x onerror=alert(1)>"
        r = self.client.patch("/api/v1/students/S0006", json={"first_name": payload})
        self.assertEqual(r.status_code, 200)
        r = self.client.get("/api/v1/students/S0006")
        self.assertEqual(r.json()["first_name"], payload)
        self.assertTrue(r.headers["content-type"].startswith("application/json")); self.assertEqual(r.headers["x-content-type-options"], "nosniff")

    def test_unknown_fields_and_mass_assignment_are_rejected(self):
        for body in ({"role": "administrator"}, {"is_admin": True}, {"password_hash": "x"}, {"engagement_score": 100}, {"level": "High"}):
            self.assertEqual(self.client.patch("/api/v1/students/S0006", json=body).status_code, 422, body)
        self.assertEqual(self.client.patch("/api/v1/users/1", json={"password_hash": "x"}).status_code, 422)
        self.assertEqual(self.client.patch("/api/v1/users/1", json={"username": "other"}).status_code, 422)

    def test_temporary_passwords_never_contain_the_username(self):
        for _ in range(4000):
            self.assertNotIn("ab", passwords.generate_temporary_password("ab").lower())
        pw = passwords.generate_temporary_password("someone")
        self.assertGreaterEqual(len(pw), 16)
