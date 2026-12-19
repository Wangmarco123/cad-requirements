"""机械零件实际尺寸复核。文本命中只定位风险，不证明尺寸闭环。"""
import re
import unicodedata


def required(item):
    text = re.sub(r"\s+", "", item["要求"]).replace("实际的尺寸","实际尺寸")
    return (item.get("标注方式") == "实际尺寸" or bool(re.search(
        r"坐标.{0,12}(?:换|改|转).{0,8}实际尺寸|(?:禁止|不得|不用|不要|不准)(?:使?用|采用)?坐标(?:表|标注|尺寸|代替|替代|[，。；,;]|$)|实际尺寸.{0,8}替代坐标", text)))


def signals(values):
    cells = [unicodedata.normalize("NFKC", re.sub(r"\s+", "", t)).upper()
             for t in values if t.strip()]
    text = "|".join(cells)
    compact = text.replace("|", "")
    hits = []
    if re.search(r"坐标表|坐标清单|坐标与尺寸说明|坐标取轴|(?:孔位|孔心|圆心|三点|端点|弧段|中点|起点|终点|节点|轴段|槽中心|定位|特征|点位|点号|[XYZ])坐标",compact):
        hits.append("坐标表或特征坐标")
    if re.search(r"(?:^|[|,;/])X[|,;/]Y(?:[|,;/]Z)?(?:$|[|,;/])",text) or any(c=="XYZ" for c in cells):
        hits.append("XY 或 XYZ 表头")
    number = r"[+-]?\d+(?:\.\d+)?"
    if re.search(r"(?<![0-9])X[:=]?"+number+r"[,;|]?Y[:=]?"+number,text) or re.search(
            r"\("+number+","+number+","+number+r"\)",compact):
        hits.append("成组坐标值")
    pair = r"\("+number+r","+number+r"\)"
    if len(re.findall(pair,text))>=2 or re.search(
            r"(?:[A-Z]\d*|孔心|圆心|起点|终点|点\d*)[:=]?"+pair,text):
        hits.append("二维定位点列，核对是否以坐标代替尺寸")
    return hits


def layout_signals(space):
    def visible(e):
        layer = space.doc.layers.get(e.dxf.layer) if e.dxf.layer in space.doc.layers else None
        return not e.dxf.get("invisible",0) and (layer is None or
            (not layer.is_off() and not layer.is_frozen() and layer.dxf.plot))
    values = []
    visited = set()

    def scan(layout, depth):
        for e in layout.query("TEXT MTEXT INSERT DIMENSION"):
            if not visible(e):
                continue
            if e.dxftype()=="DIMENSION":
                if e.dimtype==6:
                    yield "坐标标注 "+e.dxf.handle
            elif e.dxftype()=="INSERT":
                values.extend(a.dxf.text for a in e.attribs if visible(a) and not a.is_invisible)
                name = e.dxf.name
                if name in visited:
                    continue
                block = e.block()
                if block is None or depth>=32 or block.block.dxf.flags & 12:
                    yield "块 "+name+" 未展开，需原软件核对坐标与直接尺寸"
                    continue
                visited.add(name)
                yield from scan(block, depth+1)
            else:
                values.append(e.plain_text())

    yield from scan(space, 0)
    yield from signals(values)


def review(path, row):
    issues = []
    if path.suffix.lower()==".pdf":
        import pymupdf
        with pymupdf.open(str(path)) as doc:
            for page in doc:
                issues.extend(f"第{page.number+1}页 {h}" for h in signals(page.get_text().splitlines()))
    elif path.suffix.lower()==".dxf":
        import ezdxf
        for space in ezdxf.readfile(path).layouts:
            issues.extend(space.name+" "+h for h in layout_signals(space))
    proof = row.get("实际尺寸复核", {})
    for key in ("统一基准","逐特征实测与图面尺寸","坐标清除及打印复查"):
        value = proof.get(key)
        if not isinstance(value,str) or value.strip() in ("","通过","无","已核","不适用"):
            issues.append("缺少实际尺寸证据 "+key)
    return issues
