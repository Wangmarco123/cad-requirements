import unittest
from vbelt import audit

# Synthetic arithmetic fixture, not a rating table.
S = dict(type="ordinary_v", section="test", basis="required", required=2,
         rated=4, service=1.5, rpm=1100, small=100, large=200, length=1500,
         base_kw=1, delta_kw=0, wrap_factor=1, length_factor=1, mass=.12,
         belts=3, limit=3, small_slots=3, large_slots=3, pitch=16, edge=9,
         rim=50, hub=60, key=45, seat=64, verified=True, rating_source="test",
         service_source="test", basis_source="test")


class Belt(unittest.TestCase):
    def test_boundary(self):
        r = audit(S)
        self.assertFalse(r["issues"])
        self.assertEqual(r["minimum"], 3)
        self.assertFalse(r["rated_covered"])
        self.assertEqual(audit(dict(S, required=2.00001))["minimum"], 4)

    def test_basis(self):
        self.assertEqual(audit(dict(S, basis="rated"))["minimum"], 6)
        self.assertEqual(audit(dict(S, peak=2.4))["minimum"], 4)
        self.assertTrue(audit(dict(S, peak=2.4))["issues"])

    def test_drawing(self):
        for k, v in dict(key=65, hub=80, small_slots=2, large_slots=2,
                         rim=49, limit=2, verified=False, rpm=8000).items():
            self.assertTrue(audit(dict(S, **{k:v}))["issues"], k)

    def test_bad(self):
        for k, v in dict(belts=True, type="timing", basis="auto", required=0,
                         length=10, edge=float("nan"), rating_source=" ",
                         rpm=-1, service=float("inf"), wrap_factor=2).items():
            with self.assertRaises(ValueError, msg=k):
                audit(dict(S, **{k:v}))

    def test_force(self):
        r = audit(dict(S, peak=3))
        self.assertGreater(r["governing"]["shaft_N"], r["operating"]["shaft_N"])
        self.assertAlmostEqual(r["speed_ms"], 5.75959, places=4)
        self.assertTrue(120 < r["wrap_deg"] < 180)

    def test_optional_cap(self):
        x = dict(S, belts=5, large_slots=5, small_slots=5, rim=82)
        del x["limit"]
        self.assertFalse(audit(x)["issues"])
