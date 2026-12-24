"""直齿轮两视图骨架及平行轴圆柱包络筛查。全部尺寸为毫米。"""
import math
import ezdxf


def positive(*values):
    if any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in values):
        raise ValueError("尺寸必须为有限正数")


def interfaces(width, seat, key, offset, distance, first, second):
    """包络输入 (轴向起点, 轴向终点, 外径)，轴向坐标使用同一基准。"""
    positive(width, seat, key, distance)
    if not math.isfinite(offset) or offset < 0 or offset + key > seat or key > width:
        raise ValueError("键超出轴座或轮宽")
    for a, b, d in (first, second):
        positive(d)
        if not math.isfinite(a) or not math.isfinite(b) or b <= a:
            raise ValueError("轴向区间无效")
    overlap = min(first[1], second[1]) - max(first[0], second[0])
    gap = distance - (first[2] + second[2]) / 2
    return dict(width_minus_seat=width-seat, axial_overlap=overlap,
                radial_gap=gap, review=overlap >= 0 and gap <= 0)


def radii(module, teeth, tip, root, bore, width):
    positive(module, tip, root, bore, width)
    pitch = module * teeth
    if type(teeth) is not int or teeth < 2 or not bore < root < pitch < tip:
        raise ValueError("齿数或直径顺序异常")
    return [d/2 for d in (tip, pitch, root, bore)]


def geometry(*spec):
    outer, pitch, root, bore = radii(*spec)
    left = outer + 30
    right = left + spec[-1]
    for r, layer in zip((outer, pitch, root, bore), ('EDGE','PITCH','FINE','EDGE')):
        yield 'CIRCLE', layer, (0, 0, r)
        for sign in (-1, 1):
            yield 'LINE', 'EDGE' if layer == 'FINE' else layer, (left, sign*r, right, sign*r)
    for sign in (-1, 1):
        for x in (left, right):
            yield 'LINE', 'EDGE', (x, sign*bore, x, sign*outer)
        yield 'HATCH', 'CUT', ((left, sign*bore), (right, sign*bore),
                               (right, sign*root), (left, sign*root))
    yield 'LINE', 'PITCH', (-outer-5, 0, right+5, 0)
    yield 'LINE', 'PITCH', (0, -outer-5, 0, outer+5)


def draw(path, *spec):
    doc = ezdxf.new('R2018', setup=True, units=4)
    for name in ('EDGE','PITCH','FINE','CUT'):
        doc.layers.add(name, lineweight=50 if name == 'EDGE' else 25,
                       linetype='CENTER' if name == 'PITCH' else 'Continuous')
    m = doc.modelspace()
    for kind, layer, data in geometry(*spec):
        attrs = dict(layer=layer)
        if kind == 'CIRCLE':
            m.add_circle(data[:2], data[2], dxfattribs=attrs)
        elif kind == 'LINE':
            m.add_line(data[:2], data[2:], dxfattribs=attrs)
        else:
            h = m.add_hatch(dxfattribs=attrs)
            h.set_pattern_fill('ANSI31', scale=1, color=256)
            h.paths.add_polyline_path(data, is_closed=True)
    with open(path, 'x', encoding='utf8') as stream:
        doc.write(stream)


def verify(path, *spec):
    """只核对独立骨架，允许浮点写回误差。"""
    doc = ezdxf.readfile(path)
    if doc.units != 4 or doc.layers.get('PITCH').dxf.linetype.upper() != 'CENTER':
        raise ValueError('单位或分度线型异常')
    def norm(k, layer, values):
        return k, layer, tuple(round(v, 6) for v in values)
    expected = []
    for k, layer, data in geometry(*spec):
        expected.append(norm(k, layer, sum(data, ()) if k == 'HATCH' else data))
    actual = []
    for e in doc.modelspace():
        k, d = e.dxftype(), e.dxf
        if k == 'LINE':
            values = (*tuple(d.start)[:2], *tuple(d.end)[:2])
        elif k == 'CIRCLE':
            values = (*tuple(d.center)[:2], d.radius)
        elif k == 'HATCH' and len(e.paths) == 1 and e.paths[0].is_closed:
            values = [v for x,y,b in e.paths[0].vertices for v in (x,y)]
        else:
            raise ValueError('骨架对象异常')
        actual.append(norm(k, d.layer, values))
    if sorted(actual) != sorted(expected):
        raise ValueError('轮廓、分度线或剖面边界不一致')
