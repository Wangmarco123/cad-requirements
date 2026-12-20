"""第八专业。只量模型空间的约定图层，所有值为平面投影。"""
import json,sys,math,csv,subprocess
from collections import Counter
from pathlib import Path
from engineering import require,artifact,sha,context,linked
CAT={}
for i,line in enumerate("""景观总平面设计 红线与功能分区 道路建筑与绿地边界
植物配置设计 适生性与学名 冠幅株距与季相
苗木表及工程量 品种规格与块数 密度面积与清单
绿化种植施工图 株行距与种植穴 支撑及覆土
园林竖向设计 等高线与标高 坡度及挖填平衡
园路及铺装 净宽及分格 面层材料及基层厚度
景观构筑物 亭廊景墙及坐凳定位 基础连接及结构复核
水景工程 池壁驳岸与防水 水位溢流及防护
绿化灌溉 喷滴覆盖与分区 管径及最不利点水压
景观排水 汇水与坡向 雨水口标高与出路
景观照明及电气 灯位回路及线路 防护与接地
道路及市政绿化 行道树与管线净距 交叉口视距
海绵城市 下凹绿地与雨水花园 透水铺装及调蓄溢流
屋顶立体绿化 饱和荷载与结构确认 防水阻根及排水
无障碍及公共安全 坡道净宽与栏杆 通行及消防
景观效果图与三维联查 地形植被建筑材质对照 昼夜照明与镜头穿模""".splitlines(),1):
    CAT[f'L{i:02}']=line.split()

def garden(text):
    return any(k in text for k in ('园林','景观','绿化','种植图','苗木表','园路','海绵城市','行道树','绿地','雨水花园','屋顶花园','庭院设计'))

def measure(path,opts=None):
    import ezdxf
    from garden_blocks import plants,symbols
    from shapely.geometry import Polygon,LineString,Point
    from shapely.ops import unary_union
    opts=opts or {}
    d=ezdxf.readfile(path)
    require(d.units in (4,6),'仅支持明确的毫米或米')
    u={4:.001,6:1}[d.units]
    zones={k:[] for k in ('SITE','GREEN','PAVE','VOID','WATER')}
    lengths={'PIPE':0.,'EDGE':0.}
    inventory=Counter();devices=Counter();ids=set();trees=[];ignored=Counter();bad=[]
    for a in d.modelspace():
        layer=a.dxf.layer.upper()
        key=layer[2:] if layer.startswith('L-') else ''
        t=a.dxftype()
        if t=='INSERT' and a.dxf.name.startswith('LS_') and key not in ('NOTE','DEVICE','PLANT'):
            raise ValueError('图块未分层 '+a.dxf.handle)
        if key in ('PLANT','DEVICE'):
            require(t=='INSERT' and a.mcount==1 and a.dxf.name.startswith('LS_'),'需单独插入图块')
            k=a.dxf.name[3:]
            require(k in symbols and (k in plants)==(key=='PLANT'),'块类型不符')
            get=lambda tag:a.get_attrib_text(tag,'').strip()
            uid=get('ID')
            require(uid and uid not in ids,'编号缺失或重复 '+uid)
            ids.add(uid)
            if key=='DEVICE':devices[k]+=1;continue
            fields=[get(tag) for tag in ['CODE','NAME','SPEC']]
            require(all(fields) and all('|' not in f for f in fields),'缺品种规格或含分隔符')
            inventory['|'.join(fields)]+=1
            trees.append((uid,Point(a.dxf.insert.x*u,a.dxf.insert.y*u)))
        elif key in zones or key in lengths:
            if t=='LINE' and key in lengths:
                require(a.dxf.start.z==a.dxf.end.z,'非水平线')
                length=a.dxf.start.distance(a.dxf.end)*u
                require(length>0,'零长度')
                lengths[key]+=length;continue
            require(t=='LWPOLYLINE' and not a.has_arc and tuple(a.dxf.extrusion)==(0,0,1),'需直段平面多段线 '+a.dxf.handle)
            pts=[(x*u,y*u) for x,y in a.get_points('xy')]
            if key in lengths:
                line=LineString(pts+pts[:int(a.closed)])
                require(line.length>0,'空线')
                lengths[key]+=line.length
            else:
                p=Polygon(pts)
                require(a.closed and p.is_valid and p.area>0,'非闭合或无效边界 '+a.dxf.handle)
                zones[key].append(p)
        elif layer.startswith('L-') and key!='NOTE':raise ValueError('未知计量层 '+layer)
        else:ignored[layer]+=1
    g={k:unary_union(v) for k,v in zones.items()}
    site=g['SITE']
    require(site.area>0,'无红线')
    for k,v in zones.items():
        if sum(p.area for p in v)-g[k].area>1e-8:bad.append(k+' 重叠已去重')
        if g[k].difference(site).area>1e-8:bad.append(k+' 越界已裁切')
    net={k:g[k].intersection(site).difference(g['VOID']) for k in ('GREEN','PAVE','WATER')}
    union=unary_union(list(net.values()))
    if sum(p.area for p in net.values())-union.area>1e-8:bad.append('跨类别重叠')
    for uid,p in trees:
        if not net['GREEN'].covers(p):bad.append('苗木不在净绿地 '+uid)
    if '苗木表' in opts and dict(inventory)!=opts['苗木表']:bad.append('苗木表不符')
    result={'偏差':bad,'红线㎡':site.area,'净面积㎡':{k:v.area for k,v in net.items()},'平面绿地占比%':100*net['GREEN'].area/site.area,'长度m':lengths,'苗木实数':dict(inventory),'设施':dict(devices),'未计层实体':dict(ignored)}
    for key,field,unit,fn in [('地被密度','地被估算株','GREEN',math.ceil),('铺装厚度m','铺装体积m³','PAVE',float),('覆土厚度m','覆土体积m³','GREEN',float)]:
        if key in opts:
            v=opts[key]
            require(type(v) in (float,int) and math.isfinite(v) and v>0 and opts.get('依据'),'缺有效参数或依据')
            result[field]=fn(round(net[unit].area*v,10))
    return result

