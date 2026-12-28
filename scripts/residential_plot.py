"""为 A2 横向合成样图生成 AutoCAD 打印命令，独立复查打印文件。"""
from pathlib import Path
import re
import pymupdf as pdf


def commands(pages):
    if not pages or len(set(pages))!=len(pages):
        raise ValueError("图号为空或重复")
    lines=["_.AUDIT","_N"]
    for p in pages:
        if not re.fullmatch(r"S[0-9]+",p):
            raise ValueError("仅允许 S 加数字")
        lines.extend(["_.-LAYOUT","_S",p,"_.REGENALL","_.-PLOT","_Y","",
                      "DWG To PDF.pc3","ISO_full_bleed_A2_(594.00_x_420.00_MM)",
                      "_M","_L","_N","_L","1=1","0,0","_Y","monochrome.ctb",
                      "_Y","_N","_N","_N",p+".pdf","_N","_Y"])
    return "\n".join(lines)


def inspect_pdf(folder, spec):
    """检查原生 PDF 各净区是否有内容与图名，不替代人工核对。"""
    path=Path(folder)/(spec["图号"]+".pdf")
    w,h=spec["纸张"]
    factor=72/25.4
    with pdf.open(path) as doc:
        page=doc[0]
        if len(doc)!=1 or abs(page.rect.width/factor-w)>0.5 or abs(page.rect.height/factor-h)>0.5:
            raise ValueError("打印图幅不符")
        raw="".join(page.get_text().split())
        for item in spec.get("必见文字",[]):
            if "".join(item.split()) not in raw:
                raise ValueError("打印文字不完整 "+item)
        drawings=page.get_drawings()
        found=[]
        for x,y,a,b in spec["净区"]:
            area=pdf.Rect(x,h-y-b,x+a,h-y-10)*factor
            label=pdf.Rect(x,h-y-10,x+a,h-y)*factor
            names=page.get_text(clip=label).replace(" ","")
            titles=[t for t in spec["图名"] if t.replace(" ","") in names]
            if not titles:
                continue
            title=max(titles,key=len)
            count=sum(1 for r in drawings if area.contains(r["rect"].tl) and area.contains(r["rect"].br))
            content=page.get_text(clip=area).strip()
            if count==0 and not content:
                raise ValueError(title+"视口空白")
            if "�" in content or "□" in content:
                raise ValueError(title+"疑似缺字")
            found.append(title)
        if sorted(found)!=sorted(spec["图名"]):
            raise ValueError("图名未全部检出 "+str(found))
        return found
