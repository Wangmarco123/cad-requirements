"""KiCad 10 CLI，本地只读工程副本，禁止计划指定任意程序。"""
import os,sys,json,re,subprocess,shutil,tempfile,hashlib
from pathlib import Path
from panel_cut import need
def digest(f):return hashlib.sha256(Path(f).read_bytes()).hexdigest()
def reports(p):
 out={}
 for role in ('erc','drc'):
  file=Path(p[role]);data=json.loads(file.read_text('utf-8-sig'))
  need(data.get('source') and data.get('kicad_version') and Path(data['source']).name==Path(p[role+'_source']).name,'报告未对应工程')
  groups=[s['violations'] for s in data['sheets']] if role=='erc' else [data[x] for x in ('violations','unconnected_items','schematic_parity')]
  need(groups and all(isinstance(g,list) for g in groups),'检查分组')
  out[role]=sum(map(len,groups))
  out[role+'_items']=[str(x.get('type','unknown')) for g in groups for x in g]
 return out
def run(p,allow_findings=False):
 exe=shutil.which(os.environ.get('KICAD_CLI','kicad-cli'))
 need(exe and Path(exe).name.lower() in ('kicad-cli','kicad-cli.exe'),'缺少 KiCad CLI')
 gate=os.environ.get('CAD_DESIGN_GATE')
 args=([sys.executable,gate,'--'] if gate else [])+[exe]
 def call(a,cwd):
  r=subprocess.run(args+a,cwd=cwd,stdin=subprocess.DEVNULL,capture_output=True,timeout=180,encoding='utf8',errors='replace')
  need(r.returncode==0,'KiCad 未完成 '+(r.stderr+r.stdout)[-300:])
  return r.stdout.strip()
 sch=Path(p['schematic']).resolve(strict=True);board=Path(p['board']).resolve(strict=True)
 need(sch.suffix=='.kicad_sch' and board==sch.with_suffix('.kicad_pcb'),'同名工程')
 files=[sch,board]+[sch.with_suffix(s) for s in ('.kicad_pro','.kicad_dru') if sch.with_suffix(s).exists()]
 for name in p.get('extra',[]):
  f=(sch.parent/name).resolve(strict=True)
  need(f.parent==sch.parent and f.suffix=='.kicad_sch','子图路径')
  files.append(f)
 before={f.name:digest(f) for f in files}
 with tempfile.TemporaryDirectory() as td:
  root=Path(td)
  for f in files:shutil.copyfile(f,root/f.name)
  ver=call(['version'],root)
  need(re.search(r'\b10\.\d+',ver),'仅验证 KiCad 10')
  refs={};raw={}
  for role,src,cmd in [('erc',sch,['sch','erc']),('drc',board,['pcb','drc','--schematic-parity','--all-track-errors'])]:
   target=root/(role+'.json')
   call(cmd+['--format','json','--severity-all','--output',str(target),src.name],root)
   refs[role]=target;refs[role+'_source']=src.name
   raw[role]=json.loads(target.read_text('utf-8-sig'))
  from copper77 import tracks
  result=reports(refs);result["copper"]=tracks(root/board.name)
  need(before=={f.name:digest(f) for f in files},'验证中工程变化')
  result.update(version=ver,inputs=before)
  if not allow_findings:
   need(not result['copper']['contacts'] and result['erc']==result['drc']==0,'原生报告未清零 '+str(result))
   need(sch.with_suffix('.kicad_pro').exists() and '(symbol ' in sch.read_text('utf8') and 'footprint ' in board.read_text('utf8'),'空样例不能放行')
  return result
if __name__=='__main__':
 r=run(json.loads(Path(sys.argv[1]).read_text('utf-8-sig')),True)
 print(json.dumps(r,ensure_ascii=False));sys.exit(1 if r['erc'] or r['drc'] or r['copper']['contacts'] else 0)
