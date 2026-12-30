"""Dispatch offline screenings to sibling skills. Never approves a delivery."""
import argparse,json,subprocess,sys
from pathlib import Path

CAD,VIS,MODEL,MOTION='cad-requirements','mechanical-visuals','3d-design-requirements','animation-requirements'

def routes(path):
    ext=Path(path).suffix.lower()
    if ext in ('.pdf','.dxf'):return [CAD]
    if ext in ('.step','.stp','.glb','.ply','.obj','.stl'):return [MODEL]
    if ext in ('.avi','.mp4','.mkv','.mov','.webm','.m4v'):return [MOTION,VIS]
    if ext=='.blend':return [MODEL,MOTION,VIS]
    if ext in ('.png','.jpg','.jpeg','.webp'):return [VIS]
    return []

def run(path,brief):
    root=Path(__file__).resolve().parents[2]
    p=Path(path).resolve(strict=True)
    if not p.is_file():raise ValueError('仅接收单个文件')
    result={}
    if p.name.lower().endswith(".conveyor.json"):
        try:
            import conveyor
            obj = json.loads(p.read_text("utf-8-sig"))
            check = conveyor.validate if "输送计划" in obj else conveyor.calculate
            return {CAD:{"退出码":0,"初筛":check(obj)}}
        except Exception as exc:
            return {CAD:{"退出码":1,"未核":str(exc)}}
    if p.name.lower().endswith(".reducer74.json"):
        try:
            from reducer74 import run as inspect
            data = inspect(p)
            return {CAD:{"退出码":int(bool(data["问题"])),"轴系":data}}
        except Exception as exc:
            return {CAD:{"退出码":1,"未核":str(exc)}}
    if p.name.lower().endswith(".reducer95.json"):
        try:
            from reducer95 import run as review
            data = review(p)
            return {CAD:{"退出码":int(bool(data["需复核"])), "减速器双评":data}}
        except Exception as exc:
            return {CAD:{"退出码":1,"未核":str(exc)}}
    if p.name.lower().endswith((".cycle.json", ".compound.json")):
        try:
            if p.name.lower().endswith(".compound.json"):
                from compound_motion import run as simulate
            else:
                from mechanism_cycle import run as simulate
            data=simulate(p)
            frames=data.pop("帧")
            return {CAD:{"退出码":int(bool(data["问题"])),"帧数":len(frames),"全周期":data}}
        except Exception as exc:
            return {CAD:{"退出码":1,"未核":str(exc)}}
    if p.name.lower().endswith(".kinematic.json"):
        try:
            from kinematic_review import evaluate
            data=json.loads(p.read_text("utf-8-sig"))
            target=(p.parent/data["图纸"]).resolve(strict=True)
            if target.parent!=p.parent or target.suffix.lower()!=".pdf":
                raise ValueError("使用同目录匿名 PDF")
            report=evaluate(data,target)
            return {CAD:{"退出码":int(bool(report["整改页"])),"运动简图":report}}
        except Exception as exc:
            return {CAD:{"退出码":1,"未核":str(exc)}}
    mechanism = any(k in p.stem+brief for k in ("机构简图","运动循环简图","传动方案简图","运动简图"))
    if mechanism:
        result[CAD]={"专项":"references/机构运动简图.md","未核":"须提交同版 .kinematic.json 双评记录","退出码":1}
        if routes(p)==[VIS] or p.suffix.lower()==".pdf":
            try:
                from mechanism_scan import scan
                result[CAD]["运动副候选"]=list(scan(p))
            except Exception as exc:
                result[CAD]["识别未完成"]=str(exc)
        if routes(p)==[VIS]:
            return result
    if p.name.lower().endswith(".complex.json"):
        from residential_complex import compute
        try:
            return {CAD:{"退出码":0,"几何复算":compute(json.loads(p.read_text("utf-8-sig")))}}
        except Exception as exc:
            return {CAD:{"退出码":1,"未核":str(exc)}}
    if p.name.lower().endswith(".sheets.json"):
        import tempfile
        from residential_sheets import compile_set
        try:
            data=json.loads(p.read_text("utf-8-sig"))
            if "句柄组" in data:
                return {CAD:{"退出码":1,"未核":"使用 residential_sheets.py 并指定同版 DXF"}}
            with tempfile.TemporaryDirectory() as folder:
                log=compile_set(data,Path(folder)/"home.dxf")
            return {CAD:{"退出码":0,"实际视口":log,"范围":"生成回读，未验证打印及构造"}}
        except Exception as exc:
            return {CAD:{"退出码":1,"未核":str(exc)}}
    if p.name.lower().endswith(".housing.json"):
        import housing, ezdxf
        try:
            data=json.loads(p.read_text("utf-8-sig"))
            totals, issues=housing.audit(data)
            doc=ezdxf.new("R2010")
            positions=housing.layout(data,doc)
            housing.library(doc,data["节点"])
            return {CAD:{"退出码":int(bool(issues)),"住宅专项":totals,"排版":positions,
                         "问题":issues,"范围":"输入数据初筛，须另核原图"}}
        except Exception as exc:
            return {CAD:{"退出码":1,"未核":str(exc)}}
    import fusion
    if p.name.lower().endswith('.fab.json'):
        return {CAD:{'制造初筛':fusion.compute(json.loads(p.read_text('utf-8-sig')))}}
    import civil_suite as civil
    if p.name.lower().endswith('.civil.json') or p.suffix.lower()=='.ifc':
        try:
            if p.suffix.lower()=='.ifc':
                data=civil.peer('model',dict(path=str(p)))
                return {MODEL:{'退出码':0,'初筛':data},CAD:{'专业':'09','建议专项':['B03','B04','B05'],'需土木计划':True}}
            data=civil.compute(json.loads(p.read_text('utf-8-sig')))
            return {CAD:{'退出码':0,'初筛':data}}
        except Exception as exc:
            return {CAD:{'退出码':1,'未核':str(exc)}}
    if p.name.lower().endswith(".plough.json"):
        import plough
        try:
            data=plough.calculate(json.loads(p.read_text("utf-8-sig")))
            return {CAD:{"退出码":0,"计算摘要":plough.digest(data),"单体阻力N":data["force_N"]}}
        except Exception as exc:
            return {CAD:{"退出码":1,"未核":str(exc)}}
    from graduation_design import plan, routes as grad_routes
    if p.name.lower().endswith(".mechanical.json"):
        try:
            return {CAD:{"退出码":0,"初筛":plan(json.loads(p.read_text("utf-8-sig")))}}
        except Exception as exc:
            return {CAD:{"退出码":1,"未核":str(exc)}}
    if p.name.lower().endswith(".mechatronics.json"):
        from mechatronics import calculate
        try:
            return {CAD:{"退出码":0,"初筛":calculate(json.loads(p.read_text("utf-8-sig")))}}
        except Exception as exc:
            return {CAD:{"未核":str(exc)}}
    if p.name.lower().endswith(".landscape.json"):
        from landscape import inspect_doc
        try:
            report=inspect_doc(json.loads(p.read_text("utf-8-sig")))
            return {CAD:{"退出码":int(bool(report["偏差"])),"初筛":report}}
        except Exception as exc:
            return {CAD:{"未核":str(exc)}}
    if p.name.lower().endswith(".engineering.json"):
        from engineering import inspect_doc
        try:
            report=inspect_doc(json.loads(p.read_text("utf-8-sig")))
            return {CAD:{"退出码":int(bool(report["偏差"])),"初筛":report}}
        except Exception as exc:
            return {CAD:{"未核":str(exc)}}
    if p.suffix.lower()==".json" and (p.name.endswith(".mineral.json") or
            any(x in brief for x in ("选矿","矿物加工","矿浆","数质量"))):
        from mineral import audit
        try:
            report=audit(json.loads(p.read_text("utf-8-sig")))
            return {CAD:{"退出码":int(bool(report["偏差"])),"初筛":report}}
        except Exception as exc:
            return {CAD:{"未核":str(exc)}}
    if routes(p)==[VIS] and any(x in brief for x in ('选矿流程图','数质量流程图','矿浆流程图','设备联系图','设备配置图','建筑图','建筑制图','平面图','立面图','剖面图','楼梯详图','楼梯间','节点详图','墙身详图','门窗详图','工序卡','工序简图','工艺过程卡','工程图','装配图','总装图','零件图','位移云图')):
        return {CAD:{'未核':'疑似图纸或分析截图，先核原生对象及图种，不套用产品配色'}}
    for name in routes(p):
        script=root/name/'scripts'/{CAD:'screen.py',VIS:'choose.py'}.get(name,'audit.py')
        if not script.is_file():
            result[name]={'未核':'缺少相邻技能入口'}
            continue
        if name==VIS and not brief.strip():
            result[name]={'未核':'缺用途，按原始资料补充，不从画面反推客户意图'}
            continue
        try:
            task=subprocess.run([sys.executable,'-B','-X','utf8',str(script),brief if name==VIS else str(p)],capture_output=True,timeout=1800)
            result.setdefault(name,{}).update({'退出码':task.returncode,'初筛':json.loads(task.stdout or task.stderr)})
        except (ValueError,OSError,subprocess.TimeoutExpired) as e:
            result[name]={'未核':type(e).__name__}
    if mechanism:
        if p.suffix.lower()==".pdf":
            import pymupdf
            try:
                with pymupdf.open(p) as doc:
                    result[CAD]["有图像且无文字层页"]=[page.number+1 for page in doc
                        if not page.get_text().strip() and page.get_images()]
            except Exception as exc:
                result[CAD]["读取失败"]=str(exc)
        result[CAD].update({"专项":"references/机构运动简图.md","需双评":True,"退出码":1})
    from specialties import suggest
    from landscape import garden,CAT
    if garden(brief):
        result.setdefault(CAD,{}).update({"专业":"08","园林专项":CAT,"需园林计划":True})
    if any(k in str(brief) for k in ('家具拆单','板件拆单','柜体排孔','全屋定制','PCB','KiCad','Gerber','激光切割','外参核查','改版对账')):
        result.setdefault(CAD,{}).update({'制造场景':list(fusion.search(str(brief)))[:10],'制造联查':'references/制造联查.md'})
    if any(x in brief for x in ("住宅设计","住宅楼","住宅施工图","住宅平面","单元式住宅","多层住宅")):
        result.setdefault(CAD,{}).update({"住宅专项":"references/住宅专项.md","需住宅复核":True})
    if civil.suggest(brief):
        result.setdefault(CAD,{}).update({'土木专项':civil.suggest(brief),'需土木计划':True})
    scopes=grad_routes({"要求":brief})
    if scopes:
        result.setdefault(CAD,{})["机械专项计划"]=sorted(scopes)
    hits=suggest(brief)
    if hits:
        result.setdefault(CAD,{}).update({"建议专项":hits,"需工程计划":True})
    return result or {'原软件':{'未核':'需原生回读或导出支持的副本'}}

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('file')
    parser.add_argument('--brief',default='')
    args=parser.parse_args()
    result=run(args.file,args.brief)
    print(json.dumps(result,ensure_ascii=False))
    sys.exit(int(any(v.get('退出码',1) or (k==VIS and (not v['初筛'].get('建议') or v['初筛'].get('需语义复核'))) for k,v in result.items())))
