"""Review instruments, not certification. Use observed openings and printed sheets."""
from hashlib import sha256
from math import isfinite
from secrets import token_hex, SystemRandom
from statistics import median


def rhythm(rows, period, tolerance):
    """Rows are ordered floors with (horizontal center,width,height) triples."""
    if not rows or not isfinite(period) or period <= 0 or not 0 <= tolerance < period:
        raise ValueError("无效模数")
    if any(not row for row in rows):
        raise ValueError("缺楼层")
    ratios, mismatches, modules = [], [], []
    for j, row in enumerate(rows):
        ordered = sorted(row)
        if len(ordered) % 2:
            raise ValueError("两单元需成对")
        n = len(ordered)//2
        for x,w,h in ordered:
            if not all(map(isfinite,(x,w,h))) or min(w,h)<=0:
                raise ValueError("洞口")
            ratios.append(w/h)
        if not j:
            base = ordered
        if len(ordered)!=len(base):
            mismatches.append((j,"数量"))
        for a,b in zip(ordered,base):
            if max(abs(u-v) for u,v in zip(a,b))>tolerance:
                mismatches.append((j,"对位",a[0]))
        for a,b in zip(ordered[:n],ordered[n:]):
            modules.append(b[0]-a[0])
            if max(abs(b[0]-a[0]-period),abs(a[1]-b[1]),abs(a[2]-b[2]))>tolerance:
                mismatches.append((j,"单元",a[0]))
    return median(modules), (min(ratios), max(ratios)), mismatches


def access(zones, obstacles, available):
    """Interior areas such as door operating zones. Boundary contact is allowed."""
    if not zones or not available.is_valid or available.area<=0:
        raise ValueError("范围")
    for p in [*zones.values(),*obstacles.values()]:
        if not p.is_valid or p.area<=0:
            raise ValueError("占用面")
    return {k: (available.covers(zone),
                [n for n,p in obstacles.items() if zone.intersection(p).area>1e-6])
            for k,zone in zones.items()}


def hierarchy(widths):
    if len(widths)<3 or not all(isfinite(v) and v>0 for v in widths):
        raise ValueError("输入由主至次的实际线宽")
    return all(a>b for a,b in zip(widths,widths[1:]))


def mask(images):
    """Pass metadata-free, identity-cropped bytes keyed by private source id."""
    if len(images)<2 or any(not isinstance(v,bytes) or not v for v in images.values()):
        raise ValueError("匿名样本不足")
    keys=list(images)
    SystemRandom().shuffle(keys)
    public, private = {}, {}
    for k in keys:
        code=token_hex(6)
        public[code]=images[k]
        private[code]=(k,sha256(images[k]).hexdigest())
    return public,private


def adjudicate(private, reviews, weights, author, limit=5):
    """Require two distinct reviewers and evidence for every score, retain disagreements."""
    if not author or len(reviews)<2 or author in reviews or not all(reviews):
        raise ValueError("审阅人不足或不独立")
    if not private or not weights or not all(isfinite(v) and v>0 for v in weights.values()):
        raise ValueError("范围")
    if any(set(r)!=set(private) for r in reviews.values()):
        raise ValueError("样本不完整")
    results={}
    for code,(source,digest) in private.items():
        marks=[]
        for r in reviews.values():
            h,points,reason=r[code]
            if h!=digest or not reason.strip() or set(points)!=set(weights):
                raise ValueError("版本或意见")
            if not all(type(v) in (int,float) and 0<=v<=100 for v in points.values()):
                raise ValueError("分值")
            marks.append(sum(points[k]*w for k,w in weights.items())/sum(weights.values()))
        results[source] = (marks, None if max(marks)-min(marks)>limit else min(marks))
    return results


def panel_gate(digest, sheets, maxima, panel, threshold=95, gap=5):
    """panel: reviewer -> (bundle sha256, {sheet: (marks, reason, unresolved)})"""
    if (len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest)
            or not sheets or len(set(sheets))!=len(sheets)
            or not 0<=threshold<=100 or not 0<=gap<=100):
        raise ValueError("版本、页序或评分范围")
    if (len(panel)!=2 or not all(i.strip() for i in panel)
            or len({i.strip().casefold() for i in panel})!=2):
        raise ValueError("须有两个独立身份")
    if any(type(n) not in (float,int) or not 0<n<=100 for n in maxima) or sum(maxima)!=100:
        raise ValueError("分值结构")
    totals = {key:[] for key in sheets}
    pending = set()
    for version,rows in panel.values():
        if version!=digest or set(rows)!=set(sheets):
            raise ValueError("混版或漏页")
        for key,(marks,note,hold) in rows.items():
            if (len(marks)!=len(maxima) or not note.strip() or type(hold) is not bool
                    or any(type(x) not in (int,float) or not 0<=x<=m for x,m in zip(marks,maxima))):
                raise ValueError("分项、意见或保留状态")
            totals[key].append(sum(marks))
            if hold:
                pending.add(key)
    for key,marks in totals.items():
        if min(marks)<threshold or max(marks)-min(marks)>gap:
            pending.add(key)
    return totals, [k for k in sheets if k in pending]
