import unittest
from residential_review import place_notes,product_fit,review

class Page:
    rotation=0
    rect=type("Rect",(),{"width":500,"height":300})()
    def get_text(self,fmt=""):
        return [(10,20,60,36,"门"),(20,21,58,35,"窗")] if fmt else "门窗"

class TestReview(unittest.TestCase):
    def test_review(self):
        d=review(Page(),{"门":"门","墙":"墙"},40)
        self.assertEqual(d["缺项"],["墙"])
        self.assertEqual(d["交叠"],[[0,1]])
        self.assertLess(d["得分"],60)

    def test_rotation(self):
        p=Page()
        p.rotation=90
        p.rect=type("Rot",(),{"width":300,"height":500})()
        self.assertEqual(review(p,{"门":"门"}),review(Page(),{"门":"门"}))

    def test_move(self):
        items=[(a,(0,0),(5,5),(0,0,15,5)) for a in "ab"]
        self.assertEqual(place_notes(items,lambda r:r[0]>=5,5)["b"],(10,0,15,5))
        with self.assertRaises(ValueError):
            place_notes(items,lambda r:False)

    def test_product(self):
        def match(v):
            return product_fit("X",12,6,v,{("X",12):(5,8)},"合成数据")
        self.assertTrue(match(None)["仅静态"])
        self.assertTrue(match(1)["匹配"])
        self.assertFalse(match(2)["匹配"])

if __name__=="__main__":
    unittest.main()
