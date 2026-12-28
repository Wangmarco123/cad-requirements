import json
import math
import unittest
from pathlib import Path
from course_drive import audit


class Course(unittest.TestCase):
    def setUp(self):
        self.p=json.loads((Path(__file__).resolve().parents[1]/'examples/course_drive.json').read_text('utf8'))

    def check_issue(self,key):
        self.assertIn(key,str(audit(self.p)['issues']))

    def test_result(self):
        r=audit(self.p)
        self.assertEqual(r['issues'],[])
        v=r['values']
        self.assertAlmostEqual(v['滚筒轴.Tout'],100)
        self.assertAlmostEqual(v['高速轴.Tout'],100/.98/.96/4)
        self.assertAlmostEqual(v['requiredKW'],math.pi/2/(.95*.99*.96*.98))
        self.assertAlmostEqual(v['gapMin.0'],.13)
        self.assertAlmostEqual(v['gapMax.0'],.30)

    def test_rating(self):
        self.p['rated']=1
        self.check_issue('额定功率不足')

    def test_power_not_rating(self):
        self.p['rated']=5
        self.assertFalse(audit(self.p)['issues'])

    def test_speed(self):
        self.p['rpm']=1300
        self.check_issue('速度超差')

    def test_eff(self):
        self.p['shafts'][0]['eta']=1.01
        with self.assertRaises(ValueError):audit(self.p)

    def test_gap(self):
        self.p['chains'][0]['allow']=[.15,.4]
        self.check_issue('极限间隙')

    def test_dip(self):
        self.p['bath']['wheels'].append([100,140,4,8])
        self.check_issue('无共同油位')

    def test_level(self):
        self.p['bath']['levels']=[25,29]
        self.check_issue('波动范围')

    def test_old(self):
        self.p['evidence']['assembly']['revision']='R0'
        self.check_issue('版本不符')

    def test_tooth(self):
        self.p['stages'][1]['teeth']=[21,84]
        self.check_issue('center.1 不符')

    def test_helical(self):
        self.p['stages'][1]['beta']=30
        self.assertAlmostEqual(audit(self.p)['values']['center.1'],100/math.cos(math.pi/6))

    def test_missing(self):
        del self.p['evidence']['report']['values']['电机.Pin']
        self.check_issue('漏项 电机.Pin')

    def test_side(self):
        r=self.p['evidence']['report']['values']
        r['高速轴.Tin']=r['高速轴.Tout']
        self.check_issue('高速轴.Tin 不符')

    def test_shift(self):
        self.p['stages'][1]['standard_external']=False
        with self.assertRaises(ValueError):audit(self.p)


if __name__=='__main__':
    unittest.main()
