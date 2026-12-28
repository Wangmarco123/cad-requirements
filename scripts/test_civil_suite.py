"""独立合成案例，参数只供接口回归。"""
import json,tempfile,unittest,contextlib,io,hashlib
from pathlib import Path
import civil_suite as c
from civil_math import calc,cpm,price,quantities
def demo():
    cases=dict(
        B01=dict(disciplines=['建筑','结构'],matrix='合成交叉表',issues=[dict(id='N1',sheet='S1',discipline='建筑与结构',problem='标高不符',owner='测试组',status='已关闭',evidence='S2复测')]),
        B02=dict(nodes=[dict(id='A',datum='统一基准',plan_mm=20,elevation_mm=20,section_mm=20,detail_mm=20,tol_mm=.2)]),
        B06=dict(items=[dict(id='W1',code='TEST',unit='m3',name='墙',spec='合成墙',source='图1',rule='按合成体积扣洞',dims_m=[3,2,.2],count=1,deduct=.2)]),
        B07=dict(codes=['TEST']),
        B08=dict(rates={'TEST':dict(unit='m3',source='合成单价',period='测试期',region='测试区',basis='同口径示例',yuan=500,material_yuan=300)}),
        B09=dict(mode='单筋矩形正截面',b_mm=250,h0_mm=450,fc_MPa=14,fy_MPa=360,alpha1=1,xi_limit=.5,M_kNm=80,min_As_mm2=300,bars_mm=[20,20,20]),
        B10=dict(mode='普通螺栓群轴心纯剪',V_kN=100,n=4,shear_kN=30,bearing_kN=32),
        B11=dict(b_mm=200,h_mm=300,effects_kN=dict(G=20,Q=10),combinations=[dict(name='合成',factors=dict(G=1,Q=1))]),
        B12=dict(mode='矩形基础轴心受压',borehole='Z1',F_total_kN=400,b_m=2,l_m=2,fa_kPa=120,layers=[dict(id='Z1-1',h_m=2,Es_MPa=10,delta_kPa=60)],psi=1,allow_mm=20),
        B13=dict(crs='测试独立坐标',datum='测试高程基准',points=[dict(id='P1',design_m=[0,0,1],measured_m=[.003,.004,1.001])],xy_mm=5,z_mm=2),
        B14=dict(z1_m=2,z0_m=1,run_m=100,max_grade=.03,width_m=2,depth_m=1,slope=.002,manning_n=.025,design_m3s=1),
        B15=dict(tasks=[dict(id='A',days=1,after=[]),dict(id='B',days=2,after=['A']),dict(id='C',days=1,after=['A'])]),
        B16=dict.fromkeys('工程概况 施工部署 资源计划 施工方法 质量控制 安全措施 应急预案 环境保护 验收安排'.split(),'仅供合成回归，不作工程依据'))
    return dict(project='合成算例',region='测试区',revision='R1',cases=cases,basis={k:dict(standard='测试规则',clause=k,source='合成回归',checked=True) for k in cases})

def proof(path):
    return dict(path=str(path),sha256=c.sha(path),source='合成接口测试',revision='R1')

