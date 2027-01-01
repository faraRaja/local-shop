"""Items and shopping cart: create, get, update, search, delete, add to cart.

Uses only the Python standard library. Run `python3 items.py` for a menu.
Prices are whole cents (1999 = $19.99) to avoid rounding errors.
"""

import getpass
import sqlite3
from decimal import Decimal, InvalidOperation

from auth import AuthService


class ItemError(Exception):
    """A problem that is safe to show to the user."""


def _check_name(name):
    name = name.strip()
    if not name:
        raise ItemError("Name is required.")
    return name


def _check_price(price_cents):
    if not isinstance(price_cents, int) or price_cents < 0:
        raise ItemError("Price must be a whole number of cents, 0 or more.")
    return price_cents


class ItemService:
    def __init__(self, db_path="users.db"):
        self.db = sqlite3.connect(db_path)
        self.db.row_factory = sqlite3.Row
        # Needed for deleted items to be removed from carts automatically.
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS items (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                name        TEXT NOT NULL,
                description TEXT NOT NULL,
                price_cents INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS cart_items (
                username TEXT NOT NULL COLLATE NOCASE,
                item_id  INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
                quantity INTEGER NOT NULL,
                PRIMARY KEY (username, item_id)
            );
            """
        )

    def close(self):
        self.db.close()

    def create_item(self, name, price_cents, description=""):
        """Add an item and return it."""
        values = (_check_name(name), description.strip(), _check_price(price_cents))
        with self.db:
            cursor = self.db.execute(
                "INSERT INTO items (name, description, price_cents) VALUES (?, ?, ?)",
                values,
            )
        return self.get_item(cursor.lastrowid)

    def get_item(self, item_id):
        """Return one item as a dict."""
        row = self.db.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            raise ItemError(f"Item {item_id} was not found.")
        return dict(row)

    def update_item(self, item_id, name=None, price_cents=None, description=None):
        """Change only the fields that are given, and return the updated item."""
        item = self.get_item(item_id)
        if name is not None:
            item["name"] = _check_name(name)
        if price_cents is not None:
            item["price_cents"] = _check_price(price_cents)
        if description is not None:
            item["description"] = description.strip()
        with self.db:
            self.db.execute(
                "UPDATE items SET name = :name, description = :description,"
                " price_cents = :price_cents WHERE id = :id",
                item,
            )
        return item

    def search_items(self, text=""):
        """Return items whose name or description contains the text."""
        # Treat % and _ as ordinary characters rather than wildcards.
        text = text.strip()
        for char in "\\%_":
            text = text.replace(char, "\\" + char)
        pattern = f"%{text}%"
        rows = self.db.execute(
            "SELECT * FROM items WHERE name LIKE ? ESCAPE '\\'"
            " OR description LIKE ? ESCAPE '\\' ORDER BY name, id",
            (pattern, pattern),
        )
        return [dict(row) for row in rows]

    def delete_item(self, item_id):
        """Delete an item, which also removes it from every cart."""
        with self.db:
            deleted = self.db.execute("DELETE FROM items WHERE id = ?", (item_id,))
        if not deleted.rowcount:
            raise ItemError(f"Item {item_id} was not found.")

    def add_to_cart(self, username, item_id, quantity=1):
        """Add an item to a user's cart. Adding it again raises the quantity.

        Pass the username of someone who has already logged in.
        """
        username = username.strip()
        if not username:
            raise ItemError("Username is required.")
        if not isinstance(quantity, int) or quantity < 1:
            raise ItemError("Quantity must be a whole number, 1 or more.")
        self.get_item(item_id)  # raises ItemError if it doesn't exist
        with self.db:
            self.db.execute(
                "INSERT INTO cart_items (username, item_id, quantity) VALUES (?, ?, ?)"
                " ON CONFLICT (username, item_id)"
                " DO UPDATE SET quantity = quantity + excluded.quantity",
                (username, item_id, quantity),
            )

    def get_cart(self, username):
        """Return the items in a user's cart, each with its quantity."""
        rows = self.db.execute(
            "SELECT items.*, cart_items.quantity FROM cart_items"
            " JOIN items ON items.id = cart_items.item_id"
            " WHERE username = ? ORDER BY items.name, items.id",
            (username.strip(),),
        )
        return [dict(row) for row in rows]


def _format_price(cents):
    return f"${cents // 100}.{cents % 100:02d}"


def _parse_price(text):
    """Turn '19.99' into 1999."""
    try:
        cents = Decimal(text.strip().lstrip("$")) * 100
        if cents != int(cents):
            raise ValueError
    except (InvalidOperation, ValueError, OverflowError):
        raise ItemError("Enter a price like 19.99.") from None
    return int(cents)


def _ask_number(prompt):
    try:
        return int(input(prompt))
    except ValueError:
        raise ItemError("Please enter a whole number.") from None


def _show(item):
    print(f"[{item['id']}] {item['name']} - {_format_price(item['price_cents'])}"
          f"  {item['description']}")


def _show_cart(items, username):
    cart = items.get_cart(username)
    print(f"\nCart for {username}:")
    for item in cart:
        print(f"  {item['quantity']} x {item['name']}"
              f" @ {_format_price(item['price_cents'])}")
    total = sum(item["quantity"] * item["price_cents"] for item in cart)
    print(f"  Total: {_format_price(total)}")


def main():
    auth, items = AuthService(), ItemService()
    username = None  # set after the first successful login
    while True:
        print("\n1) Create item  2) Get item by id  3) Update item  4) Search items"
              "\n5) Delete item  6) Add to cart  7) Quit")
        choice = input("Choose: ").strip()
        try:
            if choice == "1":
                name = input("Name: ")
                price = _parse_price(input("Price: "))
                _show(items.create_item(name, price, input("Description: ")))
            elif choice == "2":
                _show(items.get_item(_ask_number("Item id: ")))
            elif choice == "3":
                item_id = _ask_number("Item id: ")
                _show(items.get_item(item_id))
                print("Press Enter to keep the current value.")
                name = input("New name: ") or None
                price = input("New price: ")
                description = input("New description: ") or None
                _show(items.update_item(
                    item_id, name, _parse_price(price) if price else None, description
                ))
            elif choice == "4":
                found = items.search_items(input("Search for (Enter for all): "))
                for item in found:
                    _show(item)
                if not found:
                    print("No items found.")
            elif choice == "5":
                item_id = _ask_number("Item id: ")
                _show(items.get_item(item_id))
                if input("Delete this item? (y/n): ").strip().lower() == "y":
                    items.delete_item(item_id)
                    print("Item deleted.")
            elif choice == "6":
                if username is None:
                    name = input("Username: ").strip()
                    if not auth.login(name, getpass.getpass("Password: ")):
                        raise ItemError("Wrong username or password.")
                    username = name
                item_id = _ask_number("Item id: ")
                items.add_to_cart(username, item_id, _ask_number("Quantity: "))
                _show_cart(items, username)
            elif choice == "7":
                break
            else:
                print("Please enter a number from 1 to 7.")
        except ItemError as error:
            print(f"Error: {error}")
        except OverflowError:
            print("Error: That number is too large.")
    items.close()
    auth.close()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print()
