import unittest, tempfile, base64
from app import create_application, ApiError
from handover.accounts import authenticate


class DeskTests(unittest.TestCase):
    def test_roles_and_totals(self):
        with tempfile.TemporaryDirectory() as d:
            app = create_application(d + "/test.db", True)
            data = app("GET", "/api/snapshot", {}, None, "employee")
            self.assertEqual(sum(r["total"] for r in data["dashboard"]["sites"]), 315)
            with self.assertRaises(ApiError):
                app("POST", "/api/import/commit", {}, {}, "employee")
            url = "/api/orders/WO-1042"
            with self.assertRaises(ApiError):
                app("POST", url, {}, dict(patch={"status": "Closed"}), "employee")
            app(
                "POST",
                url,
                {},
                dict(patch={"note": "Waiting"}, expected_version=1, actor="supervisor"),
                "employee",
            )
            self.assertEqual(
                app("GET", "/api/history", {"id": ["WO-1042"]}, None)["events"][0][
                    "actor"
                ],
                "employee",
            )

    def test_login(self):
        auth = "Basic " + base64.b64encode(b"employee:test").decode()
        self.assertIsNone(authenticate(auth, {"employee": "wrong"}))
        self.assertEqual(authenticate(auth, {"employee": "test"}), "employee")
