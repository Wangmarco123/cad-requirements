"""Emit AutoCAD verification script and import Chinese/English console results."""
import sys
import re
import json
import hashlib
from pathlib import Path
from building_model import analyze, section, slices


def measure(data):
    analyze(data)
    lines=['_.UCS','_World','_.LUPREC','8',
           '(setq allb (ssget "_X" \'((0 . "3DSOLID")(8 . "BIM_*"))))',
           '(princ (strcat "\\nBIMCOUNT " (itoa (sslength allb)) "\\n"))']
    for item in data['parts']:
        name=item['id']
        lines.extend([f'(setq sel (ssget "_X" \'((0 . "3DSOLID")(8 . "BIM_{name}"))))',
                      '(setq host (if (= 1 (sslength sel)) (ssname sel 0) nil))',
                      f'(princ "\\nBIMVOL {name}\\n")','_.MASSPROP','!host','','_No'])
        for i,v in enumerate(data.get('views',[])):
            if v['id']!=name:
                continue
            axis=v['axis']
            point=','.join(format(v['at'] if ax==axis else 0,'.12f') for ax in 'xyz')
            plane={'x':'_YZ','y':'_ZX','z':'_XY'}[axis]
            lines.extend([f'(princ "\\nBIMCUT {i}\\n")','(setq before (entlast))',
                          '_.SECTION','!host','',plane,point,
                          '(setq rs (ssadd) en before)',
                          '(while (setq en (entnext en)) (if (= "REGION" (cdr (assoc 0 (entget en)))) (ssadd en rs)))',
                          '_.MASSPROP','!rs','','_No','_.ERASE','!rs',''])
    return '\n'.join(lines+['(princ "\\nBIMEND\\n")'])+'\n'


def parse(text,data):
    expected=analyze(data)['volumes']
    counts=re.findall(r'^BIMCOUNT (\d+)',text,re.M)
    if counts!=[str(len(expected))] or not re.search('^BIMEND',text,re.M):
        raise ValueError('数量或结束标记不符')
    vols,areas={},{}
    for tag,name,body in re.findall(r'^BIM(VOL|CUT) ([\w-]+)\s*(.*?)(?=^BIM(?:CUT|VOL|END))',text,re.M|re.S):
        label='体积|Volume' if tag=='VOL' else '面积|Area'
        values=re.findall(r'^\s*(?:'+label+r')\s*[:：]\s*([0-9.eE+-]+)\s*$',body,re.M|re.I)
        result=vols if tag=='VOL' else areas
        if len(values)!=1 or name in result:
            raise ValueError('读数缺失或重复 '+name)
        result[name]=float(values[0])
    verify_values(data,vols,areas)
    return dict(体积=vols,截面=areas)


def verify_values(data,vols,areas):
    from building_model import numbers
    expected=analyze(data)['volumes']
    if set(expected)!=set(vols) or set(areas)!={str(i) for i in range(len(data['views']))}:
        raise ValueError('实体或截面集合不符')
    for name,value in expected.items():
        actual,=numbers([vols[name]],1)
        if abs(value-actual)>max(1e-5,value*1e-8):
            raise ValueError('体积偏差 '+name)
    geometry={p['id']:slices(p) for p in data['parts']}
    for i,v in enumerate(data['views']):
        expected_area=section(geometry[v['id']],v['axis'],v['at']).area
        actual,=numbers([areas[str(i)]],1)
        if abs(actual-expected_area)>max(1e-5,1e-8*expected_area):
            raise ValueError('原生截面偏差 '+str(i))


if __name__=='__main__':
    data=json.loads(Path(sys.argv[1]).read_text('utf-8-sig'))
    if len(sys.argv)==3:
        with Path(sys.argv[2]).open('x',encoding='ascii') as out:
            out.write(measure(data))
    else:
        dwg,log,dest=map(Path,sys.argv[2:])
        text=log.read_bytes()
        result=parse(text.decode('utf-16le' if b'\0' in text[:100] else 'utf8').replace('\r',''),data)
        result['摘要']=hashlib.sha256(dwg.read_bytes()).hexdigest()
        with dest.open('x',encoding='utf8') as out:
            json.dump(result,out,ensure_ascii=False)
