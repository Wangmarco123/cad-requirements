"""Review CATIA assembly evidence without loading an untrusted CAD document."""
from hashlib import sha256
from pathlib import Path
import math
import re


def require(value, message):
    if not value:
        raise ValueError(message)


def finite(value):
    return type(value) in (float, int) and math.isfinite(value)


def check_step(path):
    """Reject invalid numeric tokens before invoking a native STEP reader."""
    raw = Path(path).read_bytes()
    if raw.startswith(b'PK'):
        raise ValueError("请先提取未压缩的 STEP 文件")
    tokens = re.compile(rb"'(?:[^']|'')*'|/\*.*?\*/|(?<=[,(])\s*([+-]?(?:1\.\#)?(?:IND|INF(?:INITY)?|[QS]?NAN)\b)", re.I | re.S)
    for hit in tokens.finditer(raw):
        if hit.group(1):
            raise ValueError(f"STEP 非有限数，字节位置 {hit.start(1)}，请检查实例变换并重新导出")


def transform(values):
    require(isinstance(values, list) and len(values) == 12 and all(map(finite, values)), "实例变换需十二个有限数")
    u, v, w = (values[i:i+3] for i in (0, 3, 6))
    cross = [u[i-2]*v[i-1] - u[i-1]*v[i-2] for i in range(3)]
    for axis in (u, v, w):
        require(abs(math.hypot(*axis)-1) <= 1e-6, "旋转轴未归一")
    require(abs(sum(x*y for x, y in zip(u, v))) <= 1e-6 and math.dist(w, cross) <= 1e-6,
            "非正交或左手旋转")


def file_record(row):
    p = Path(row["文件"])
    require(p.is_absolute() and p.is_file() and p.stat().st_size and
            sha256(p.read_bytes()).hexdigest() == row["摘要"], "文件不存在或摘要变化")
    return p.resolve()


def verify(plan, row):
    root = file_record(row)
    require(root.suffix.lower() == ".catproduct", "需要原生总装")
    report = row["型架复核"]
    expected = plan["实例"]
    require(expected and set(report["实例"]) == set(expected), "实例路径不全或多余")
    for name, rel in expected.items():
        item = report["实例"][name]
        p = file_record(item)
        require(root.parent in p.parents and not Path(rel).is_absolute() and
                p == (root.parent / rel).resolve() and p != root and
                p.suffix.lower() in (".catpart", ".catproduct"), "引用目录或零件错误 "+name)
        transform(item["变换"])
    for key in ("工具通道", "取件位置"):
        names = plan[key]
        require(isinstance(names, list) and names and len(set(names)) == len(names)
                and set(report[key]) == set(names), "工况不符 "+key)
        for name in names:
            vol = report[key][name]
            require(finite(vol) and 0 <= vol <= 1e-6, "体积交叠或无实测值 "+name)
    step = file_record(report["交换模型"])
    require(step.suffix.lower() in (".stp", ".step") and step.read_bytes().lstrip().startswith(b"ISO-10303-21;"), "需 STEP 交换文件")
    check_step(step)
    seen = set()
    steps = plan.get("步骤", [])
    require(isinstance(steps, list) and len(set(steps)) == len(steps)
            and set(steps) == set(report.get("步骤", {})), "缺少步骤或重复")
    for name in steps:
        from PIL import Image
        item = report["步骤"][name]
        path = file_record(item)
        with Image.open(path) as im:
            im.load()
            digest = sha256(im.convert("RGB").tobytes()).digest()
        require(digest not in seen and item["来源"] in ("实时", "复现"), "重复截图或来源不明 "+name)
        seen.add(digest)
    for key in ("定位与释放", "压紧与支承", "临时紧固", "剖视与图签", "验证范围"):
        require(isinstance(report.get(key), str) and len(report[key].strip()) >= 8, "缺人工核查 "+key)
