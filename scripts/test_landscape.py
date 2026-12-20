import unittest,tempfile
from pathlib import Path
from garden_blocks import create,symbols
from landscape import measure,inspect_doc,CAT,sha
import ezdxf

def example(root):
    p=root/'site.dxf'
    create(p,True)
    plan=dict(专项={k:dict(工况=['场地A']) for k in CAT},参数={'苗木表':{'T|示例树|S1':2}},漫游=True)
    r=dict(底图=dict(文件=str(p),摘要=sha(p)),专项={},联查={})
    for k,v in CAT.items():
        r['专项'][k]={'场地A':{**dict.fromkeys(['图面位置','依据',*v[1:]],'合成模拟证据'),'结论':'通过'}}
    return dict(对象='场地算例',摘要=sha(p),园林计划=plan,园林复核=r)

class Garden(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.doc=example(self.root)
        self.p=self.root/'site.dxf'
        self.d=ezdxf.readfile(self.p);self.m=self.d.modelspace()
    def save(self):
        self.d.saveas(self.p)
    def test_edit(self):
        lib=ezdxf.readfile(Path(__file__).resolve().parents[1]/'assets/landscape.dxf')
        self.assertFalse(lib.audit().errors)
        self.assertEqual(len(symbols),21)
        for i in lib.modelspace().query('INSERT'):
            i.get_attrib('SPEC').dxf.text='试改'
        lib.saveas(self.p)
        self.assertEqual(sum(i.get_attrib_text('SPEC')=='试改' for i in ezdxf.readfile(self.p).modelspace().query('INSERT')),21)
    def test_calc(self):
        r=measure(self.p,dict(地被密度=1.1,铺装厚度m=.05,覆土厚度m=.5,依据='测试'))
        self.assertEqual([r[k] for k in ['地被估算株','铺装体积m³','覆土体积m³','平面绿地占比%']],[106,5,48,48])
        self.assertEqual(r['长度m']['PIPE'],5)
        self.assertTrue(measure(self.p,dict(苗木表={}))['偏差'])
    def test_mm(self):
        self.d.units=4
        for a in self.m:a.scale_uniform(1000)
        self.save();self.assertEqual(measure(self.p)['净面积㎡']['GREEN'],96)
    def test_overlap(self):
        self.m.add_lwpolyline([(-1,0),(12,0),(12,4),(-1,4)],close=True,dxfattribs={'layer':'L-GREEN'})
        self.save();self.assertEqual(len(measure(self.p)['偏差']),3)
    def test_id(self):
        self.m.query('INSERT')[1].get_attrib('ID').dxf.text='1';self.save()
        with self.assertRaises(ValueError):measure(self.p)
    def test_open(self):
        self.m.query('LWPOLYLINE')[0].closed=False;self.save()
        with self.assertRaises(ValueError):measure(self.p)
    def test_units(self):
        self.d.units=0;self.save()
        with self.assertRaises(ValueError):measure(self.p)
    def test_scope(self):
        d=self.doc;plan=d['园林计划'];plan['漫游']=False
        plan['专项']['L16']={'不适用原因':'无效果图'}
        self.assertFalse(inspect_doc(d)['偏差'])
        for k in list(CAT)[:-1]:
            row=d['园林复核']['专项'].pop(k)
            self.assertTrue(inspect_doc(d)['偏差'])
            d['园林复核']['专项'][k]=row
        del plan['专项']['L03']
        with self.assertRaises(ValueError):inspect_doc(d)
