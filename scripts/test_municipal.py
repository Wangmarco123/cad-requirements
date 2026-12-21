import unittest
from municipal import audit, calculate


class Municipal(unittest.TestCase):
    def test_cases(self):
        cases = [
            ("图幅",[30,80,150,200],[400]),
            ("纵坡",[4,3,50],[-2]),
            ("坡面",[6,-5,10,2,-1],[5.8]),
            ("竖曲线",[-1,1,1000],[20,10,.05]),
            ("圆曲线",[90,10],[15.707963267949,10]),
            ("桥跨",[10,70,[20,40]],[0]),
            ("横断面",[9,[3.1,5.9]],[0]),
            ("视距",[35,40],[35,40]),
            ("竖向净距",[5,6],[-1])]
        for kind,args,expected in cases:
            row = dict(编号="A",类型=kind,依据="合成",参数=args,区间=[[x,x] for x in expected])
            self.assertFalse(audit([row])[1])
            row["区间"][-1] = [10000,11000]
            self.assertTrue(audit([row])[1])
            with self.assertRaises(ValueError):
                audit([row,row])

    def test_reject(self):
        for kind,args in [("圆曲线",[180,2]),("纵坡",[2,1,0]),
                          ("横断面",[5,[-1,6]]),("视距",[True,3]),
                          ("桥跨",[0,5,[]]),("图幅",[1,2,float("nan"),3])]:
            with self.assertRaises(ValueError):
                calculate(kind,args)
        with self.assertRaises(ValueError):
            audit([])


if __name__ == "__main__":
    unittest.main()
