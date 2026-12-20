"""三仓集成回归。需相邻的三维与动画技能、trimesh、OpenCV 和 ffmpeg。"""
import json,sys,tempfile,subprocess
from pathlib import Path
import numpy as np
import cv2,trimesh
from test_engineering import example,save
import engineering as e
import dispatch

def check(ok,msg):
    if not ok:raise RuntimeError(msg)

def main():
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        model=root/'box.stl'
        trimesh.creation.box(extents=[2,3,4]).export(model)
        movie=root/'motion.avi'
        w=cv2.VideoWriter(str(movie),cv2.VideoWriter_fourcc(*'MJPG'),10,(128,72))
        check(w.isOpened(),'缺视频编码器')
        try:
            for i in range(12):
                img=np.full((72,128,3),125,np.uint8)
                img[15:40,3*i:3*i+20,:]=220
                w.write(img)
        finally:w.release()
        d=example(root,['E12'])
        ctx=e.context(d['工程计划'],d['对象'],d['摘要'])
        p=root/'context.json';save(p,ctx)
        for role,asset in [('三维',model),('动画',movie)]:
            skill=Path(__file__).resolve().parents[2]/e.PEERS[role]
            cmd=[sys.executable,'-B','-X','utf8',str(skill/'scripts/audit.py'),str(asset),'--cad-context',str(p)]
            task=subprocess.run(cmd,capture_output=True,encoding='utf8',timeout=90)
            check(task.returncode in [0,1],task.stderr)
            report=json.loads(task.stdout)
            check(report['cad_context']==ctx,'未接收工况')
            keys=json.loads((skill/'references/checks.json').read_text(encoding='utf8'))+report['issues']
            doc=dict(cad_context=ctx,criteria=report['criteria'],sha256=report['sha256'],
                     checks={k:dict(status='已复核',result='通过',location='合成输入',evidence='回归测试模拟证据',reason='仅测试接口') for k in keys},
                     工况复核={'E12':{'载荷A':dict(位置='模拟01',实测='合成演示数据不用于工程',依据='合成测试',结论='通过')}})
            proof=save(root/(role+'.json'),doc)
            d['工程复核']['联查'][role]=dict(文件=str(asset),摘要=e.sha(asset),复核=proof,同版对照='仅供联查接口合成测试')
        packet=root/'demo.engineering.json';save(packet,d)
        r=dispatch.run(packet,'')[dispatch.CAD]
        check(r.get('退出码')==0,r)
        print(json.dumps(r['初筛']['联查'],ensure_ascii=False))
        d['工程计划']['专项']['E12']['适用依据']='新修订的项目工况定义'
        errs=e.inspect_doc(d)['偏差']
        check(len(errs)==2 and all('已更改' in x for x in errs),errs)
        print('双端实测通过，计划换版后均拒绝旧证据')

if __name__=='__main__':main()
