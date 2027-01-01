import json,sys,hashlib
from pathlib import Path
def load(p):return json.loads(p.read_text(encoding="utf-8-sig"))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(v,msg):
 if not v:raise ValueError(msg)
def continuous(a):
 return a.get("专项")=="无级主传动" or (a.get("专项")!="局部复绘" and any(t in a["要求"] for t in ("无级变速主传动","无级调速主传动","无级主传动")))
def run(folder,mode):
 root=Path(folder).resolve()
 active={};seen=set();history=[]
 files=sorted(root.glob("R[0-9][0-9][0-9][0-9].json"))
 need(files,"没有项目要求")
 for n,f in enumerate(files,1):
  need(f.stem==f"R{n:04d}","缺少历史轮次")
  d=load(f); history.append(sha(f))
  need(d["来源"] and all(x.strip() for x in d["来源"]),"缺来源目录")
  mapped=set()
  for a in d["新增"]:
   k=a["编号"]
   need(k.strip() and k not in seen and a["来源"] in d["来源"] and a["要求"].strip() and a["对象"] and all(x.strip() for x in a["对象"]),"重复编号或信息不全 "+k)
   active[k]=a;seen.add(k);mapped.add(a["来源"])
  for k,a in d["变更"].items():
   need(k in active and k not in [i["编号"] for i in d["新增"]] and a["依据"].strip() and a["来源"] in d["来源"] and (a["替代"]=="明确取消" or a["替代"] in [i["编号"] for i in d["新增"]]),"变更缺依据 "+k)
   mapped.add(a["来源"]);del active[k]
  for k,v in d.get("无新增",{}).items():
   need(v.strip(),"无新增缺原因");mapped.add(k)
  need(mapped==set(d["来源"]),"来源未逐项处理 "+f.name)
 need(active,"没有有效要求")
 version=hashlib.sha256(''.join(history).encode()).hexdigest()
 print(json.dumps({"版本":version,"有效要求":active},ensure_ascii=False,indent=2))
 from architecture import required as building,verify as building_verify
 from building_release import required as bim,verify as bim_verify
 from setting_out import required as setting,verify as setting_verify
 from specialties import suggest
 from creation import verify as check_creation
 check_creation(active)
 import plough
 import graduation_design as grad
 import arm_audit
 import conveyor
 import civil_suite as civil
 import fusion
 if mode=="plan":
  for k,a in active.items():
   if a.get('专业') in ('13','14') or '制造计划' in a:
    print(k,'制造联查',list(fusion.search(str(a['要求'])))[:10],file=sys.stderr)
    if '制造计划' in a:fusion.compute(a['制造计划'])
   if civil.suggest(a['要求']) or a.get('专业') in civil.PRO or '土木计划' in a:
    print(k,'建筑土木 B01–B16',civil.suggest(a['要求']),file=sys.stderr)
    if '土木计划' in a:civil.validate(a)
   if "网带" in a["要求"] or "网带计划" in a:
    print(k,"网带传动 见 references/网带传动.md",file=sys.stderr)
    if "网带计划" in a:
     import mesh_drive
     mesh_drive.check(**a["网带计划"])
   if conveyor.applies(a) or any(t in a["要求"] for t in ("带式输送机","皮带输送机","刮板链输送机","滚筒链输送机","动力辊道")):
    print(k,"输送机械 见 references/输送机械.md，整机设计登记输送计划，单件按适用特征核查",file=sys.stderr)
    if "输送计划" in a:conveyor.validate(a)
   if plough.applies(a):
    print(k,"铧式犁曲面，登记犁体计划与逐对象犁体复核",file=sys.stderr)
    if "犁体计划" in a:plough.calculate(a["犁体计划"])
   if arm_audit.applies(a):
    print(k,"机械臂计划 核选行、关节、力矩与图量，见 references/机械臂.md",file=sys.stderr)
    if "机械臂计划" in a:arm_audit.plan(a)
   scopes=grad.routes(a)
   if scopes or "机械专项计划" in a:
    print(k,"机械专项计划",sorted(scopes),"按适用性核 G01–G16、T09–T24，登记另法及不适用依据",file=sys.stderr)
    if "机械专项计划" in a:grad.plan(a)
   if "型架计划" in a or "装配型架" in a["要求"]:print(k,"核对型架计划及装配工艺、引用与步骤证据",file=sys.stderr)
   from landscape import garden
   if setting(a):print(k,"02 装饰放线 逐对象提交放线计划和放线复核",file=sys.stderr)
   if bim(a):print(k,'建筑三维 BIM01–BIM18 逐对象建计划及原生回读',file=sys.stderr)
   if building(a):print(k,'建筑 A01–A08 按对象提交建筑计划和建筑复核',file=sys.stderr)
   if garden(a['要求']):print(k,'第八专业 园林 L01–L16',file=sys.stderr)
   if "市政检查" in a or any(t in a["要求"] for t in ("道路竖向","道路横断面","交叉口","桥跨","管线净距")):
    print(k,"04 道路桥梁市政，按适用项建立市政检查",file=sys.stderr)
   if "传动计划" in a or "二级圆柱" in a["要求"] or "分流式" in a["要求"]:
    print(k,"整套传动核查按对象登记传动计划，单图另核适用项",file=sys.stderr)
   if "机电计划" in a or a.get("专项")=="机电" or any(x in a["要求"].upper() for x in ("PLC","步进梁","输送","双曲柄","同步带","梯形图","自动送料")):
    print(k,"T01–T08、P01–P12 按工况选择机电计划，非适用项另记依据",file=sys.stderr)
    if "机电计划" in a:
     from mechatronics import calculate
     calculate(a["机电计划"])
   if "夹具计划" in a or any(t in a["要求"] for t in ("专用夹具","夹具装配","夹具体","铣床夹具")):
    print(k,"J01–J12 先核夹具工况和适用性，登记夹具计划",file=sys.stderr)
   if continuous(a) or any(t in a["要求"] for t in ("制造综合课程设计","恒功率调速","加工仿真","仿真加工")):
    if a.get("机床计划",{}).get("cases",{}).get("V"):
     from machine_tool import calculate as machine_calculate
     machine_calculate(a["机床计划"]["cases"])
    print(k,"V01–V18 无级主传动按机床计划 cases.V 登记，数控和仿真按实际范围核查",file=sys.stderr)
   if "机床计划" in a or a.get("专项")=="机床" or any(t in a["要求"] for t in ("主轴箱","机床主轴","变速箱","毛坯图","工艺尺寸链")):
    print(k,"机械 M01–M12 按适用工况建机床计划和机床复核",file=sys.stderr)
   hits=suggest(a["要求"])
   if hits:print(k,"建议专项",",".join(hits),file=sys.stderr)
  return
 need(mode=="verify","命令错误")
 result=load(root/(files[-1].stem+".复核.json"))
 need(result["版本"]==version,"记录已变更，需重新检查")
 need(set(result["核对"])==set(active),"要求编号不匹配")
 from municipal import audit
 for k,a in active.items():
  if "市政检查" in a:
   _,errors=audit(a["市政检查"])
   need(not errors,k+" 市政检查 "+str(errors))
 from evidence import segment_issues,pdf_issues
 check_creation(active,result["核对"])
 problems=segment_issues(active,result["核对"])
 cards={k for k,a in active.items() if "工序计划" in a}
 if cards or "工序回读" in result:
  from process_cards import check as check_cards
  obs=result.get("工序回读",{})
  need(isinstance(obs,dict) and set(obs)==cards,"工序回读与计划编号不一致")
  for code in sorted(cards):
   check_cards(active[code]["工序计划"], obs[code])
 for k,a in active.items():
  if result.get("用途","final")=="final" and ("装配型架" in a["要求"] or a.get("专项")=="航空型架"):
   if any(Path(r.get("文件","")).suffix.lower()==".catproduct" for r in result["核对"][k].values()):
    need("型架计划" in a,k+" 缺型架计划")
  if "型架计划" in a or any("型架复核" in r for r in result["核对"][k].values()):
   from airframe import verify as verify_frame
   need(set(a.get("型架计划",{}))==set(a["对象"]),k+" 型架计划不全")
   for obj in a["对象"]:verify_frame(a["型架计划"][obj],result["核对"][k][obj])
  mineral = "选矿计划" in a or a.get("专业")=="07"
  if mineral:
   from mineral import audit
   need("选矿计划" in a,k+" 缺选矿计划")
   problems.extend(k+" "+m for m in audit(a["选矿计划"])["偏差"])
  rules=a.get("图面检查",{})
  need(isinstance(rules,dict) and set(rules)<=set(a["对象"]),"图面检查对象不匹配 "+k)
  need(set(result["核对"][k])==set(a["对象"]),"交付对象不匹配 "+k)
  if conveyor.applies(a) or any("输送复核" in r for r in result["核对"][k].values()):
   need("输送计划" in a,k+" 缺输送计划")
   conveyor.verify(a,result["核对"][k])
  if plough.applies(a) or any("犁体复核" in r for r in result["核对"][k].values()):
   plough.verify(a,result["核对"][k])
  if arm_audit.applies(a) or any("机械臂复核" in r for r in result["核对"][k].values()):
   need("机械臂计划" in a,k+" 缺机械臂计划")
   arm_audit.verify(a,result["核对"][k])
  if grad.routes(a) or "机械专项计划" in a or any("机械专项复核" in r for r in result["核对"][k].values()):
   grad.verify(a,result["核对"][k])
  if "机电计划" in a or a.get("专项")=="机电" or any("机电复核" in r for r in result["核对"][k].values()):
   from mechatronics import verify as mechatronics_verify
   need("机电计划" in a,k+" 缺机电计划")
   mechatronics_verify(a["机电计划"],result["核对"][k])
  if "夹具计划" in a or a.get("专项")=="夹具" or any("夹具复核" in r for r in result["核对"][k].values()):
   from fixture import verify as fixture_verify
   need("夹具计划" in a,k+" 缺夹具计划")
   fixture_verify(a["夹具计划"],result["核对"][k])
  if continuous(a):
   need(a.get("机床计划",{}).get("cases",{}).get("V"),k+" 缺无级主传动工况")
  if "机床计划" in a or a.get("专项")=="机床" or any("机床复核" in r for r in result["核对"][k].values()):
   from machine_tool import verify as machine_verify
   need("机床计划" in a,k+" 缺机床计划")
   machine_verify(a["机床计划"],result["核对"][k])
  for obj in a["对象"]:
   row=result["核对"].get(k,{}).get(obj,{})
   if not (row.get("状态")=="通过" and row.get("位置","").strip() and row.get("证据","").strip()):
    problems.append(k+" 未通过 "+obj+"（"+str(row.get("状态","缺状态"))+"，请核对状态、位置和证据）")
    continue
   path=Path(row["文件"])
   need(path.is_absolute() and path.stat().st_size>0 and sha(path)==row["摘要"],k+" 交付文件已变化")
   if a.get('专业') in ('13','14') or '制造计划' in a or '制造复核' in row:
    fusion.verify(a,row,obj,result.get('用途','final'))
   if a.get('专业') in civil.PRO or '土木计划' in a or '土木复核' in row or civil.suggest(a['要求']):
    need('土木计划' in a and '土木复核' in row,k+' 缺土木计划或复核')
    civil.verify(a,row,obj,result.get('用途','final'))
   if "传动计划" in a or "传动复核" in row:
    from geartrain import verify as gear_verify
    need(set(a["传动计划"])==set(a["对象"]), "传动计划对象不全")
    plan=a["传动计划"][obj]
    report=row["传动复核"]
    need(plan["layout"]==report["layout"] and set(plan["links"])<=set(report["links"]), "传动计划不匹配")
    need(all(report.get(f)==v for f,v in plan["inputs"].items()) and
         {"F","v","D","hours","speedTolerance"}<=plan["inputs"].keys(), "传动输入已改变")
    gear_verify(report,row["摘要"])
   if bim(a) or "建筑三维复核" in row:
    plans=a.get("建筑三维计划",{})
    need(set(plans)==set(a["对象"]),k+" 缺建筑三维计划")
    bim_verify(plans[obj],row.get("建筑三维复核"),row["摘要"],path.suffix.lower() in (".pdf",".png",".jpg",".jpeg",".mp4"))
   if setting(a) or "放线复核" in row:
    plans=a.get("放线计划",{})
    need(set(plans)==set(a["对象"]), k+" 缺放线计划或对象不符")
    setting_verify(plans[obj],row["放线复核"],row["摘要"],obj,path)
   if building(a) or "建筑复核" in row:
    plans=a.get("建筑计划",{})
    need(set(plans)==set(a["对象"]), k+" 建筑计划与对象不匹配")
    building_verify(plans[obj],row.get("建筑复核"),row["摘要"],obj)
    if path.suffix.lower()==".dxf":
     need(row["建筑复核"]["程序报告"]["回读摘要"]==row["摘要"],"直接交付的DXF版本不一致")
   if "原生打印计划" in a or "原生打印复核" in row or a.get("原生打印必查") is True:
    from native_plot import verify as plot_verify
    plans=a.get("原生打印计划",{})
    need(set(plans)==set(a["对象"]), k+" 原生打印计划与对象不匹配")
    need(row.get("原生打印复核"), k+" 缺原生打印复核")
    plot_verify(plans[obj],row["原生打印复核"],path)
    if "建筑复核" in row:
     need(row["原生打印复核"]["程序报告"]["回读摘要"]==row["建筑复核"]["程序报告"]["回读摘要"], "建筑与打印回读不一致")
   from landscape import garden,inspect_doc
   if garden(a['要求']) or a.get('专业')=='08' or '园林计划' in a or '园林复核' in row:
    plan=a['园林计划']
    review=row['园林复核']
    if path.suffix.lower()=='.dxf':need(review['底图']['摘要']==row['摘要'],'算量底图不符')
    if path.suffix.lower() in ('.png','.jpg','.jpeg','.webp','.mp4','.avi','.mov','.mkv','.webm','.m4v','.step','.stp','.obj','.stl','.glb','.ply'):
     role='视觉' if path.suffix.lower() in ('.png','.jpg','.jpeg','.webp') else '动画' if path.suffix.lower() in ('.mp4','.avi','.mov','.mkv','.webm','.m4v') else '三维'
     need(review['联查'][role]['摘要']==row['摘要'],'联查对象不符')
    if '漫游' in a['要求']:need(plan.get('漫游'),'缺漫游联查')
    report=inspect_doc(dict(对象=obj,摘要=row['摘要'],园林计划=plan,园林复核=review))
    problems.extend(k+' '+m for m in report['偏差'])
   from engineering import audit as engineering_audit,roles_for
   hits=suggest(a["要求"])
   if hits or "工程计划" in a or "工程复核" in row:
    need("工程计划" in a and "工程复核" in row,k+" 缺工程计划或工程复核 "+",".join(hits))
    roles=roles_for(path,a['要求'])
    report=engineering_audit(a["工程计划"],row["工程复核"],obj,row["摘要"],result.get("用途","final"),hits,roles)
    problems.extend(k+" "+obj+" "+msg for msg in report["偏差"])
    print(json.dumps({"工程对象":obj,**report},ensure_ascii=False),file=sys.stderr)
   if mineral:
    proof=row.get("选矿复核",{})
    for field in ("图例依据","物流与平衡","设备与图面"):
     text=proof.get(field)
     need(isinstance(text,str) and len(text.strip())>=10,k+" 缺选矿复核 "+field)
    if a.get("图块对照"):
     from mineral_blocks import compare
     dxf=path if path.suffix.lower()==".dxf" else Path(row["选矿DXF"])
     need(dxf.is_absolute() and dxf.suffix.lower()==".dxf" and
          sha(dxf)==row.get("选矿DXF摘要",row["摘要"]),k+" 回读图已变化")
     problems.extend(k+" "+m for m in compare(a["选矿计划"],dxf))
   from actual_dims import required,review
   if required(a):
    problems.extend(k+" "+obj+" "+msg for msg in review(path,row))
   if obj in rules:
    problems.extend(k+" "+issue for issue in pdf_issues(path,rules[obj]))
 need(not problems,"\n".join(problems))
 print("记录覆盖检查通过，工程判断仍须逐项实查")
if __name__=="__main__":
 try:run(*sys.argv[1:])
 except Exception as e:sys.exit("未通过 "+str(e))
