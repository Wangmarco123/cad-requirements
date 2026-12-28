import unittest,tempfile
from pathlib import Path
import ezdxf,pymupdf
from atlas_parts import evaluate
from reducer_views import profile,read
from reducer_cross import audit,columns,assembly


class Atlas(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)

    def sheet(self,name,text,circles=()):
        d=ezdxf.new('R2010',units=4)
        m=d.modelspace()
        for i,s in enumerate(text.split('|')):m.add_text(s,dxfattribs={'insert':(0,i*5)})
        for x,y,r in circles:m.add_circle((x,y),r)
        path=self.root/(name+'.dxf')
        d.saveas(path)
        return str(path)

    def example(self,bad=False):
        a=self.sheet('a','总装配图|齿数|20|60|模数|2|2|中心距|80|80',[(x,0,r) for x in (0,80) for r in (4,7,12)])
        b=self.sheet('b','齿数|60|配对齿数|20|模数|2|分度圆直径|120|中心距|80',[(0,0,r) for r in (8,20,62)])
        from docx import Document
        d=Document()
        t=d.add_table(rows=2,cols=3)
        for i,row in enumerate([['齿数','20','60'],['分度圆直径','40','125' if bad else '120']]):
            for j,s in enumerate(row):t.cell(i,j).text=s
        f=self.root/'report.docx';d.save(f)
        return dict(revision='r',report=str(f),drawings=[dict(path=a),dict(path=b,beta=0,basis='合成',standard_external=True)])

    def test_link(self):
        r=audit(self.example())
        self.assertFalse(r['issues'])
        self.assertGreaterEqual(len(r['checks']),6)

    def test_mismatch(self):
        self.assertIn('表1列2',str(audit(self.example(True))['issues']))

    def test_change(self):
        p=self.example();p['report_sha256']='wrong'
        self.assertIn('计算书摘要变化',audit(p)['issues'])

    def test_geometry(self):
        p=self.example()
        p['drawings'][1]['path']=self.sheet('g','齿数|60|配对齿数|20|模数|2',[(0,0,r) for r in [5,10,60]])
        self.assertIn('齿顶圆候选',str(audit(p)['issues']))

    def test_required(self):
        p=self.example();p['drawings'][0]['required']=[['油标','油尺']]
        self.assertIn('附件',str(audit(p)['issues']))

    def test_two_views(self):
        lines=[]
        for y in (0,140):
            for i,d in enumerate([20,30,24,18]):
                x=i*25
                lines.extend([(x,y-d/2,x,y+d/2),(x,y-d/2,x+25,y-d/2),(x,y+d/2,x+25,y+d/2)])
            lines.append((100,y-9,100,y+9))
        self.assertEqual([s[2] for s in profile(lines)],[20,30,24,18])

    def test_missing(self):
        p=self.example();p['drawings']=[]
        self.assertTrue(audit(p)['issues'])

    def test_ambiguous(self):
        p=self.example();p['drawings'][1]['standard_external']=False
        self.assertIn('未确认',str(audit(p)['issues']))

    def test_page(self):
        f=self.root/'s.pdf'
        d=pymupdf.open();d.new_page();d.save(f);d.close()
        self.assertEqual(read(f)['kind'],'unknown')

    def test_grid(self):
        f=self.sheet('grid','箱盖',[(x,y,5) for x in [0,120] for y in [0,30,60]])
        self.assertEqual(read(f)['grids'][0]['dy'],[30,30])

    def test_split(self):
        pairs=list(columns([('页1',['小齿轮','大齿轮','齿数','18','40']),('页2',['小齿轮','大齿轮','分度圆直径','36','80'])]))
        self.assertEqual(pairs[1][2]['d'],80)

    def test_transpose(self):
        a=assembly('低速级|3|20|65|40/35|127.5|3.25'.split('|'))
        self.assertEqual(a[0]['a'],127.5)

    def part(self,k,limits,**params):
        return evaluate(dict(kind=k,basis='单元测试',allow=limits,**params))

    def test_window(self):
        self.assertTrue(self.part('window',dict(lower_margin=[0,20],upper_margin=[0,20]),visible=[10,30],oil=[15,32])['issues'])

    def test_cap(self):
        self.assertTrue(self.part('cap',dict(edge=[0,30],inner=[0,30],bridge=[0,90]),outer=100,pcd=94,hole=9,register=60,count=4)['issues'])

    def test_fit(self):
        r=self.part('fit',dict(min_gap=[-.1,0],max_gap=[0,.1]),bore=[40,40.05],shaft=[40.01,40.02])
        self.assertAlmostEqual(r['values']['min_gap'],-.02)

    def test_bearing(self):
        self.assertAlmostEqual(self.part('bearing',dict(L10h=[1,100000]),C=10,P=1,rpm=1000,exponent=3)['values']['L10h'],1e9/60000)

    def test_seal(self):
        self.assertTrue(self.part('seal',dict(surface_speed=[0,1]),diameter=60,rpm=1000)['issues'])

    def test_bevel(self):
        self.assertAlmostEqual(self.part('bevel',dict(cone_distance=[0,200],pinion_angle=[0,90],gear_angle=[0,90]),pinion=30,gear=40,outer_module=2,right_angle_straight=True)['values']['cone_distance'],50)

    def test_worm(self):
        self.assertEqual(self.part('worm',dict(ratio=[1,50],center=[0,200],lead_angle=[0,90]),teeth=50,q=10,starts=2,axial_module=3,unshifted=True)['values']['center'],90)

    def test_wheel(self):
        self.assertTrue(self.part('wheel',dict(hub_margin=[0,100],rim_margin=[0,100],bridge=[0,100]),hub=50,rim_inside=150,pcd=100,hole=32,count=12)['issues'])


if __name__=='__main__':unittest.main()
