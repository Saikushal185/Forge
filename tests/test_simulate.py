import unittest

from backend.simulate import (CAPACITY, DELIVERY, PEDAL, PROMISED, catalog, compare,
                      day, orders_for, simulate)


class FactoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.bom, cls.vendors = catalog()
        cls.stock = {p: 500 for parts in cls.bom.values() for p in parts}
        cls.stock[PEDAL] = 40
        cls.orders = orders_for(42)

    def test_catalog(self):
        self.assertEqual(len(self.bom), 5)
        self.assertEqual(len(self.stock), 20)
        self.assertTrue(all(parts[PEDAL] == 1 for parts in self.bom.values()))
        self.assertEqual({v["vendor"] for v in self.vendors}, {1506, 1658})

    def test_repeatable_no_delay(self):
        a = simulate(self.bom, self.orders, self.stock, 0)
        b = simulate(self.bom, orders_for(42), self.stock, 0)
        self.assertEqual(a, b)
        self.assertFalse(any(r["slipped"] for r in compare(self.orders, a[0], b[0])))

    def test_five_day_delay(self):
        base, _ = simulate(self.bom, self.orders, self.stock, 0)
        late, days = simulate(self.bom, self.orders, self.stock, 5)
        impact = compare(self.orders, base, late)
        self.assertEqual(sum(r["newly_late"] for r in impact), 38)
        self.assertEqual([r["date"] for r in days if r["pedals_received"]], [day(PROMISED+5)])
        self.assertEqual(sum(r["blocked_part"] == PEDAL for r in days), 5)

    def test_existing_lateness(self):
        rows = compare([dict(order="a", due=day(1))], {"a": day(2)}, {"a": day(3)})
        self.assertTrue(rows[0]["slipped"])
        self.assertFalse(rows[0]["newly_late"])
        self.assertEqual(rows[0]["added_late_days"], 1)

    def test_capacity_and_balance(self):
        for seed in range(20):
            orders = orders_for(seed)
            done, days = simulate(self.bom, orders, self.stock, seed)
            self.assertEqual(len(done), 50)
            self.assertEqual(sum(d["bikes_built"] for d in days), sum(o["units"] for o in orders))
            balance = 40
            for d in days:
                self.assertLessEqual(d["bikes_built"], CAPACITY)
                balance += d["pedals_received"] - d["bikes_built"]
                self.assertEqual(balance, d["pedals_remaining"])
                self.assertGreaterEqual(balance, 0)
            self.assertEqual(balance, 40 + DELIVERY - sum(o["units"] for o in orders))
