"""四端联查演示。只生成临时合成文件，不调用原生设计软件。"""
from pathlib import Path
import json,tempfile,sys
from PIL import Image,ImageDraw
from test_civil_suite import demo,proof
from civil_suite import compute,export,CAT
from dispatch import run,CAD
base=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(base/n/'scripts') for n in ['3d-design-requirements','animation-requirements']]
from test_civil_ifc import create
from test_civil_sequence import generate

def example(root):
    model=root/'site.ifc';pair=create(model)
    movie=root/'stages.avi';generate(movie)
    picture=root/'plan.png'
    img=Image.new('RGB',(128,72),'white');draw=ImageDraw.Draw(img)
    legend={}
    for i,(k,color) in enumerate(zip('ABC',['#047878','#547398','#484848'])):
        x=i*40+10;draw.rectangle((x-5,5,x+10,50),fill=color)
        legend[k]=dict(color=color,pixel=[x,10])
    img.save(picture)
    p=demo();p['example']=True;cases=p['cases']
    cases.update(B03=dict(fields=['name','Pset_WallCommon.Reference']),B04=dict(schema='IFC4'),B05=dict(pairs=[pair]))
    cases['B06']['items'][0].update(guid=pair['a'],measure='IFC',dims_m=[],deduct=0,rule='单实体几何净体积')
    for k in ('B03','B04','B05'):p['basis'][k]=dict(standard='合成规则',clause=k,source='示例',checked=True)
    p['links']=dict(model=dict(proof(model),tasks=dict(A=[pair['a']],B=[pair['b']],C=[pair['a']])),
                    animation=dict(proof(movie),events=dict(A=[0,10],B=[10,30],C=[10,20]),frames_per_day=10),
                    visual=dict(proof(picture),legend=legend,view='俯视'))
    return p

def main():
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder);p=example(root);file=root/'site.civil.json'
        file.write_text(json.dumps(p),'utf8')
        data=run(file,'')[CAD]
        if data.get('退出码')!=0:raise ValueError(data)
        out=data['初筛']['results']
        if not CAT.keys()<=out.keys() or abs(out['B05'][0]['actual_mm']-100)>.0001:raise ValueError('几何或范围不符')
        if out['B08']['yuan']!='600.00':raise ValueError('IFC 体积套价错误')
        print('IFC',out['B06'],out['B08'])
        print('B01–B16 通过',out['B05'],out['animation']['frames'],out['visual']['size'])
        p['links']['animation']['revision']='R0'
        try:compute(p)
        except ValueError as e:
            if '不同版' not in str(e):raise
        else:raise ValueError('换版未拦截')
        p['links']['animation']['revision']='R1'
        (root/'plan.png').write_bytes(b'changed')
        try:compute(p)
        except ValueError as e:
            if '变化' not in str(e):raise
        else:raise ValueError('换图未拦截')
        print('换版及换图拦截通过')
if __name__=='__main__':main()
