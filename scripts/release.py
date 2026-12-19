from pathlib import Path
import sys,zipfile,hashlib,io,contextlib
from ledger import run,load,need,sha

def release(mode,root,stage,out=None):
 need(mode in ("preview","final"),"须指定 preview 或 final")
 root,stage=Path(root).resolve(),Path(stage).resolve()
 with contextlib.redirect_stdout(io.StringIO()):
  run(root,'verify')
 rev=sorted(root.glob('R[0-9][0-9][0-9][0-9].json'))[-1].stem
 review=load(root/(rev+'.复核.json'))
 need(review['用途']==mode,'复核用途不匹配')
 paths={}
 for entries in review['核对'].values():
  for row in entries.values():
   p=Path(row['文件']).resolve()
   need(row['状态']=='通过' and sha(p)==row['摘要'],'无效记录')
   paths[p]=row['摘要']
 files={}
 for f in stage.rglob('*'):
  need(not f.is_symlink() and stage in f.resolve().parents,'禁止外部链接')
  if not f.is_file():continue
  need(f.suffix.lower() not in {'.md','.markdown','.zip','.rar','.7z','.bak','.tmp'},'交付区含旧包或内部文件')
  files[f.resolve()]=f.relative_to(stage).as_posix()
 need(files and set(files)==set(paths),'暂存文件与复核清单不一致')
 from preflight import enforce
 for p in files:
  enforce(p,review)
  if mode=='preview':
   need(p.suffix.lower() in ('.pdf','.png') and '预览' in p.stem,'预览须为带预览标识的 PDF 或 PNG')
   import pymupdf as fitz
   with fitz.open(str(p)) as doc:
    pages=review['逐页'][files[p]]
    need(doc.page_count>0 and len(pages)==doc.page_count,'逐页检查数量不符')
    for n,page in enumerate(doc):
     page.get_pixmap(matrix=fitz.Matrix(.15,.15))
     rec=pages[n]
     need(rec['页']==n+1 and rec['图面']=='通过' and rec['水印']=='通过' and rec['证据'].strip(),'缺图面或水印检查')
  if p.suffix.lower() not in ('.dwg','.dxf'):continue
  from check_cad import check
  audits=review['逐图'][files[p]]
  need(isinstance(audits,list) and audits,'缺逐图记录')
  for a in audits:
   enforce(a['回读'],review)
   enforce(a['打印'],review)
   issues=check(Path(a['计划']),load(Path(a['复核'])),p,Path(a['回读']),Path(a['打印']))
   need(not issues,str(issues))
 if mode=='preview':
  need(review.get('源图核查'),'预览缺源图核查')
  for a in review['源图核查']:
   src=Path(a['源图'])
   need(sha(src)==a['摘要'] and a['证据'].strip() and a['状态']=='通过','源图未核实')
   enforce(src,review)
   if src.suffix.lower() in ('.dwg','.dxf'):
    from check_cad import check
    enforce(a['回读'],review)
    enforce(a['打印'],review)
    issues=check(Path(a['计划']),load(Path(a['复核'])),src,Path(a['回读']),Path(a['打印']))
    need(not issues,str(issues))
 for p in files:need(sha(p)==paths[p],'文件变化')
 if out:
  out=Path(out).resolve()
  need(stage not in out.parents and out.suffix.lower()=='.zip','请在暂存区外指定新 ZIP')
  with out.open('x+b') as stream:
   try:
    with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as z:
     for p,name in files.items():
      data=p.read_bytes()
      need(hashlib.sha256(data).hexdigest()==paths[p],'打包时文件变化')
      z.writestr(name,data)
    from archive_check import compare
    stream.flush()
    stream.seek(0)
    issues=compare(stream,{name:paths[p] for p,name in files.items()})
    need(not issues,str(issues))
   except BaseException:
    stream.close();out.unlink();raise
 print('核验完成，文件数',len(files))
if __name__=='__main__':
 try:release(*sys.argv[1:])
 except Exception as e:sys.exit('停止交付 '+str(e))
