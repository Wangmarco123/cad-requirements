import unittest
from bore_inventory import compare


class BoreReview(unittest.TestCase):
    def test_endpoint_position_and_uniqueness(self):
        a = dict(axis="Z", u=1, v=-2, diameter=8, start=-3, end=0)
        b = dict(a, diameter=5, start=-9, end=-3)
        self.assertFalse(compare([a, b], [b, a], 0))
        for changed in (dict(a, axis="X"), dict(a, u=-1), dict(a, diameter=9),
                        dict(a, start=-4), dict(a, end=.01)):
            self.assertTrue(compare([a, b], [changed, b], .001))
        for actual in ([a], [a, a, b], [a, b, dict(b, u=10)]):
            self.assertTrue(compare([a, b], actual, 0))
        self.assertFalse(compare([a], [dict(a, end=.125)], .125))
        for bad in (dict(a, u=float("nan")), dict(a, start=1), dict(a, diameter=0)):
            with self.assertRaises(ValueError):
                compare([a], [bad], 0)


if __name__ == "__main__":
    unittest.main()
