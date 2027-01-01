import unittest

from orders import COD, PLACED, OrderError, OrderService


class OrderTests(unittest.TestCase):
    def setUp(self):
        self.orders = OrderService(":memory:")
        self.addCleanup(self.orders.close)
        self.mug = self.orders.items.create_item("Mug", 1299)["id"]

    def order(self, quantity=1):
        self.orders.items.add_to_cart("alice", self.mug, quantity)
        return self.orders.generate_order("alice", "1 Main St")

    def test_generate_order(self):
        order = self.order(quantity=2)
        self.assertEqual(order["username"], "alice")
        self.assertEqual(order["address"], "1 Main St")
        self.assertEqual(order["payment_method"], COD)
        self.assertEqual(order["status"], PLACED)
        self.assertEqual(order["total_cents"], 2598)
        self.assertEqual(
            order["items"],
            [{"item_id": self.mug, "name": "Mug", "price_cents": 1299, "quantity": 2}],
        )
        self.assertEqual(self.orders.items.get_cart("alice"), [])

    def test_empty_cart_rejected(self):
        with self.assertRaises(OrderError):
            self.orders.generate_order("alice", "1 Main St")
        self.assertEqual(self.orders.get_orders("alice"), [])

    def test_lookup(self):
        first, second = self.order(), self.order()
        self.assertEqual(self.orders.get_order(first["id"]), first)
        self.assertEqual(self.orders.get_orders("alice"), [second, first])
        with self.assertRaises(OrderError):
            self.orders.get_order(999)


if __name__ == "__main__":
    unittest.main()
