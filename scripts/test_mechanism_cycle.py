import unittest
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
import cv2
import numpy as np
import json
from dispatch import CAD,run
from mechanism_scan import extract
from mechanism_cycle import check


def fixture():
    p={"arm":{"role":"arm","branch":"R","radius":1,"z":[0,2]},
       "link":{"role":"rod","branch":"R","radius":1,"z":[4,6]},
       "block":{"role":"slider","branch":"R","size":[6,4],"z":[8,10]},
       "stop":{"role":"disk","xy":[50,20],"radius":.5,"z":[0,2]}}
    return {"rpm":30,"steps":360,"clearance":.2,"parts":p,"contacts":[],
            "branches":{"R":{"r":24,"L":80,"phase":0,"side":1}}}


class Tests(unittest.TestCase):
    def test_cycle(self):
        s=fixture()
        v=check(s)
        self.assertEqual(v['问题'],[])
        self.assertEqual(v['周期秒'],2)
        self.assertEqual(v['极位']['R']['范围'],[56,104])
        self.assertAlmostEqual(v['帧'][0][2]['R'][2],v['帧'][-1][2]['R'][2])
        s['parts']['stop']['xy']=[0,23]
        self.assertEqual(check(s)['问题'][0]['状态'],'接触或相交')
        s['parts']['stop']['z']=[12,14]
        self.assertFalse(check(s)['问题'])
        s['branches']['R']['L']=24
        with self.assertRaises(ValueError):check(s)

    def test_interval(self):
        s=fixture()
        s['steps']=36
        s['parts']['stop']['xy']=[25.6,0]
        s['clearance']=.05
        self.assertEqual(check(s)['问题'][0]['状态'],'区间待细分')
        s['steps']=3600
        self.assertEqual(check(s)['问题'],[])

    def test_dispatch(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'x.cycle.json'
            p.write_text(json.dumps(fixture()),'utf8')
            self.assertEqual(run(p,'')[CAD]['退出码'],0)
            p.write_text('{}','utf8')
            self.assertEqual(run(p,'')[CAD]['退出码'],1)

    def test_scan(self):
        img=np.full((600,960),255,np.uint8)
        for r in (8,35):cv2.circle(img,(180,170),r,0,3)
        cv2.line(img,(350,340),(630,340),0,4)
        cv2.rectangle(img,(460,327),(510,353),0,4)
        cv2.circle(img,(485,340),6,0,3)
        obs=extract(img)
        self.assertTrue(any(abs(q['x']-180)<4 and q['类型']=='轮轴或转动副' for q in obs))
        self.assertTrue(any(abs(q['x']-485)<5 and q['类型']=='移动副' for q in obs))
        self.assertEqual(extract(np.full_like(img,255)),[])


if __name__=='__main__':
    unittest.main()
