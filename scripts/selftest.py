from pathlib import Path
import sys,json,tempfile,subprocess,hashlib,zipfile
import pymupdf as pdf
script=Path(__file__).resolve().parent
for test in ("test_mesh_drive.py", "test_conveyor.py", "test_reducer74.py", "test_bore_inventory.py", "test_reducer95.py", "test_compound_motion.py", "test_mechanism_cycle.py"):
    subprocess.run([sys.executable,"-B",str(script/test)],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_kinematic_review.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_architect_review.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_residential_proof.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_residential_geometry.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_residential_review.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_residential_joint.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_residential_section.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_residential_finish.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_residential_complex.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_residential_sheets.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_housing.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_architectural_zones.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_opening_support.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_architectural_joins.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_hub_slot.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_motor_drive.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_assembly_details.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_fasteners.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_arm.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_projection.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_titlegrid.py")],check=True)
subprocess.run([sys.executable,"-B",str(script/"test_plough.py")],check=True)
with tempfile.TemporaryDirectory() as tmp:
 r=Path(tmp);stage=r/'stage';stage.mkdir()
 def put(n,x):(r/n).write_text(json.dumps(x),encoding='utf8')
 def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
 put('R0001.json',dict(来源=['模拟'],新增=[dict(编号='A',来源='模拟',要求='模拟记录检查',对象=['图'])],变更={}))
 v=json.loads(subprocess.check_output([sys.executable,'-X','utf8',str(script/'ledger.py'),str(r),'plan']))['版本']
 src=r/'dummy.txt';src.write_text('test')
 p=stage/'测试预览.pdf'
 doc=pdf.open()
 for _ in range(2):doc.new_page().insert_text((30,50),'TEST ONLY')
 doc.save(p);doc.close()
 row=dict(文件=str(p),摘要=sha(p),状态='通过',位置='模拟',证据='仅测试记录逻辑')
 pages=[dict(页=i,图面='通过',水印='通过',证据='仅模拟记录，未验证视觉') for i in (1,2)]
 refs=[dict(源图=str(src),摘要=sha(src),状态='通过',证据='模拟')]
 data=dict(版本=v,用途='preview',核对={'A':{'图':row}},逐页={p.name:pages},源图核查=refs)
 def test(title,expected):
  put('R0001.复核.json',data);out=r/'test.zip'
  a=subprocess.run([sys.executable,'-X','utf8',str(script/'release.py'),data['用途'],str(r),str(stage),str(out)],capture_output=True,encoding='utf8')
  print(title,a.returncode,a.stderr.strip())
  assert (a.returncode==0)==expected and out.exists()==expected
  if expected:
   with zipfile.ZipFile(out) as z:assert z.read(p.name)==p.read_bytes()
   out.unlink()
 test('双页模拟记录齐全',True)
 pages[1]['水印']='未核';test('漏水印记录',False);pages[1]['水印']='通过'
 page=pages.pop();test('漏第二页',False);pages.append(page)
 data['源图核查']=[];test('漏源图',False);data['源图核查']=refs
 extra=stage/'old.pdf';extra.write_bytes(b'test');test('混入旧件',False);extra.unlink()
 data['用途']='final';p=p.rename(stage/'测试.pdf');row['文件']=str(p);test('正式记录',True)
 row['状态']='未核';test('正式漏项',False)

 row['状态']='通过'
 old=p.read_bytes()
 doc=pdf.open()
 doc.new_page().insert_text((30,50),'直径 87',fontname='china-s')
 p.write_bytes(doc.tobytes());doc.close();row['摘要']=sha(p)
 test('正式初筛未处理',False)
 from screen import screen
 results=screen(p)
 assert len(results)==1
 data['初筛']={sha(p):{results[0]:dict(状态='已复核',位置='模拟',依据='测试',实测='验证记录关联')}}
 test('初筛记录绑定',True)
 data['用途']='preview'
 p=p.rename(stage/'测试预览.pdf');row['文件']=str(p)
 pages.pop()
 data['初筛']={}
 test('预览初筛未处理',False)

subprocess.run([sys.executable,"-B",str(script/"test_outline.py")],check=True)
