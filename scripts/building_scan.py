"""Read-only ASCII DXF (2007+) inventory. Proxy text is untrusted."""
from pathlib import Path
from collections import Counter
from hashlib import sha256
import re
import json
import sys

TITLE = re.compile(r"平面图|剖面图|立面图|定位图|布置图|钢筋图|配筋图|详图|设计说明|层高表")
SIZE = re.compile(r"(?<![\d.])(\d{2,5})\s*[xX×*]\s*(\d{2,5})(?![\d.])")
MEMBER = re.compile(r"(?<![A-Za-z])(?:WKL|KL|LL|KZ|GZ|YBZ|JZ|L|Z|Q|C|M)\d+(?:[-(（]\d+[)）]?)?")
GRID = re.compile(r"^[A-Z]$|^\d{1,2}$|^\d+/[A-Z0-9]+$")


def proxy(data):
    # String stream alignment depends on the class. Bound the shift buffer.
    seen = set()
    for offset in range(0, len(data), 16384):
        buf = data[offset:offset+16640]
        for shift in range(8):
            raw = (int.from_bytes(buf, 'big') << shift).to_bytes(len(buf)+1, 'big')[1:]
            for start in (0, 1):
                for text in re.findall(r"[\u4e00-\u9fa5a-zA-Z0-9 ，：。/、（）()~+%.±×*-]{2,}", raw[start:].decode('utf-16le', 'ignore')):
                    if text not in seen and (TITLE.search(text) or MEMBER.search(text) or SIZE.search(text)
                            or re.search("层高|建筑高度|建筑面积|结构形式|楼层|标高|地下室|轴线|墙厚|板厚|屋面|门窗|楼梯", text)):
                        seen.add(text)
                        yield text


def records(path):
    with path.open(encoding='utf-8-sig', errors='replace') as f:
        row = []
        for line in f:
            value = next(f, None)
            if value is None:
                raise ValueError('截断的 DXF')
            code = int(line)
            if code == 0 and row:
                yield row
                row = []
            row.append((code, value.rstrip('\r\n')))
        if not row or row[0] != (0, 'EOF'):
            raise ValueError('缺少 EOF')
        yield row


def scan(path):
    counts, layers, hits, loops, frames = Counter(), Counter(), [], [], []
    section = block = ''
    types, refs = [], []
    for row in records(path):
        fields = dict(row)
        kind = fields[0]
        if kind == 'SECTION':
            section = fields[2]
        if kind == 'ENDSEC':
            section = block = ''
        if section == 'CLASSES' and kind == 'CLASS':
            types.append(fields[1])
        if section not in ('BLOCKS', 'ENTITIES'):
            continue
        if kind == 'BLOCK':
            block = fields[2]
            if fields.get(1):
                refs.append(fields[1])
        layer = fields.get(8, '')
        handle = fields.get(5, '')
        counts[kind] += 1
        layers[layer] += 1
        base = dict(paper=int(fields.get(67,0)), handle=handle, layer=layer, block=block, layout=fields.get(410, ''), kind=kind)
        if kind == 'LWPOLYLINE' and int(fields.get(70, 0)) & 1:
            pts = list(zip(*[[float(v) for c, v in row if c == key] for key in (10, 20)]))
            if len(pts) in (4, 5) and not any(float(v) for c,v in row if c == 42):
                if pts[0] == pts[-1]:
                    pts.pop()
                if len(pts) == 4 and all(float(fields.get(k,0)) == 0 for k in (210,220)) and float(fields.get(230,1)) == 1:
                    edges = [complex(*b)-complex(*a) for a,b in zip(pts,pts[1:]+pts[:1])]
                    if min(map(abs,edges)) > 0 and all(abs((a/b).real)<1e-7 for a,b in zip(edges,edges[1:]+edges[:1])):
                        loops.append(dict(**base, points=pts, size=[abs(e) for e in edges[:2]]))
        if kind == 'INSERT' and re.search('图框|TITLE|FRAME', fields[2]+' '+layer, re.I):
            frames.append(dict(**base, name=fields[2], xy=[fields.get(10),fields.get(20)]))
        if kind == 'ACAD_PROXY_ENTITY':
            i = int(fields.get(91,0))-500
            base['className'] = types[i] if 0 <= i < len(types) else '?'
            texts = proxy(bytes.fromhex(''.join(v for c,v in row if c == 311)))
        elif kind in ('TEXT','ATTRIB','MTEXT','ATTDEF','DIMENSION'):
            texts = [''.join(v for c,v in row if c in (1,3)).strip()]
            if 10 in fields and 20 in fields:
                base['xy'] = [float(fields[i]) for i in (10,20)]
        else:
            continue
        for t in texts:
            tags = [label for label,match in (
                ('图名',TITLE.search(t)), ('截面',SIZE.search(t)), ('构件',MEMBER.search(t)),
                ('轴号',GRID.match(t)), ('标高',re.search(r'层高|标高|建筑高度|[+-]\d+\.\d{3}',t)),
                ('说明',re.search('建筑面积|结构形式|板厚|墙厚|楼梯|门窗',t))) if match]
            if tags:
                heights=re.findall(r'([负地下]*[一二三四五六七八九十0-9]+(?:层?[~-][一二三四五六七八九十0-9]+)?)层(?:层)?高(-?[0-9.]+)米',t)
                hits.append(dict(**base, text=t, tags=tags, sizes=SIZE.findall(t), codes=MEMBER.findall(t), heights_m=heights))
    if not counts:
        raise ValueError('无实体')
    return dict(source=sha256(path.read_bytes()).hexdigest(), counts=counts, layers=layers,
                external=refs, frames=frames, candidates=hits, rectangles=loops,
                warnings=['含块定义，候选未定位或未确认，禁止直接放行'] +
                (['代理对象需原软件复核'] if counts['ACAD_PROXY_ENTITY'] else []))


if __name__ == '__main__':
    with Path(sys.argv[2]).open('x', encoding='utf8') as out:
        json.dump(scan(Path(sys.argv[1])),out,ensure_ascii=False)
