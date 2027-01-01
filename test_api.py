import contextlib
import io
import json
import os
import tempfile
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from api import start_api


class Browser:
    """A tiny client that remembers its session cookie."""

    def __init__(self, base_url):
        self.base_url = base_url
        self.cookie = ""

    def send(self, method, path, body=None, content_type="application/json"):
        """Return (status, data)."""
        request = Request(
            self.base_url + path,
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Cookie": self.cookie, "Content-Type": content_type},
        )
        try:
            response = urlopen(request)
        except HTTPError as error:
            response = error
        with response:
            if response.headers["Set-Cookie"]:
                self.cookie = response.headers["Set-Cookie"].split(";")[0]
            return response.status, json.loads(response.read())


class ApiTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for server in start_api(os.path.join(folder.name, "test.db")):
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            if not hasattr(self, "url"):
                self.url = f"http://127.0.0.1:{server.server_port}/api"
        self.alice = self.register("alice")

    def register(self, name):
        browser = Browser(self.url)
        status, _ = browser.send("POST", "/register", {
            "username": name, "email": f"{name}@example.com", "password": "old-password",
        })
        self.assertEqual(status, 200)
        return browser

    def add_mug_to_cart(self):
        _, mug = self.alice.send("POST", "/items", {"name": "Mug", "price": "12.99"})
        self.alice.send("POST", "/cart", {"item_id": mug["id"], "quantity": 2})
        return mug

    def test_login_and_logout(self):
        self.assertEqual(self.alice.send("GET", "/me")[1], {"username": "alice"})
        old_cookie = self.alice.cookie
        self.alice.send("POST", "/logout", {})
        self.alice.cookie = old_cookie  # the old session must be dead, not just forgotten
        self.assertEqual(self.alice.send("GET", "/me")[1], {"username": None})
        wrong = {"username": "alice", "password": "wrong-password"}
        self.assertEqual(self.alice.send("POST", "/login", wrong)[0], 401)
        right = {"username": "alice", "password": "old-password"}
        self.assertEqual(self.alice.send("POST", "/login", right)[0], 200)

    def test_shop_needs_login(self):
        visitor = Browser(self.url)
        for method, path, body in [
            ("GET", "/items", None), ("POST", "/items", {"name": "X", "price": "1"}),
            ("GET", "/items/1", None), ("PUT", "/items/1", {}),
            ("DELETE", "/items/1", None), ("GET", "/cart", None),
            ("POST", "/cart", {}), ("POST", "/checkout", {}), ("GET", "/orders", None),
        ]:
            with self.subTest(method + path):
                self.assertEqual(visitor.send(method, path, body)[0], 401)

    def test_password_reset_ends_old_sessions(self):
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            Browser(self.url).send("POST", "/forgot", {"username": "alice"})
        code = printed.getvalue().split("code is:\n")[1].split("\n")[0]
        status, _ = Browser(self.url).send(
            "POST", "/reset", {"code": code, "password": "new-password"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(self.alice.send("GET", "/cart")[0], 401)
        login = {"username": "alice", "password": "new-password"}
        self.assertEqual(self.alice.send("POST", "/login", login)[0], 200)

    def test_items(self):
        mug = self.add_mug_to_cart()
        path = f"/items/{mug['id']}"
        self.assertEqual(self.alice.send("GET", path), (200, mug))
        self.assertEqual(self.alice.send("GET", "/items?search=mu"), (200, [mug]))
        self.assertEqual(self.alice.send("GET", "/items?search=zzz"), (200, []))
        changes = {"name": "Big Mug", "price": "15", "description": "Blue"}
        _, updated = self.alice.send("PUT", path, changes)
        self.assertEqual((updated["name"], updated["price_cents"]), ("Big Mug", 1500))
        self.assertEqual(self.alice.send("DELETE", path)[0], 200)
        self.assertEqual(self.alice.send("GET", path)[0], 400)
        self.assertEqual(self.alice.send("GET", "/cart"), (200, []))

    def test_checkout_and_orders_are_private(self):
        self.add_mug_to_cart()
        bob = self.register("bob")
        body = {"address": "1 Main St", "payment_method": "bank_link"}
        self.assertEqual(bob.send("POST", "/checkout", body)[0], 400)  # empty cart
        _, order = self.alice.send("POST", "/checkout", body)
        self.assertEqual(order["total_cents"], 2598)
        with urlopen(order["payment_link"], data=b"decision=approve"):
            pass
        self.assertEqual(self.alice.send("GET", "/orders")[1][0]["status"], "paid")
        self.assertEqual(bob.send("GET", "/orders"), (200, []))

    def test_bad_requests_get_clear_errors(self):
        for method, path, body, expected in [
            ("POST", "/items", {"name": "X"}, 400),
            ("POST", "/items", {"name": "X", "price": "abc"}, 400),
            ("POST", "/items", {"name": "X", "price": "9" * 30}, 400),
            ("POST", "/items", ["not", "an", "object"], 400),
            ("POST", "/cart", {"item_id": "1", "quantity": 1}, 400),
            ("GET", "/nothing", None, 404),
        ]:
            with self.subTest(path=path, body=body):
                status, data = self.alice.send(method, path, body)
                self.assertEqual(status, expected)
                self.assertTrue(data["error"])
        form = self.alice.send("POST", "/logout", {}, "text/plain")
        self.assertEqual(form[0], 415)


if __name__ == "__main__":
    unittest.main()
