"""Reliability checks found during the Phase 8 review."""
import unittest
from unittest import mock
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from modrik.api.app import create_app
from modrik.config import Settings
from modrik.db.models import Student
from .support import TempDB, seed_small

HEADERS = {"X-Requested-With": "modrik", "X-Dev-User": "admin"}


class CommitFailureTests(unittest.TestCase):
    def setUp(self):
        self.tdb = TempDB()
        with self.tdb.session() as db:
            seed_small(db)
        app = create_app(Settings(self.tdb.url, "dev_header", env="test"), engine=self.tdb.engine)
        self.client = TestClient(app, raise_server_exceptions=False, headers=HEADERS)

    def tearDown(self):
        self.client.close(); self.tdb.close()

    def test_a_failed_commit_is_reported_to_the_client_and_nothing_is_saved(self):
        """If the database cannot save the change, the client must be told (500) instead of receiving a success
        response and silently losing the data."""
        with mock.patch.object(Session, "commit", side_effect=RuntimeError("disk full")):
            r = self.client.patch("/api/v1/students/S0006", json={"attendance": 71.0})
        self.assertEqual(r.status_code, 500, r.text)
        self.assertEqual(r.json()["error"], "InternalError")
        self.assertNotIn("disk full", r.text)                      # internals are not shown to the client
        with self.tdb.session() as db:
            self.assertEqual(db.get(Student, "S0006").attendance, 70.0)

    def test_a_successful_write_is_durable_before_the_response_is_returned(self):
        r = self.client.patch("/api/v1/students/S0006", json={"attendance": 71.0})
        self.assertEqual(r.status_code, 200)
        with self.tdb.session() as db:                              # a different connection sees it immediately
            self.assertEqual(db.get(Student, "S0006").attendance, 71.0)