class CivilTests(unittest.TestCase):
    def test_results(self):
        out=c.compute(demo())['results']
        self.assertEqual(out['B08']['yuan'],'500.00')
        self.assertEqual(out['B08']['material_yuan'],'300.00')
        self.assertAlmostEqual(out['B07']['TEST']['quantity'],1)
        self.assertEqual(out['B10']['per_bolt_kN'],25)
        self.assertEqual(out['B11']['envelope_kN'],[30,30])
        self.assertEqual(out['B12']['compression_mm'],12)
        self.assertEqual(out['B13']['P1'][:2],[3,4])
        self.assertAlmostEqual(out['B14']['grade'],.01)
        self.assertGreater(out['B09']['Mu_kNm'],80)
        self.assertEqual(out['B15']['critical'],['A','B'])
        self.assertEqual(out['B15']['schedule']['C']['float_days'],1)
    def test_faults(self):
        faults={'B01':lambda r:r['issues'][0].update(status='未关闭'),
                'B02':lambda r:r['nodes'][0].update(plan_mm=0),
                'B06':lambda r:r['items'][0].update(deduct=3),
                'B07':lambda r:r.update(codes=['Y']),
                'B08':lambda r:r['rates']['TEST'].update(unit='m2'),
                'B09':lambda r:r.update(bars_mm=[10]),'B10':lambda r:r.update(n=2),
                'B11':lambda r:r['combinations'][0]['factors'].pop('G'),
                'B12':lambda r:r.update(fa_kPa=70),'B13':lambda r:r.update(xy_mm=3),
                'B14':lambda r:r.update(design_m3s=100),'B15':lambda r:r['tasks'][0].update(after=['B']),
                'B16':lambda r:r.update(安全措施='')}
        for k,mutate in faults.items():
            with self.subTest(k=k),self.assertRaises(ValueError):
                p=demo();mutate(p['cases'][k]);c.compute(p)
    def test_ifc_requires_model(self):
        p=demo()
        p['cases']['B06']['items'][0].update(measure='IFC',dims_m=[],deduct=0)
        with self.assertRaisesRegex(ValueError,'IFC'):c.compute(p)

    def test_basis(self):
        p=demo();p['basis']['B06']['standard']='GB 50854-2013'
        with self.assertRaises(ValueError):c.compute(p)
        p=demo();p['basis']['B10']['checked']=False
        with self.assertRaises(ValueError):c.compute(p)
    def test_export(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/'report';c.export(demo(),folder)
            self.assertIn('500.00',(folder/'工程量清单.csv').read_text('utf-8-sig'))
            with self.assertRaises(FileExistsError):c.export(demo(),folder)
    def test_ledger(self):
        from ledger import run
        with tempfile.TemporaryDirectory() as d,contextlib.redirect_stdout(io.StringIO()):
            root=Path(d);f=root/'R0001.json';t=root/'R0001.复核.json'
            p=demo();a=dict(编号='A',来源='S',专业='11',要求='工程量清单',对象=['表'],土木计划=p)
            for v in p['basis'].values():v.update(standard='GB/T 50854-2024',status_source='合成测试，非实际核实',checked_on='2025-10-10')
            f.write_text(json.dumps(dict(来源=['S'],新增=[a],变更={})),'utf8')
            data=c.compute(p)
            sheet=root/'表.csv';sheet.write_text('合成数据','utf8')
            record=dict(object='表',sha256=c.sha(sheet),checks={k:dict(location='表格',measured='合成',basis='算例',result='通过') for k in p['cases']},
                plan_sha256=data['plan_sha256'],result_sha256=data['result_sha256'],levels={})
            for k in ('图纸','空间构造','工程参数','施工签审'):
                path=root/(k+'.txt');path.write_text(k+'模拟','utf8')
                record['levels'][k]=dict(proof(path),object_sha256=c.sha(sheet),plan_sha256=data['plan_sha256'],reviewer='合成',location='测试',result='通过')
            r=dict(版本=hashlib.sha256(c.sha(f).encode()).hexdigest(),核对={'A':{'表':dict(状态='通过',位置='测试行',证据='测试记录',文件=str(sheet),摘要=c.sha(sheet),土木复核=record)}})
            t.write_text(json.dumps(r),'utf8');run(root,'verify')
            record['levels']['施工签审']['result']='未核'
            t.write_text(json.dumps(r),'utf8')
            with self.assertRaises(ValueError):run(root,'verify')
            r['用途']='preview';t.write_text(json.dumps(r),'utf8');run(root,'verify')
            record['result_sha256']='0'*64;t.write_text(json.dumps(r),'utf8')
            with self.assertRaises(ValueError):run(root,'verify')
