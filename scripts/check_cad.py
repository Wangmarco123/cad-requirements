"""每张图运行 python check_cad.py 计划.json 复核.json 最终.dwg 回读.dxf 最终.pdf"""
import sys,json,hashlib,math,re
from pathlib import Path
import ezdxf

def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

FIT=r"[A-Za-z]{1,2}\d{1,2}(?:/[A-Za-z]{1,2}\d{1,2})?"
def strip_suffix(label):
    """去掉 <> 前后的常规附注：直径/半径/螺纹前缀、配合代号（H7、H7/k6）、±公差、上下偏差堆叠、数量前缀（4×）。
    剩下的数字才算手填尺寸值。"""
    t=label.replace('<>','\0')
    t=re.sub(r'\\S[^;]*;','',t)                       # 上下偏差堆叠 \S+0.1^-0.2;
    t=re.sub(r'(?:%%[pP]|±)\s*\d+(?:\.\d+)?','',t)       # ±0.036
    t=re.sub(r'\(\s*[+-]?\d+(?:\.\d+)?\s*(?:/\s*[+-]?\d+(?:\.\d+)?)?\s*\)','',t)  # (+0.02/-0.01)
    t=re.sub(r'(?<=\0)\s*'+FIT,'',t)                   # 紧跟尺寸值的配合或公差带代号
    t=re.sub(r'^\s*\d+\s*[×xX]\s*','',t)                 # 4× 数量前缀
    t=re.sub(r'(?:%%[cC]|[ØφΦ⌀]|\bR|\bM|\bSR|\bS[ØφΦ])(?=\0)','',t)
    return t.replace('\0','')

def check(plan,review,dwg,dxf,pdf):
    errors=[]
    def require(ok,msg):
        if not ok: errors.append(msg)
    for key,path in zip(('plan','dwg','dxf','pdf'),(plan,dwg,dxf,pdf)):
        require(Path(path).stat().st_size and review['hash'][key]==digest(path), key+' 文件为空或已变更')
    data=json.loads(Path(plan).read_text(encoding='utf-8-sig'))
    doc=ezdxf.readfile(dxf)
    from evidence import native_issues
    items=data['items']
    if data.get("require_native",True):
        errors.extend(native_issues(doc))
        require(any(i["kind"]=="dim" for i in items),"应标图纸缺少原生尺寸检查项")
    else:
        require(data["require_native"] is False and data["exemption"].strip(),"免检须说明图种依据")
    ids=[i['id'] for i in items]
    rows=review['rows']
    require(data['drawing'].strip() and data['revision'].strip() and ids and len(ids)==len(set(ids)) and set(ids)==set(rows),'图号、版次或核对项不完整')
    for k in ['客户原文逐条对照','模型与视图逐特征对照','脱离模型反查','DWG回读编辑','PDF整图与局部','适用审图清单']:
        require(len(review.get(k,'').strip())>=5,k+'缺少证据')
    for i in items:
        key=i['id']
        if key not in rows:
            errors.append(key+' 未核');continue
        row=rows[key]
        require(all(i[k].strip() for k in ['id','source','feature','requirement']) and row.get('status')=='通过' and all(row.get(k,'').strip() for k in ['view','evidence']),key+' 缺证据或未通过')
        kind=i['kind']
        if kind=='manual':continue
        require(math.isfinite(i['factor']) and i['factor']>0 and math.isfinite(i['epsilon']) and i['epsilon']>=0 and math.isfinite(i['target']),key+' 换算或容差无效')
        obj=doc.entitydb.get(row.get('handle','').upper())
        if obj is None or not obj.is_alive or obj.get_layout() not in list(doc.layouts):
            errors.append(key+' 未找到直接位于模型或布局的图元');continue
        typ=obj.dxftype()
        if kind=='dim' and typ=='DIMENSION' and obj.dimtype in (0,1,3,4):
            label=(obj.dxf.text or '').strip()
            require(label=='<>' or (label.count('<>')==1 and not re.search('[0-9]',strip_suffix(label))),key+' 标注被覆盖或隐藏')
            value=obj.get_measurement()
        elif kind=='diameter' and typ=='CIRCLE':value=obj.dxf.radius*2
        elif kind=='length' and typ=='LINE':value=obj.dxf.start.distance(obj.dxf.end)
        else:
            errors.append(key+' 对象类型不匹配或不支持');continue
        require(math.isclose(value*i['factor'],i['target'],rel_tol=0,abs_tol=i['epsilon']),key+' 实测不符 '+str(value*i['factor']))
    return errors

if __name__=='__main__':
    try:
        p,r,w,x,f=sys.argv[1:]
        issues=check(p,json.loads(Path(r).read_text(encoding='utf-8-sig')),w,x,f)
    except Exception as exc:
        issues=['无法核验 '+str(exc)]
    print('\n'.join(issues) if issues else '记录与所列自动检查一致，仍需人工核验覆盖范围、显示及工程正确性')
    sys.exit(int(bool(issues)))
