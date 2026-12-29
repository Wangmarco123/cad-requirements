import unittest
from grading import check


class TestGrade(unittest.TestCase):
    def test_network(self):
        args = [(180, 120), (360, 240), 1, 500]
        a = ("P", "Q", 2, 1.8, "坡", 10, 2)
        b = ("Q", "R", 1.8, 1.5, "阶", 2, .15)
        self.assertEqual(check(*args, [a,b])["R"], 1.5)
        for row in [("Q","R",2,1.7,"阶",2,.15), b[:5]+(1.5,.2),
                    a[:5]+(9,2), a[:5]+(10,float("nan")),
                    ("M","N",0,1,"坡",10,10)]:
            with self.assertRaises(ValueError):
                check(*args, [a,row])
        for i, val in enumerate([(180, 100), (360, 260), 0, 200]):
            with self.assertRaises(ValueError):
                check(*(args[:i]+[val]+args[i+1:]), [a])


if __name__ == "__main__":
    unittest.main()
