"""装配图、整体铸造特征、参考件和实际子件证据交叉检查。"""
import hashlib
import json
from pathlib import Path
import sys


def check(plan, root):
    root = Path(root).resolve()
    issues = []
    cache = {}

    def verify(entry):
        relative = entry["文件"]
        file = (root / relative).resolve()
        if not file.is_relative_to(root) or not file.is_file():
            return False
        if file not in cache:
            cache[file] = hashlib.sha256(file.read_bytes()).hexdigest()
        return cache[file] == entry["摘要"]

    if not plan["原图"] or not all(verify(f) for f in plan["原图"]):
        issues.append("原图缺失或变更")
    wanted = plan["图面项目"]
    seen = set()
    if not wanted or not any(a.get("类别") == "整体特征" for a in wanted.values()):
        if not plan.get("无整体特征依据"):
            issues.append("未核对整体特征")
    for a in plan["回读"]:
        key = a["项目"]
        if key in seen or key not in wanted:
            issues.append("重复或多余：" + key)
            continue
        seen.add(key)
        spec = wanted[key]
        if (not spec["视图位置"] or not a["几何依据"] or not verify(a["模型"])
                or a["数量"] != spec["数量"] or a["数量"] <= 0
                or not a["证据"] or not all(verify(e) for e in a["证据"])):
            issues.append("缺件、错版或缺证据：" + key)
        if spec.get("内部构成") and spec["内部构成"] != a.get("内部构成"):
            issues.append("内部构成不符：" + key)
    for k in wanted.keys() - seen:
        issues.append("未回读：" + k)
    for ref in plan.get("参考装配", []):
        if not verify(ref) or (ref["未加载"] and not ref.get("替代核对依据")):
            issues.append("参考件不完整且未说明补证")
        if ref["规格冲突"] and not ref.get("采用原图依据"):
            issues.append("参考规格冲突未处理")
    return issues


if __name__ == "__main__":
    src = Path(sys.argv[1])
    errors = check(json.loads(src.read_text("utf-8-sig")), src.parent)
    print(json.dumps(errors, ensure_ascii=False))
    sys.exit(bool(errors))