def inspect_doc(d):
    plan=d['园林计划'];r=d['园林复核'];path=artifact(r['底图'])
    require(path.suffix.lower()=='.dxf','缺算量DXF')
    out=measure(path,plan.get('参数'));bad=out['偏差']
    if out['未计层实体'] and len(r.get('未计层说明','').strip())<5:bad.append('需说明未计层')
    if not d['对象'].strip() or len(d['摘要'])!=64:bad.append('缺对象或摘要')
    require(set(plan['专项'])==set(CAT),'16项须逐项界定')
    active={}
    for k,v in plan['专项'].items():
        if v.get('不适用原因','').strip() and not v.get('工况'):continue
        require(isinstance(v.get('工况'),list) and v['工况'] and all(isinstance(c,str) and c.strip() for c in v['工况']) and len(set(v['工况']))==len(v['工况']),k+' 未定义工况')
        active[k]=v
        for c in v['工况']:
            row=r.get('专项',{}).get(k,{}).get(c,{})
            for field in ['图面位置','依据',*CAT[k][1:]]:
                if not isinstance(row.get(field),str) or len(row[field].strip())<3:bad.append(k+'/'+c+' 缺'+field)
            if row.get('结论')!='通过':bad.append(k+'/'+c+' 未通过')
    require(active,'无适用专项')
    if 'L03' in active and '苗木表' not in plan.get('参数',{}):bad.append('缺苗木表')
    roles=set(plan.get('联查',[]))|set(r.get('联查',{}))
    if 'L16' in active:roles.update(['三维','视觉'])
    if plan.get('漫游'):roles.add('动画')
    ctx=make_context(d)
    out['联查']={}
    for role in sorted(roles):
        item=r['联查'][role]
        require(item.get('同版对照','').strip(),'缺同版对照')
        if role=='视觉':
            script=Path(__file__).resolve().parents[2]/'mechanical-visuals/scripts/garden.py'
            if not script.exists():script=script.parents[1]/'skills/mechanical-visuals/scripts/garden.py'
            out['联查'][role]=json.loads(subprocess.check_output([sys.executable,'-B','-X','utf8',str(script),str(artifact(item)),str(artifact(item['复核']))],input=json.dumps(ctx),encoding='utf8',timeout=45))
        else:out['联查'][role]=linked(role,item,ctx)
    artifact(r['底图'])
    return out

def make_context(d):
    p=d['园林计划']
    ctx=context(dict(p,专项={k:v for k,v in p['专项'].items() if v.get('工况')}),d['对象'],d['摘要'])
    import hashlib
    ctx['计划摘要']=hashlib.sha256(json.dumps([p,d['园林复核']['底图']['摘要']],sort_keys=True,allow_nan=False).encode()).hexdigest()
    return ctx

if __name__=='__main__':
    if sys.argv[1]=='--template':
        p=Path(sys.argv[2]).resolve(strict=True)
        plan=dict(专项={k:dict(工况=['场地A']) for k in CAT},参数={'苗木表':{}},漫游=False,联查=[])
        review=dict(底图=dict(文件=str(p),摘要=sha(p)),专项={},联查={})
        for k,v in CAT.items():
            review['专项'][k]={'场地A':dict.fromkeys(['图面位置','依据',*v[1:],'结论'],'')}
        print(json.dumps(dict(对象=p.name,摘要=sha(p),园林计划=plan,园林复核=review),ensure_ascii=False,indent=2))
        sys.exit()
    path=Path(sys.argv[1])
    result=measure(path,json.loads(Path(sys.argv[2]).read_text('utf-8-sig')) if len(sys.argv)>2 else {}) if path.suffix.lower()=='.dxf' else inspect_doc(json.loads(path.read_text('utf-8-sig')))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if len(sys.argv)>3:
        with open(sys.argv[3],'x',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f);w.writerow(['类别','分项','数量或状态'])
            for k,v in result.items():
                for j,n in (v.items() if isinstance(v,dict) else [('',v)]):
                    w.writerow([k,"'"+j if j.lstrip().startswith(('=','+','-','@')) else j,n])
    sys.exit(int(bool(result['偏差'])))
