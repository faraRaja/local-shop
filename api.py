"""JSON API over the auth, items, orders and checkout services.

server.js starts this for you, and it then only accepts connections from this
computer. In Docker it runs by itself, set up by the variables in
backend.Dockerfile.
"""

import json
import os
import re
import secrets
import signal
import sys
import threading
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from auth import AuthError, AuthService
from checkout import CheckoutService, start_fake_bank
from items import ItemError, _parse_price
from orders import OrderError

MAX_BODY = 100_000


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class Sessions:
    """Who is logged in. Kept in memory, so a restart logs everyone out."""

    def __init__(self):
        self._users = {}
        self._lock = threading.Lock()

    def start(self, username):
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._users[token] = username
        return token

    def get(self, token):
        return self._users.get(token)

    def end(self, token):
        with self._lock:
            self._users.pop(token, None)

    def end_all_for(self, username):
        with self._lock:
            self._users = {
                token: name
                for token, name in self._users.items()
                if name.lower() != username.lower()
            }


def _text(body, key, default=None):
    value = body.get(key, default)
    if not isinstance(value, str):
        raise ApiError(400, f"'{key}' is required.")
    return value


def _whole_number(body, key):
    value = body.get(key)
    if type(value) is not int:
        raise ApiError(400, f"'{key}' must be a whole number.")
    return value


class Api:
    """Handles one request. Each method returns the data to send back."""

    def __init__(self, db_path, bank_url, sessions, token):
        self.auth = AuthService(db_path)
        self.shop = CheckoutService(db_path, bank_url)
        self.sessions = sessions
        self.token = token
        self.username = sessions.get(token)
        self.new_cookie = None  # set to change the browser's session cookie

    def close(self):
        self.auth.close()
        self.shop.close()

    # --- Accounts ---

    def register(self, body, query):
        username = _text(body, "username").strip()
        self.auth.create_user(username, _text(body, "email"), _text(body, "password"))
        return self._start_session(username)

    def login(self, body, query):
        username = _text(body, "username").strip()
        if not self.auth.login(username, _text(body, "password")):
            raise ApiError(401, "Wrong username or password.")
        return self._start_session(username)

    def _start_session(self, username):
        self.sessions.end(self.token)
        self.new_cookie = self.sessions.start(username)
        return {"username": username}

    def logout(self, body, query):
        self.sessions.end(self.token)
        self.new_cookie = ""
        return {}

    def me(self, body, query):
        return {"username": self.username}

    def forgot(self, body, query):
        self.auth.forgot_password(_text(body, "username"))
        return {}

    def reset(self, body, query):
        username = self.auth.reset_password(
            _text(body, "code"), _text(body, "password")
        )
        self.sessions.end_all_for(username)
        return {}

    # --- Items ---

    def search_items(self, body, query):
        return self.shop.items.search_items(query.get("search", [""])[0])

    def create_item(self, body, query):
        return self.shop.items.create_item(
            _text(body, "name"),
            _parse_price(_text(body, "price")),
            _text(body, "description", ""),
        )

    def get_item(self, body, query, item_id):
        return self.shop.items.get_item(item_id)

    def update_item(self, body, query, item_id):
        return self.shop.items.update_item(
            item_id,
            _text(body, "name"),
            _parse_price(_text(body, "price")),
            _text(body, "description", ""),
        )

    def delete_item(self, body, query, item_id):
        self.shop.items.delete_item(item_id)
        return {}

    # --- Cart, checkout and orders (always the logged-in user's own) ---

    def get_cart(self, body, query):
        return self.shop.items.get_cart(self.username)

    def add_to_cart(self, body, query):
        self.shop.items.add_to_cart(
            self.username, _whole_number(body, "item_id"), _whole_number(body, "quantity")
        )
        return self.get_cart(body, query)

    def checkout(self, body, query):
        return self.shop.checkout(
            self.username, _text(body, "address"), _text(body, "payment_method")
        )

    def get_orders(self, body, query):
        return self.shop.get_orders(self.username)


