import unittest,tempfile,math
from pathlib import Path
import ezdxf,cv2
import numpy as np
from atlas_auto import analyze,section,axes
from assembly_graph import graph,leader,categories
from scan_reducer import locate,scan


class Auto(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.doc=ezdxf.new('R2010',units=4)
        self.tokens=[(0,0,'序号'),(50,0,'名称'),(80,0,'数量'),(0,8,'1'),(50,8,'高速轴'),(80,8,'1'),(0,16,'2'),(50,16,'高速轴透盖'),(80,16,'2')]

    def hatch(self,style=0):
        h=self.doc.modelspace().add_hatch()
        h.dxf.hatch_style=style
        for a,b in [(0,20),(4,16),(8,12)]:
            h.paths.add_polyline_path([(a,a),(a,b),(b,b),(b,a)],is_closed=True)
        return h

    def test_nested(self):
        for style,area in enumerate((272,256,400)):
            self.assertEqual(section([self.hatch(style)],[])['union_area'],area)

    def test_wrong_void(self):
        r=dict(id='a',type='void',outer=[(9,9),(9,10),(10,10),(10,9)],source='合成',tol=0)
        self.assertTrue(section([self.hatch()],[r])['issues'])

    def test_missing_wall(self):
        r=dict(id='b',type='material',outer=[(1,1),(1,10),(3,10),(3,1)],source='合成',tol=.01)
        self.assertTrue(section([],[r])['issues'])
        self.assertFalse(section([self.hatch()],[r])['issues'])

    def test_duplicate(self):
        self.assertAlmostEqual(section([self.hatch(),self.hatch()],[])['overlap'],272)

    def test_angled(self):
        for angle in (0,30,61.75,90,123.3,179):
            a=math.radians(angle)
            def turn(x,y):return x*math.cos(a)-y*math.sin(a),x*math.sin(a)+y*math.cos(a)
            s=[]
            for i,d in enumerate((10,14,22,18)):
                x=i*20
                s.append((*turn(x,-d/2),*turn(x,d/2)))
                for y in (-d/2,d/2):s.append((*turn(x,y),*turn(x+20,y)))
            s.append((*turn(80,-9),*turn(80,9)))
            hits=axes(s)
            self.assertEqual(hits[0]['length'],80)
            self.assertEqual([x[2] for x in hits[0]['steps']],[10,14,22,18])

    def test_leader(self):
        self.assertEqual(leader(5,3,[(0,0,10,0),(10,0,20,20)]),[20,20])

    def test_branch(self):
        self.assertIsNone(leader(5,3,[(0,0,10,0),(10,0,20,20),(0,0,0,10)]))

    def test_bom(self):
        g=graph(self.tokens,[],{})
        self.assertEqual(len(g['rows']),2)
        self.assertEqual(len(g['components']),2)
        self.assertIn('端盖',g['categories'])

    def test_unknown(self):
        g=graph(self.tokens,[],dict(required=['通气']))
        self.assertIn('明细表缺识别 通气',g['issues'])

    def test_quantity(self):
        g=graph(self.tokens,[],dict(expected=[dict(id='2',qty=4,name='高速轴透盖')]))
        self.assertIn('名称或数量不符 2',g['issues'])

    def test_cycle(self):
        instances=[dict(id=a,parent=b,mate=None,name=None,handle=a) for a,b in [('1','2'),('2','1')]]
        self.assertIn('父级装配循环',graph(self.tokens,[],{},instances)['issues'])

    def test_blocks(self):
        m=self.doc.modelspace()
        for x,y,t in self.tokens:m.add_text(t,dxfattribs={'insert':(x,y)})
        self.doc.blocks.new('part')
        e=m.add_blockref('part',(200,200))
        e.add_attrib('ITEM','2');e.add_attrib('PARENT_ITEM','1')
        f=self.root/'test.dxf';self.doc.saveas(f)
        r=analyze(dict(path=f,assembly=dict(one_instance_per_part=True)))
        self.assertEqual(len(r['assembly']['components']),1)
        self.assertIn('块数量差异 2',r['issues'])

    def test_attachment(self):
        for s in ('油杯','吊环','箱座','视孔盖','油位口','放油螺塞','通气帽','闷盖','密封圈','调整垫','轴承','螺栓','隔套','平键','定位销','带轮','高速轴'):
            self.assertTrue(categories(s))

    def test_ocr(self):
        a=np.full((160,620),255,np.uint8)
        cv2.putText(a,'GEAR 246',(24,109),cv2.FONT_HERSHEY_SIMPLEX,3,0,5)
        f=self.root/'test.png'
        cv2.imwrite(str(f),a)
        self.assertIn('GEAR246',[t['text'] for t in scan(f)['tokens']])

    def test_empty_scan(self):
        f=self.root/'a.png'
        cv2.imwrite(str(f),np.full((160,160),255,np.uint8))
        self.assertFalse(scan(f,ocr=False)['tokens'])

    def test_symbol(self):
        patch=np.full((40,40),255,np.uint8)
        cv2.circle(patch,(18,22),12,0,2)
        cv2.line(patch,(18,22),(38,22),0,3)
        img=np.full((140,140),255,np.uint8)
        img[5:45,10:50]=patch
        img[85:125,90:130]=np.rot90(patch)
        f=self.root/'a.png';t=self.root/'t.png'
        cv2.imwrite(str(f),img);cv2.imwrite(str(t),patch)
        self.assertEqual(len(locate(f,1,120,[dict(sample=t,name='油标',source='合成',quarter_turns=[0,1],expected=2,threshold=.97)])[0]['boxes']),2)

    def test_hatch_scan(self):
        f=self.root/'a.png'
        img=np.full((300,300),255,np.uint8)
        for x in range(10,120,6):cv2.line(img,(x,10),(x+120,130),0)
        cv2.imwrite(str(f),img)
        self.assertTrue(scan(f,ocr=False)['hatch_candidates'])

    def test_digest(self):
        f=self.root/'test.dxf';self.doc.saveas(f)
        with self.assertRaises(ValueError):analyze(dict(path=f,sha256='bad'))


if __name__=='__main__':unittest.main()
