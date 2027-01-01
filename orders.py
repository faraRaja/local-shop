"""Orders: generate an order from a user's cart and look orders up.

Payment is handled in checkout.py, which uses this service.
"""

import secrets

from items import ItemService

# Payment methods
COD = "cod"
BANK_LINK = "bank_link"

# Order statuses
PLACED = "placed"  # cash on delivery: pay when it arrives
AWAITING_PAYMENT = "awaiting_payment"
PAID = "paid"
PAYMENT_DECLINED = "payment_declined"


class OrderError(Exception):
    """A problem that is safe to show to the user."""


class OrderService:
    def __init__(self, db_path="users.db"):
        self.items = ItemService(db_path)
        self.db = self.items.db  # one connection, so an order is all-or-nothing
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS orders (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                username       TEXT NOT NULL COLLATE NOCASE,
                address        TEXT NOT NULL,
                payment_method TEXT NOT NULL,
                status         TEXT NOT NULL,
                total_cents    INTEGER NOT NULL,
                payment_token  TEXT UNIQUE,
                created_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            -- Name and price are copied, so later item changes don't alter orders.
            CREATE TABLE IF NOT EXISTS order_items (
                order_id    INTEGER NOT NULL REFERENCES orders(id),
                item_id     INTEGER NOT NULL,
                name        TEXT NOT NULL,
                price_cents INTEGER NOT NULL,
                quantity    INTEGER NOT NULL,
                PRIMARY KEY (order_id, item_id)
            );
            """
        )

    def close(self):
        self.items.close()

    def generate_order(self, username, address, payment_method=COD):
        """Turn the user's cart into an order, empty the cart, return the order.

        Pass the username of someone who has already logged in.
        """
        username, address = username.strip(), address.strip()
        if not address:
            raise OrderError("A delivery address is required.")
        if payment_method == COD:
            status, token = PLACED, None
        elif payment_method == BANK_LINK:
            status, token = AWAITING_PAYMENT, secrets.token_urlsafe(32)
        else:
            raise OrderError(f"Payment method must be '{COD}' or '{BANK_LINK}'.")

        with self.db:
            # Lock first, so the same cart can't be ordered twice at once.
            self.db.execute("BEGIN IMMEDIATE")
            cart = self.items.get_cart(username)
            if not cart:
                raise OrderError("Your cart is empty.")
            total = sum(item["price_cents"] * item["quantity"] for item in cart)
            order_id = self.db.execute(
                "INSERT INTO orders (username, address, payment_method, status,"
                " total_cents, payment_token) VALUES (?, ?, ?, ?, ?, ?)",
                (username, address, payment_method, status, total, token),
            ).lastrowid
            self.db.executemany(
                "INSERT INTO order_items VALUES (?, ?, ?, ?, ?)",
                [
                    (order_id, i["id"], i["name"], i["price_cents"], i["quantity"])
                    for i in cart
                ],
            )
            self.db.execute("DELETE FROM cart_items WHERE username = ?", (username,))
        return self.get_order(order_id)

    def get_order(self, order_id):
        """Return one order as a dict, including its items."""
        row = self.db.execute(
            "SELECT * FROM orders WHERE id = ?", (order_id,)
        ).fetchone()
        if row is None:
            raise OrderError(f"Order {order_id} was not found.")
        items = self.db.execute(
            "SELECT item_id, name, price_cents, quantity FROM order_items"
            " WHERE order_id = ? ORDER BY name, item_id",
            (order_id,),
        )
        return {**dict(row), "items": [dict(item) for item in items]}

    def get_orders(self, username):
        """Return all of a user's orders, newest first."""
        rows = self.db.execute(
            "SELECT id FROM orders WHERE username = ? ORDER BY id DESC",
            (username.strip(),),
        ).fetchall()
        return [self.get_order(row["id"]) for row in rows]
