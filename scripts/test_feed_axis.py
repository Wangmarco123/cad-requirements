import unittest
from feed_axis import calculate


class FeedTest(unittest.TestCase):
    args = ("Y", "Y", "Y", "motor_encoder", 600, 2400, .002, 8, 2, 40, 80)

    def test_units(self):
        self.assertEqual(calculate(*self.args), dict(feed_hz=5000, rapid_hz=20000,
                         screw_rpm=300, motor_rpm=600, commands_per_motor_rev=2000,
                         acceleration_m_s2=1, inertia_force_N=80))

    def test_invalid(self):
        for i, value in enumerate(("", "X", "Z", "table", 3000, 0, -1,
                                   float("nan"), False, 0, float("inf"))):
            with self.subTest(i=i), self.assertRaises(ValueError):
                calculate(*self.args[:i], value, *self.args[i+1:])
