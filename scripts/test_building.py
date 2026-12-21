"""Synthetic BIM checks only."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import ezdxf
from building_model import analyze, script, align, levels, slices, section
from building_scan import scan, proxy
from building_index import convert, index
from building_native import measure, parse
from building_release import ITEMS, verify, required


class Building(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.data=json.loads((Path(__file__).resolve().parents[1]/'examples/building.json').read_text('utf8'))
        self.part=self.data['parts'][0]

    def test_proxy(self):
        text='二层梁钢筋图'
        self.assertIn(text,list(proxy(text.encode('utf-16le'))))
        self.assertEqual(list(proxy(b'\0'*100)),[])

    def test_scan(self):
        p=self.root/'test.dxf'
        doc=ezdxf.new('R2018')
        m=doc.modelspace()
        m.add_lwpolyline([(0,0),(0,5),(6,5),(6,0)],close=True)
        m.add_text('KL1(2) 250×450')
        m.add_text('一层平面图')
        doc.saveas(p)
        inventory=scan(p)
        self.assertEqual(len(index(inventory)['梁柱截面']),1)
        self.assertTrue(index(inventory)['图名'])
        row=inventory['rectangles'][0]
        plan=dict(self.data,source=inventory['source'],views=[],approved=[dict(handle=row['handle'],
            layer='0',basis='合成单元',grid=0,id='T',zone='A',floor='F1',z=0,height=4)])
        self.assertAlmostEqual(analyze(convert(inventory,plan))['volumes']['T'],120)
        plan['source']='wrong'
        self.assertRaises(ValueError,convert,inventory,plan)
        p.write_text('0\nSECTION\n','utf8')
        self.assertRaises(ValueError,scan,p)

    def test_grid(self):
        pairs=self.data['grids'][0]['pairs']
        self.assertEqual(align(pairs,0)[2],-90)
        pairs[2][1]=[0,-10]
        self.assertRaises(ValueError,align,pairs,0.01)
        self.assertRaises(ValueError,align,pairs[:2],0.01)
        self.assertRaises(ValueError,align,pairs,float('nan'))

    def test_level(self):
        a=self.data['levels']
        for b in [['A','F2',3100,100,3200],['A','F1',0,3000,3000],['B','F1',1,0,1]]:
            self.assertRaises(ValueError,levels,a+[b])
        self.assertEqual(len(levels(a+[['B','F1',0,3500,3500]])),2)

    def test_cuts(self):
        self.assertEqual(script(self.data).count('_.SUBTRACT'),2)
        self.assertEqual(analyze(self.data)['volumes']['W1'],2262000000)
        self.assertEqual(section(slices(self.part),'z',1000).area,520000)
        self.data['views'][0]['at']=1000
        self.assertTrue(analyze(self.data)['differences'])
        for hole in [[0,0,0,5001,200,20],[10,10,10,10,10,10],[500,0,0,900,200,100]]:
            self.assertRaises(ValueError,slices,dict(self.part,holes=self.part['holes']+[hole]))

    def test_precision(self):
        view=self.data['views'][0]
        view['areaTol']=0.001
        view['outer'][0][1]=0.00001
        self.assertTrue(analyze(self.data)['differences'])
        view['outer'][0][1]=0
        self.assertFalse(analyze(self.data)['differences'])

    def test_contact(self):
        other=dict(self.part,id='W2',box=[0,200,0,5000,200,3000],supports=['W1'])
        self.data['parts'].append(other)
        self.assertFalse(analyze(self.data)['collisions'])
        self.assertTrue(analyze(self.data)['unsupported'])
        other['box'][1]=199
        self.assertTrue(analyze(self.data)['collisions'])
        other['id']='w1'
        self.assertRaises(ValueError,script,self.data)
        other['id']='a\n_.QUIT'
        self.assertRaises(ValueError,script,self.data)

    def test_native(self):
        self.assertIn('_.SECTION',measure(self.data))
        log='BIMCOUNT 1\nBIMVOL W1\nVolume: 2262000000\nBIMCUT 0\n面积: 1000000\nBIMCUT 1\nArea: 11310000\nBIMEND\n'
        self.assertTrue(parse(log,self.data))
        for s in (log[:-8],log+log,log.replace('11310000','11310001')):
            self.assertRaises(ValueError,parse,s,self.data)

    def test_trigger(self):
        for t in ['建筑三维建模','住宅3D建模','房建BIM','厂房转三维']:
            self.assertTrue(required(dict(要求=t)))
        self.assertFalse(required(dict(要求='建筑平面图')))
        self.assertFalse(required(dict(要求='轴承三维建模')))

    def test_release_rejects_missing_review(self):
        import release
        req=dict(编号='A',来源='试验',要求='建筑三维建模',对象=['模型'],建筑三维计划={'模型':{}})
        p=self.root/'R0001.json'
        p.write_text(json.dumps(dict(来源=['试验'],新增=[req],变更={})), 'utf8')
        digest=hashlib.sha256(hashlib.sha256(p.read_bytes()).hexdigest().encode()).hexdigest()
        row=dict(文件=str(p),摘要=hashlib.sha256(p.read_bytes()).hexdigest(),状态='通过',位置='试验',证据='试验')
        for mode in ('preview','final'):
            (self.root/'R0001.复核.json').write_text(json.dumps(dict(版本=digest,用途=mode,核对={'A':{'模型':row}})),'utf8')
            with self.assertRaisesRegex(ValueError,'建筑三维'):
                release.release(mode,self.root,self.root)

    def test_gate(self):
        def save(name,obj):
            p=self.root/name
            p.write_text(json.dumps(obj),'utf8')
            return dict(文件=str(p),摘要=hashlib.sha256(p.read_bytes()).hexdigest())
        ref=save('ref',{'a':1})
        scanref=save('scan',{'source':ref['摘要'],'counts':{'ACAD_PROXY_ENTITY':1}})
        plan=dict(专项=dict.fromkeys(ITEMS,'适用'),范围='合成墙体试验',构件清单=['W1'],源图=[dict(ref,扫描=scanref)],几何=save('model',self.data))
        native=save('actual',dict(摘要='test',体积={'W1':2262000000},截面={'0':1000000,'1':11310000}))
        record=dict(状态='通过',位置='合成单元一',依据='指定合成图',实测='合成试验数据',证据=ref)
        row=dict(摘要='test',专项={k:record.copy() for k in ITEMS},原生回读=native,代理复核='原软件已定位',
                 原软件重开='实测样本重开',试改='实测移动墙体',人工图面='实测平面位置',未覆盖处置='单独检查边界',未决=[])
        self.assertRaises(ValueError,verify,plan,row,'test')
        row['代理未定位']=[]
        self.assertTrue(verify(plan,row,'test'))
        extra=dict(plan,构件清单=['W1','roof'],原生专项构件={'roof':'曲面屋盖详图'})
        self.assertRaises(ValueError,verify,extra,row,'test')
        derived=dict(row,原模型=ref,出图对照='副本对照原件')
        self.assertRaises(ValueError,verify,plan,derived,'test',True)
        self.assertRaises(ValueError,verify,dict(plan,构件清单=[]),row,'test')
        for k in ITEMS:
            case=copy.deepcopy(row)
            del case['专项'][k]
            self.assertRaises(ValueError,verify,plan,case,'test')
        self.assertRaises(ValueError,verify,plan,row,'stale')
        Path(native['文件']).write_text('changed')
        self.assertRaises(ValueError,verify,plan,row,'test')


if __name__=='__main__':
    unittest.main()
