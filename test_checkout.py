import os
import tempfile
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

from checkout import (
    AWAITING_PAYMENT, BANK_LINK, COD, PAID, PAYMENT_DECLINED, PLACED,
    CheckoutService, OrderError, start_fake_bank,
)


class CheckoutTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db_path = os.path.join(folder.name, "test.db")
        self.shop = CheckoutService(self.db_path)
        self.addCleanup(self.shop.close)
        self.mug = self.shop.items.create_item("Mug", 1299)["id"]
        self.pen = self.shop.items.create_item("Pen", 150)["id"]
        self.shop.items.add_to_cart("alice", self.mug, 2)
        self.shop.items.add_to_cart("alice", self.pen)

    def cart(self):
        return {i["id"]: i["quantity"] for i in self.shop.items.get_cart("alice")}

    def pay_by_link(self):
        order = self.shop.checkout("alice", "1 Main St", BANK_LINK)
        return order, order["payment_link"].rsplit("/", 1)[1]

    def test_cod_places_order_and_empties_cart(self):
        self.shop.items.add_to_cart("bob", self.pen)
        order = self.shop.checkout("alice", "1 Main St", COD)
        self.assertEqual(order["status"], PLACED)
        self.assertEqual(order["total_cents"], 2748)
        self.assertIsNone(order["payment_link"])
        self.assertEqual(self.cart(), {})
        self.assertEqual(len(self.shop.items.get_cart("bob")), 1)
        self.assertEqual(self.shop.get_orders("alice"), [order])
        self.assertEqual(self.shop.get_orders("bob"), [])

    def test_bad_checkout_rejected_and_cart_kept(self):
        for address, method in [(" ", COD), ("1 Main St", "card")]:
            with self.subTest(method), self.assertRaises(OrderError):
                self.shop.checkout("alice", address, method)
        self.assertEqual(self.cart(), {self.mug: 2, self.pen: 1})

    def test_empty_cart_rejected(self):
        self.shop.checkout("alice", "1 Main St", COD)
        with self.assertRaises(OrderError):
            self.shop.checkout("alice", "1 Main St", COD)
        self.assertEqual(len(self.shop.get_orders("alice")), 1)

    def test_order_keeps_price_after_item_changes(self):
        order = self.shop.checkout("alice", "1 Main St", COD)
        self.shop.items.update_item(self.mug, price_cents=1)
        self.shop.items.delete_item(self.pen)
        self.assertEqual(self.shop.get_orders("alice"), [order])

    def test_approved_payment_works_once(self):
        order, token = self.pay_by_link()
        self.assertEqual(order["status"], AWAITING_PAYMENT)
        self.assertEqual(self.shop.complete_payment(token, True)["status"], PAID)
        with self.assertRaises(OrderError):
            self.shop.complete_payment(token, False)
        self.assertEqual(self.shop.get_orders("alice")[0]["status"], PAID)
        self.assertEqual(self.cart(), {})

    def test_declined_payment_restores_cart(self):
        _, token = self.pay_by_link()
        self.shop.items.add_to_cart("alice", self.mug)
        self.shop.items.delete_item(self.pen)
        order = self.shop.complete_payment(token, False)
        self.assertEqual(order["status"], PAYMENT_DECLINED)
        self.assertEqual(self.cart(), {self.mug: 3})

    def test_unknown_token_rejected(self):
        with self.assertRaises(OrderError):
            self.shop.complete_payment("made-up", True)

    def test_fake_bank_page(self):
        bank = start_fake_bank(self.db_path, port=0)  # 0 = any free port
        self.addCleanup(bank.server_close)
        self.addCleanup(bank.shutdown)
        self.shop.bank_url = f"http://127.0.0.1:{bank.server_port}"
        link = self.shop.checkout("alice", "1 Main St", BANK_LINK)["payment_link"]

        # Just opening the link must not pay.
        with urlopen(link) as page:
            self.assertIn("$27.48", page.read().decode())
        self.assertEqual(self.shop.get_orders("alice")[0]["status"], AWAITING_PAYMENT)

        with urlopen(link, data=b"decision=approve") as page:
            self.assertIn("Payment approved", page.read().decode())
        self.assertEqual(self.shop.get_orders("alice")[0]["status"], PAID)

        for url, code in [(link, 400), (self.shop.bank_url + "/other", 404)]:
            with self.assertRaises(HTTPError) as caught:
                urlopen(url)
            self.assertEqual(caught.exception.code, code)
            caught.exception.close()


if __name__ == "__main__":
    unittest.main()
