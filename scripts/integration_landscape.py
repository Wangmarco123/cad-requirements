"""四仓集成回归。需相邻的三维与动画技能、trimesh、OpenCV 和 ffmpeg。"""
import json,sys,tempfile,subprocess
from pathlib import Path
import numpy as np
import cv2,trimesh
from test_engineering import save
from test_landscape import example
import landscape as land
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
        d=example(root)
        ctx=land.make_context(d)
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
                     工况复核={k:{'场地A':dict(景观对照='合成场地联查模拟证据',位置='模拟01',实测='合成演示数据不用于工程',依据='合成测试',结论='通过')} for k in land.CAT})
            proof=save(root/(role+'.json'),doc)
            d['园林复核']['联查'][role]=dict(文件=str(asset),摘要=e.sha(asset),复核=proof,同版对照='仅供联查接口合成测试')
        from PIL import Image,ImageDraw
        view=root/'view.png'
        im=Image.new('RGB',(120,80),'green')
        ImageDraw.Draw(im).rectangle((20,20,50,55),fill='gray')
        im.save(view)
        v=dict.fromkeys(['视点','植物季相','铺装材质','昼夜照明','建筑对位'],'模拟日景视点')
        v.update(cad_context=ctx,sha256=e.sha(view),结论='通过')
        d['园林复核']['联查']['视觉']=dict(文件=str(view),摘要=e.sha(view),复核=save(root/'visual.json',v),同版对照='模拟')
        packet=root/'demo.landscape.json';save(packet,d)
        r=dispatch.run(packet,'')[dispatch.CAD]
        check(r.get('退出码')==0,r)
        check(len(r['初筛']['联查'])==3,r)
        print(json.dumps(r,ensure_ascii=False))
        d['园林计划']['参数']['依据']='换版'
        save(packet,d)
        check('未核' in dispatch.run(packet,'')[dispatch.CAD],'换版后错误放行')
        print('已拦截旧证据')
if __name__=='__main__':main()
