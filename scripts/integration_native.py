"""KiCad 10 真实 CLI 回归，空白基线只用于证实命令可运行，禁止交付。"""
import json,tempfile
from pathlib import Path
from native76 import run

def demo(root,bad):
 sch=root/'sample.kicad_sch';board=root/'sample.kicad_pcb'
 wire='(wire (pts (xy 10 10)(xy 40 10)) (stroke (width 0)(type default)) (uuid "50000000-0000-4000-8000-000000000001"))' if bad else ''
 sch.write_text(f"""(kicad_sch (version 20231120) (generator "eeschema")
 (uuid "40000000-0000-4000-8000-000000000001") (paper "A4") (lib_symbols)
 {wire} (sheet_instances (path "/" (page "1"))))""",'utf8')
 traces="""(segment(start 20 20)(end 40 40)(width 1)(layer "F.Cu")(net 1))
 (segment(start 40 20)(end 20 40)(width 1)(layer "F.Cu")(net 2))""" if bad else ''
 board.write_text(f"""(kicad_pcb (version 20240108)(generator "pcbnew")
 (general (thickness 1.6))(paper "A4")
 (layers (0 "F.Cu" signal)(31 "B.Cu" signal)(44 "Edge.Cuts" user))
 (setup (pad_to_mask_clearance 0))
 (net 0 "")(net 1 "A")(net 2 "B")
 (gr_rect(start 10 10)(end 50 50)(stroke(width 0.05)(type default))(fill none)(layer "Edge.Cuts"))
 {traces})""",'utf8')
 return dict(schematic=str(sch),board=str(board))
if __name__=='__main__':
 with tempfile.TemporaryDirectory() as d:
  for bad in (False,True):
   r=run(demo(Path(d),bad),True)
   print(r,flush=True)
   if bool(r['erc'])!=bad or bool(r['drc'])!=bad:raise AssertionError('未能识别预期差异')
