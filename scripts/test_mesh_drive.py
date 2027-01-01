import unittest
from mesh_drive import check


class Mesh(unittest.TestCase):
    def test_limits(self):
        args = [25, 12, 60, .3, 96.59, (.01, .001), [-100, 0, 100],
                1, [1, 0, 1], .01, 500, 500]
        self.assertEqual(check(*args)[1], .3)
        check(*args[:-2])
        for i, bad in enumerate([0, 12.5, float("nan"), .304, 100, (-1, 0),
                                 [0, 0, 1], True, [.99, 0, 1], .011, 499, None]):
            with self.subTest(i=i), self.assertRaises(ValueError):
                check(*args[:i], bad, *args[i+1:])


if __name__ == "__main__":
    unittest.main()