# (method, path, handler, login required)
ROUTES = [
    ("POST", r"/api/register", Api.register, False),
    ("POST", r"/api/login", Api.login, False),
    ("POST", r"/api/logout", Api.logout, False),
    ("GET", r"/api/me", Api.me, False),
    ("POST", r"/api/forgot", Api.forgot, False),
    ("POST", r"/api/reset", Api.reset, False),
    ("GET", r"/api/items", Api.search_items, True),
    ("POST", r"/api/items", Api.create_item, True),
    ("GET", r"/api/items/([0-9]{1,18})", Api.get_item, True),
    ("PUT", r"/api/items/([0-9]{1,18})", Api.update_item, True),
    ("DELETE", r"/api/items/([0-9]{1,18})", Api.delete_item, True),
    ("GET", r"/api/cart", Api.get_cart, True),
    ("POST", r"/api/cart", Api.add_to_cart, True),
    ("POST", r"/api/checkout", Api.checkout, True),
    ("GET", r"/api/orders", Api.get_orders, True),
]


def start_api(db_path="users.db", port=0, bank_port=0, host="127.0.0.1", bank_url=None):
    """Start the API and the fake bank in the background. Returns both servers.

    Port 0 means any free port. `bank_url` is the address browsers use for the
    bank, if it differs from where the bank runs (as it does in Docker).
    """
    bank = start_fake_bank(db_path, bank_port, host)
    bank_url = bank_url or f"http://127.0.0.1:{bank.server_port}"
    sessions = Sessions()

    class Handler(BaseHTTPRequestHandler):
        def _handle(self):
            cookie = None
            try:
                status, data, cookie = self._run()
            except ApiError as error:
                status, data = error.status, {"error": str(error)}
            except (AuthError, ItemError, OrderError) as error:
                status, data = 400, {"error": str(error)}
            except OverflowError:
                status, data = 400, {"error": "That number is too large."}

            payload = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            if cookie is not None:
                expire = "" if cookie else "; Max-Age=0"
                self.send_header(
                    "Set-Cookie",
                    f"session={cookie}; HttpOnly; SameSite=Strict; Path=/{expire}",
                )
            self.end_headers()
            self.wfile.write(payload)

        do_GET = do_POST = do_PUT = do_DELETE = _handle

        def _run(self):
            body = self._read_body()
            url = urlsplit(self.path)
            for method, pattern, action, needs_login in ROUTES:
                match = re.fullmatch(pattern, url.path)
                if method == self.command and match:
                    break
            else:
                raise ApiError(404, "Not found.")

            api = Api(db_path, bank_url, sessions, self._session_token())
            try:
                if needs_login and api.username is None:
                    raise ApiError(401, "Please log in.")
                ids = [int(value) for value in match.groups()]
                data = action(api, body, parse_qs(url.query), *ids)
                return 200, data, api.new_cookie
            finally:
                api.close()

        def _read_body(self):
            try:
                length = int(self.headers.get("Content-Length", 0))
            except ValueError:
                length = -1
            if not 0 <= length <= MAX_BODY:
                raise ApiError(400, "Request is too large or invalid.")
            raw = self.rfile.read(length)
            if self.command not in ("POST", "PUT"):
                return {}
            # Other websites can't send JSON here without the browser blocking it.
            if self.headers.get_content_type() != "application/json":
                raise ApiError(415, "Send JSON.")
            try:
                body = json.loads(raw)
            except ValueError:
                body = None
            if not isinstance(body, dict):
                raise ApiError(400, "Invalid JSON.")
            return body

        def _session_token(self):
            try:
                cookie = SimpleCookie(self.headers.get("Cookie", ""))
            except CookieError:
                return None
            return cookie["session"].value if "session" in cookie else None

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer((host, port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, bank


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *args: sys.exit(0))  # `docker stop`
    env = os.environ
    api_server, _ = start_api(
        db_path=env.get("SHOP_DB", "users.db"),
        port=int(env.get("API_PORT", 0)),
        bank_port=int(env.get("BANK_PORT", 0)),
        host=env.get("API_HOST", "127.0.0.1"),
        bank_url=env.get("BANK_URL"),
    )
    print(f"API ready on port {api_server.server_port}", flush=True)
    try:
        if "API_HOST" in env:
            threading.Event().wait()  # running by itself: stay up until stopped
        else:
            sys.stdin.read()  # ends when server.js stops, so nothing is left running
    except KeyboardInterrupt:
        pass
