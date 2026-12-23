"""Check visible LINE coverage and TEXT anchors against an independent sheet plan."""
import sys,json,math
from pathlib import Path
import ezdxf

def check(doc,plan):
    space=doc.layouts.get(plan['layout'])
    lines=[];texts=[];errors=[]
    eps=0.01
    for e in space:
        layer=doc.layers.get(e.dxf.layer)
        if layer.is_off() or layer.is_frozen() or not layer.dxf.plot or e.dxf.invisible:continue
        if e.dxftype()=='LINE':lines.append((e.dxf.start,e.dxf.end))
        if e.dxftype()=='TEXT':texts.append((e.get_placement()[1],e.dxf.text))
    if not plan['lines']:raise ValueError('missing grid')
    for x,y,X,Y in plan['lines']:
        length=math.hypot(X-x,Y-y)
        if not math.isfinite(length) or length<=eps:raise ValueError('invalid length')
        u,v=(X-x)/length,(Y-y)/length
        spans=[]
        for pair in lines:
            if all(abs((p.x-x)*v-(p.y-y)*u)<=eps for p in pair):
                spans.append(sorted((p.x-x)*u+(p.y-y)*v for p in pair))
        end=0
        for a,b in sorted(spans):
            if a>end+eps:break
            end=max(end,b)
        if end<length-eps:errors.append(('gap',x,y,X,Y,end))
    for x,y,X,Y,expected in plan.get('cells',[]):
        found=''.join(t for p,t in sorted(texts,key=lambda a:a[0].x) if x<p.x<X and y<p.y<Y)
        if ''.join(found.split())!=''.join(expected.split()):errors.append(('cell',x,y,expected,found))
    return errors

if __name__=='__main__':
    result=check(ezdxf.readfile(sys.argv[1]),json.loads(Path(sys.argv[2]).read_text('utf-8-sig')))
    print(json.dumps(result,ensure_ascii=False))
    sys.exit(bool(result))
