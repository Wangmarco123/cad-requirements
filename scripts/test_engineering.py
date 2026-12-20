"""只用临时合成文件，不是设计参数或签审样本。"""
import contextlib,io,json,hashlib,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import engineering as e
import dispatch,ledger,release

def save(p,data):
    p.write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
    return {'文件':str(p),'摘要':e.sha(p)}

def example(root,ids,stage='制造'):
    d=e.template(ids,'载荷A',stage)
    plan=d['工程计划'];proof=d['工程复核']
    d.update(save(root/'part.txt',{'合成件':1}),用途='final',对象='合成件')
    ref=save(root/'record.txt',{'合成测试':True})
    for code,m in plan['专项'].items():
        row=proof['专项'][code]['载荷A']
        m['适用依据']='合成测试条文第3节'
        for key,u,sign in e.CAT[code]['metrics']:
            m['工况']['载荷A'][key].update(限值=1,依据='合成试验上限下限')
            row['测量'][key]['实测']=(0 if code=='E01' else .5) if sign=='-' else 2
        for level,item in row['分级'].items():
            item.update(状态='通过',位置='合成位置',实证='合成测试证据不得用于生产',**ref)
            item['逐项']=dict.fromkeys(item['逐项'],'合成数据，仅测试')
        row['条件']=dict.fromkeys(row['条件'],'合成记录')
        row['签审记录']=ref
        if code=='E01':
            row.update(板厚mm=1,内半径mm=2,转角度=90,外边合计mm=50,展开实测mm=47,逐弯BDmm=[1,2],扣除来源='同条件试折',折弯依据=ref)
        if code=='E11':row.update(垂直载荷下限N=.2,下限依据='合成试验要求')
        if code=='E02':
            for k,v in zip(e.SPECIAL[code],[10,10.02,9.99,10,0,.03]):row[k]=v
    if 'E12' in ids:proof['联查']={role:dict(同版对照='合成回归模拟同版对照') for role in e.PEERS}
    return d

class Engineering(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
    def bad(self,d):return e.inspect_doc(d)['偏差']
    def row(self,d,k):return d['工程复核']['专项'][k]['载荷A']
    def test_placeholder(self):
        d=example(self.root,['E05'])
        self.row(d,'E05')['分级']['制造']['实证']='材料没有依据尚未实测'
        self.assertTrue(self.bad(d))
    def test_links_template(self):
        t=e.template(['E01'],roles=['三维'])
        self.assertIn('复核',t['工程复核']['联查']['三维'])
        self.assertEqual(e.roles_for(Path('test.sldasm'),'运动动画'),{'三维','动画'})
    def test_routes(self):
        for k,m in e.CAT.items():self.assertIn(k,e.suggest(m['name']))
        self.assertEqual(e.suggest('拖挂式房车'),['E09','E11'])
        self.assertEqual(e.suggest('普通建筑标高'),[])
    def test_all_levels(self):
        with patch.object(e,'linked',return_value={}):
            for k in e.CAT:
                for level in e.LEVELS:
                    with self.subTest(k=k,level=level):
                        d=example(self.root,[k])
                        self.assertFalse(self.bad(d))
                        self.row(d,k)['分级'][level]['逐项'].clear()
                        self.assertTrue(self.bad(d))
    def test_every_limit(self):
        with patch.object(e,'linked',return_value={}):
            for k,m in e.CAT.items():
                for field,unit,sign in m['metrics']:
                    d=example(self.root,[k])
                    self.row(d,k)['测量'][field]['实测']=0 if sign=='+' else 2
                    self.assertTrue(self.bad(d),field)
    def test_bad_numbers(self):
        d=example(self.root,['E03'])
        v=self.row(d,'E03')['测量']['响应时间']
        for x in (None,-1,True,'0',float('nan'),float('inf')):
            v['实测']=x
            self.assertTrue(self.bad(d))
        v.update(实测=1,单位='s')
        self.assertTrue(self.bad(d))
    def test_bend(self):
        for changes in [dict(逐弯BDmm=[]),dict(扣除来源='理论估算'),dict(展开实测mm=46),dict(折弯依据={}),dict(板厚mm=0)]:
            d=example(self.root,['E01'])
            self.row(d,'E01').update(changes)
            self.assertTrue(self.bad(d))
    def test_fit(self):
        d=example(self.root,['E02'])
        row=self.row(d,'E02')
        row['轴上限mm']=10.01
        self.assertTrue(self.bad(d))
        row['允许最小间隙mm']=-.011
        self.assertFalse(self.bad(d))
    def test_missing_link(self):
        d=example(self.root,['E12'])
        self.assertTrue(self.bad(d))
        d['工程计划']['联查']=[]
        d['工程复核']['联查']={}
        self.assertTrue(self.bad(d))
    def test_lower_stage(self):
        d=example(self.root,['E05'],'结构')
        self.assertTrue(self.bad(d))
        d['用途']='preview'
        self.assertFalse(self.bad(d))
        self.assertEqual(e.inspect_doc(d)['分级']['E05/载荷A']['制造'],'未核')
    def test_changed_artifact(self):
        d=example(self.root,['E09'])
        (self.root/'record.txt').write_text('changed')
        self.assertTrue(self.bad(d))
    def test_trailer_bounds(self):
        d=example(self.root,['E11'])
        self.row(d,'E11')['垂直载荷下限N']=.7
        self.assertIn('载荷下限',str(self.bad(d)))

    def test_missing_case(self):
        d=example(self.root,['E11'])
        d['工程计划']['专项']['E11']['工况']['空载']={}
        self.assertTrue(self.bad(d))
    def test_dispatch(self):
        d=example(self.root,['E08'])
        p=self.root/'a.engineering.json'
        save(p,d)
        self.assertEqual(dispatch.run(p,'')[dispatch.CAD]['退出码'],0)
        d['要求']='紧急切绳'
        save(p,d)
        self.assertEqual(dispatch.run(p,'')[dispatch.CAD]['退出码'],1)
    def test_release_gate(self):
        root=self.root
        stage=root/'stage';stage.mkdir()
        d=example(root,['E01'])
        source=Path(d['文件']);target=stage/source.name;source.rename(target)
        a=dict(来源='模拟',编号='A',要求='钣金',对象=['合成件'])
        row=dict(状态='通过',位置='合成位置',证据='合成证据',文件=str(target),摘要=d['摘要'])
        def run():
            meta=save(root/'R0001.json',dict(来源=['模拟'],新增=[a],变更={}))
            v=hashlib.sha256(meta['摘要'].encode()).hexdigest()
            save(root/'R0001.复核.json',dict(版本=v,用途='final',核对={'A':{'合成件':row}}))
            with contextlib.redirect_stderr(io.StringIO()):release.release('final',root,stage)
        with self.assertRaisesRegex(ValueError,'工程计划'):run()
        a['工程计划']=d['工程计划'];row['工程复核']=d['工程复核']
        run()
        self.row(d,'E01')['扣除来源']='理论估算'
        with self.assertRaisesRegex(ValueError,'扣除'):run()

if __name__=='__main__':unittest.main()
