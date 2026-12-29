import unittest
from shapely.geometry import box
from architect_review import access, rhythm, hierarchy, mask, adjudicate

class TestReview(unittest.TestCase):
    def test_floors(self):
        row=[(2,2,3),(12,2,3)]
        self.assertFalse(rhythm([row,row],10,0)[2])
        self.assertTrue(rhythm([row,[(3,2,3),row[1]]],10,0)[2])

    def test_room(self):
        z={"a":box(0,0,1,2)}
        self.assertEqual(access(z,{"b":box(1,0,2,1)},box(0,0,2,2))["a"],(True,[]))
        self.assertEqual(access(z,{"b":box(.5,0,2,1)},box(0,0,2,1))["a"],(False,["b"]))
        self.assertFalse(hierarchy([3,1,2]))

    def test_blind(self):
        p,k=mask({"A":b"x","B":b"y"})
        self.assertEqual(set(p),set(k))
        def r(n):return {a:(v[1],{"x":n},"e") for a,v in k.items()}
        w={"x":1}
        for q in [{"j":r(20)},{"j":r(20),"a":r(31)},{"j":r(20),"l":{}}]:
            with self.assertRaises(ValueError):adjudicate(k,q,w,"a")
        self.assertIsNone(adjudicate(k,{"j":r(20),"l":r(30)},w,"a")["A"][1])
        self.assertEqual(adjudicate(k,{"j":r(92),"l":r(94)},w,"a")["B"][1],92)
if __name__=="__main__":unittest.main()
