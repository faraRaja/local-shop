import unittest

from items import ItemError, ItemService, _parse_price


class ItemTests(unittest.TestCase):
    def setUp(self):
        self.items = ItemService(":memory:")
        self.addCleanup(self.items.close)
        self.mug = self.items.create_item("Coffee Mug", 1299, "Blue ceramic")
        self.shirt = self.items.create_item("Shirt", 2500, "100% cotton")

    def names(self, text):
        return [item["name"] for item in self.items.search_items(text)]

    def test_get_item(self):
        self.assertEqual(self.items.get_item(self.mug["id"]), self.mug)

    def test_missing_item_rejected_everywhere(self):
        for action in [
            lambda: self.items.get_item(999),
            lambda: self.items.update_item(999, name="X"),
            lambda: self.items.delete_item(999),
            lambda: self.items.add_to_cart("alice", 999),
        ]:
            with self.assertRaises(ItemError):
                action()

    def test_update_changes_only_given_fields(self):
        self.items.update_item(self.mug["id"], price_cents=999)
        self.assertEqual(
            self.items.get_item(self.mug["id"]), {**self.mug, "price_cents": 999}
        )

    def test_invalid_values_rejected(self):
        for changes in [{"name": " "}, {"price_cents": -1}, {"price_cents": 9.99}]:
            with self.subTest(changes), self.assertRaises(ItemError):
                self.items.update_item(self.mug["id"], **changes)
        self.assertEqual(self.items.get_item(self.mug["id"]), self.mug)

    def test_search(self):
        self.assertEqual(self.names("mug"), ["Coffee Mug"])
        self.assertEqual(self.names("COTTON"), ["Shirt"])
        self.assertEqual(self.names("100%"), ["Shirt"])
        self.assertEqual(self.names("_"), [])
        self.assertEqual(self.names(""), ["Coffee Mug", "Shirt"])

    def test_add_to_cart_adds_up_and_is_separate_per_user(self):
        self.items.add_to_cart("alice", self.mug["id"])
        self.items.add_to_cart("Alice", self.mug["id"], 2)
        self.assertEqual(self.items.get_cart("alice"), [{**self.mug, "quantity": 3}])
        self.assertEqual(self.items.get_cart("bob"), [])

    def test_bad_quantity_rejected(self):
        for quantity in (0, -1, 1.5):
            with self.subTest(quantity), self.assertRaises(ItemError):
                self.items.add_to_cart("alice", self.mug["id"], quantity)

    def test_delete_removes_item_from_carts(self):
        self.items.add_to_cart("alice", self.mug["id"])
        self.items.delete_item(self.mug["id"])
        self.assertEqual(self.names("mug"), [])
        self.assertEqual(self.items.get_cart("alice"), [])

    def test_parse_price(self):
        self.assertEqual(_parse_price("$19.99"), 1999)
        for text in ("abc", "1.999", "", "nan", "inf"):
            with self.subTest(text), self.assertRaises(ItemError):
                _parse_price(text)


if __name__ == "__main__":
    unittest.main()
