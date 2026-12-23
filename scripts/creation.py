"""Check ordered native checkpoints and interface captures, not authorship."""
from hashlib import sha256
from pathlib import Path
from PIL import Image
from machine_transmission import need


def verify(active, review=None):
    pixels, sources = set(), set()
    for key, req in active.items():
        plan = req.get("过程计划")
        if plan is None and "过程计划" not in req:
            continue
        need(isinstance(plan, dict) and plan and set(plan) == set(req["对象"]), key+" 过程对象不全")
        for obj, steps in plan.items():
            need(isinstance(steps, list) and len(steps) >= 2 and
                 all(isinstance(x, str) and x.strip() for x in steps) and
                 len(set(steps)) == len(steps), obj+" 阶段须有序且唯一")
            if review is None:
                continue
            rows = review[key][obj]["过程复核"]
            need([r["阶段"] for r in rows] == steps, obj+" 阶段缺失或乱序")
            for row in rows:
                for label in ("软件", "界面证据"):
                    need(isinstance(row[label], str) and row[label].strip(), obj+" 缺"+label)
                for label in ("阶段文件", "截图"):
                    path = Path(row[label])
                    need(path.is_absolute() and path.stat().st_size, obj+" 无效文件")
                    digest = sha256(path.read_bytes()).hexdigest()
                    need(digest == row[label+"摘要"], obj+" 文件已变化")
                    if label == "阶段文件":
                        need(digest not in sources and path.suffix.lower() not in
                             (".png", ".jpg", ".jpeg", ".bmp"), obj+" 阶段文件重复或为图片")
                        sources.add(digest)
                    else:
                        with Image.open(path) as im:
                            need(im.format == "PNG", obj+" 须保留原始 PNG")
                            image = im.convert("RGB")
                            need(any(lo != hi for lo, hi in image.getextrema()), obj+" 纯色截图")
                            fingerprint = (image.size, sha256(image.tobytes()).digest())
                            need(fingerprint not in pixels, obj+" 重复截图")
                            pixels.add(fingerprint)
