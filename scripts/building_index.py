"""Directory of candidates and conversion of approved handles to oriented boxes."""
import sys
import json
from pathlib import Path
from math import atan2,degrees
from building_model import align, analyze


def index(scan):
    output={name:[] for name in ('图框','图名','层高','轴号','梁柱截面','待定位代理')}
    output['图框']=scan['frames'][:]
    for r in scan['rectangles']:
        if min(r['size'])>0 and 1.25<=max(r['size'])/min(r['size'])<=1.6:
            if 'TITLE' in r['layer'].upper() or '框' in r['layer']:
                output['图框'].append(r)
    for t in scan['candidates']:
        for tag in ('图名','轴号'):
            if tag in t['tags']:
                output[tag].append(t)
        if t.get('heights_m'):
            output['层高'].append(t)
        if t['codes'] and t['sizes']:
            output['梁柱截面'].append(t)
        if t['kind']=='ACAD_PROXY_ENTITY' and 'xy' not in t:
            output['待定位代理'].append(t['handle'])
    return output


def convert(scan,plan):
    """Only explicitly approved model-space rectangles, no inferred design heights."""
    if plan['source']!=scan['source']:
        raise ValueError('底图已变')
    rows={r['handle']:r for r in scan['rectangles'] if not r['block'] and
          r['layout'].lower() in ('','model','模型') and not r.get('paper')}
    result=dict(levels=plan['levels'],grids=plan['grids'],parts=[],views=plan['views'])
    for item in plan['approved']:
        r=rows[item['handle']]
        if not item['basis'].strip() or r['layer']!=item['layer']:
            raise ValueError('未确认定位或来源')
        g=plan['grids'][item['grid']]
        tx,ty,angle,_=align(g['pairs'],g['tol'])
        import cmath, math
        a,b,c,d=[complex(x,y)*cmath.exp(1j*math.radians(angle))+complex(tx,ty) for x,y in r['points']]
        if ((d-a)/(b-a)).imag<0:
            b,d=d,b
        result['parts'].append(dict(id=item['id'],source=r['handle']+' '+item['basis'],
            zone=item['zone'],floor=item['floor'],box=[a.real,a.imag,item['z'],abs(b-a),abs(d-a),item['height']],
            angle=degrees(atan2((b-a).imag,(b-a).real)),holes=item.get('holes',[]),
            supports=item.get('supports',[]),offsetReason=item.get('offsetReason','')))
    analyze(result)
    return result


if __name__=='__main__':
    def load(file):
        return json.loads(Path(file).read_text('utf-8-sig'))
    scan=load(sys.argv[1])
    data=index(scan) if len(sys.argv)==3 else convert(scan,load(sys.argv[2]))
    with Path(sys.argv[-1]).open('x',encoding='utf8') as f:
        json.dump(data,f,ensure_ascii=False)
