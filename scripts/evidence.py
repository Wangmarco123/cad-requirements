"""Independent evidence checks. No OCR, design inference or external access."""
import math
import re
from pathlib import Path

NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)"
SEGMENT = re.compile(r"^(\S*轴)\s+(\d+)\s+" + r"\s+".join([f"({NUMBER})"] * 4) + r"(?=\s|$)")
TUPLE = re.compile(r"第(\d+)段[，, ]*直径、长、起止[（(]" +
                   r"\s*[,，]\s*".join([f"({NUMBER})"] * 4) + r"[)）]")


def segment_issues(active, rows):
    """Compare only labelled legacy tuples. Group repeated rows per segment."""
    problems = set()
    for key, item in active.items():
        target = SEGMENT.match(item["要求"])
        if not target:
            continue
        for row in rows.get(key, {}).values():
            actual = TUPLE.search(row.get("证据", ""))
            if not actual:
                continue
            name = f"{target[1]}第{target[2]}段"
            if target[2] != actual[1]:
                problems.add(name + " 段号与证据不符")
            for field, old, new in zip(("直径","长度","起点","终点"),
                                       target.groups()[2:], actual.groups()[1:]):
                if float(old) != float(new):
                    problems.add(f"{name} {field} 要求 {old}，证据 {new}，复核变更依据")
            _, length, start, end = map(float, actual.groups()[1:])
            if abs(end-start-length) > 1e-6:
                problems.add(name + " 证据起止与长度不闭合")
    return sorted(problems)


def pdf_issues(path, rules):
    import pymupdf
    problems = []
    if not isinstance(rules, list) or not rules:
        raise ValueError("PDF 检查项为空")
    with pymupdf.open(str(path)) as doc:
        if not doc.is_pdf:
            raise ValueError("需原始可搜索 PDF")
        for rule in rules:
            title = rule["名称"]
            n = rule["页"]
            if not 1 <= n <= len(doc):
                raise ValueError("页号越界")
            page = doc[n-1]
            width, height = page.rect.width, page.rect.height
            if rule["类型"] == "视图文字":
                x0,y0,x1,y1 = rule["区域"]
                if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
                    raise ValueError("无效视图区")
                tokens = []
                for word in page.get_text("words"):
                    box = pymupdf.Rect(word[:4]) * page.rotation_matrix
                    if x0 <= (box.x0+box.x1)/(2*width) <= x1 and y0 <= (box.y0+box.y1)/(2*height) <= y1:
                        tokens.append(word[4])
                for token in rule["必含"]:
                    if token not in tokens:
                        problems.append(f"{title} 第{n}页指定区域未检出独立文字 {token}，需目视复查")
                if not rule["必含"]:
                    raise ValueError("缺少目标文字")
            elif rule["类型"] == "简化齿轮":
                cx, cy = rule["圆心"]
                radius = rule["采样半径"]
                limit = rule["最大扇区数"]
                if not (0 < radius < min(cx, cy, width-cx, height-cy) and 0 <= limit < 72):
                    raise ValueError("采样圆或扇区上限无效")
                sectors = set()
                near = 0
                for drawing in page.get_drawings():
                    for line in drawing["items"]:
                        if line[0] != "l":
                            continue
                        a,b = line[1] * page.rotation_matrix, line[2] * page.rotation_matrix
                        r1,r2 = (math.hypot(q.x-cx,q.y-cy) for q in (a,b))
                        if min(abs(r1-radius),abs(r2-radius)) < radius*.05:
                            near += 1
                        if min(r1,r2) < radius <= max(r1,r2):
                            q = a+(b-a)*((radius-r1)/(r2-r1))
                            sectors.add(int((math.degrees(math.atan2(q.y-cy,q.x-cx))%360)//5))
                if near < 36:
                    problems.append(title+" 缺少可评估的矢量线段")
                elif len(sectors) > limit:
                    problems.append(f"{title} 齿带穿越 {len(sectors)}/72 扇区，复查是否误用实体齿形")
            elif rule["类型"] == "连续圆轮廓":
                cx, cy = rule["圆心"]
                radius, tol = rule["半径"], rule["容差"]
                minimum = rule["最小覆盖率"]
                if not (0 < tol < radius and 0 < minimum <= 1):
                    raise ValueError("圆轮廓参数无效")
                bins = set()
                for drawing in page.get_drawings():
                    for line in drawing["items"]:
                        if line[0] != "l":
                            continue
                        a,b = line[1] * page.rotation_matrix, line[2] * page.rotation_matrix
                        if max(abs(math.hypot(p.x-cx,p.y-cy)-radius) for p in (a,b,(a+b)*0.5)) > tol:
                            continue
                        # Sample arc-like chords, never count a long diameter as an arc.
                        steps = max(1,math.ceil(abs(b-a)*360/(math.pi*radius)))
                        for i in range(steps+1):
                            p = a+(b-a)*(i/steps)
                            bins.add(int(math.degrees(math.atan2(p.y-cy,p.x-cx))%360))
                if len(bins)/360 < minimum:
                    problems.append(f"{title} 第{n}页圆周覆盖 {len(bins)}/360，复查简化轮廓或矢量格式")
            else:
                raise ValueError("未知检查类型")
    return problems


def native_issues(doc):
    if not doc.query("DIMENSION"):
        return ["未发现原生 DIMENSION，检查是否炸开标注或转为轮廓"]
    return []


if __name__ == "__main__":
    import json,sys
    try:
        file = Path(sys.argv[1])
        if file.suffix.lower()==".dxf":
            import ezdxf
            issues=native_issues(ezdxf.readfile(file))
        else:
            issues=pdf_issues(file,json.loads(Path(sys.argv[2]).read_text(encoding="utf-8-sig")))
    except Exception as error:
        sys.exit("无法检查 "+str(error))
    print("\n".join(issues) if issues else "指定筛查项未报警，仍需复查实际图面")
    sys.exit(int(bool(issues)))
