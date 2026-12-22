"""Rescan reviewed files on release. Resolve findings against exact file content."""
from pathlib import Path
from ledger import sha, need
from screen import screen


def enforce(path, review):
    p = Path(path)
    ext = p.suffix.lower()
    if ext not in (".pdf",".step",".stp",".dxf",".sldprt",".sldasm",".slddrw",".ipt",".iam",".catpart",".catproduct",".catdrawing",".prt",".x_t",".x_b",".iges",".igs"):
        return
    digest = sha(p)
    records = review.get("初筛",{}).get(digest,{})
    if ext in (".pdf",".step",".stp",".dxf"):
        issues = screen(p)
        need(not any("无法提取文字" in issue for issue in issues),p.name+" 存在不可检索页，检查导出方式")
    else:
        issues = ["原生接口实测"]
    missing = []
    for msg in issues:
        row = records.get(msg,{})
        if row.get("状态")!="已复核" or not all(str(row.get(k) or "").strip() for k in ("位置","依据","实测")):
            missing.append(msg)
    need(not missing, p.name+" "+digest+" 缺逐项初筛处置\n"+"\n".join(missing))
    need(sha(p)==digest,"初筛期间文件变化")
