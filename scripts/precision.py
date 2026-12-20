"""按已分类的清单核对数值，不能替代图面审查。"""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import re

PLACES = {"建筑标高": (3,), "结构标高": (3,), "总图标高": (2, 3),
          "给排水标高": (2, 3), "暖通标高": (2, 3)}


def nearest(value):
    magnitude = int(abs(value) + Fraction(1, 2))
    return -magnitude if value < 0 else magnitude


def check(row):
    kind, source, text = (row[k] for k in ("类别", "原值", "显示"))
    if not all(isinstance(s, str) and s.strip() for s in (kind, source, text)):
        raise ValueError("原值和显示须为非空字符串")
    if kind == "保真":
        return None if text == source else "与指定字符串不一致"
    if "≈" in text or "约" in text:
        return "复查近似表达，不可直接替换为等号"
    value = Fraction(source)
    label = text.replace("−", "-").replace("—", "-")
    if kind in PLACES:
        for digits in PLACES[kind]:
            n = nearest(value * 10**digits / 1000)
            whole, rest = divmod(abs(n), 10**digits)
            sign = "-" if n < 0 else "±" if n == 0 else ""
            if label == f"{sign}{whole}.{rest:0{digits}d}":
                if value and not n:
                    continue
                return None
        return "复查米制标高、前导零、符号、精度或微小高差"
    if kind not in ("一般尺寸", "等式"):
        raise ValueError("未知类别")
    if not re.fullmatch(r"[+-]?[0-9]+(?:[.][0-9]+)?", label):
        return "需要带个位的十进制数值"
    shown = Fraction(label)
    if shown == value:
        return None
    if (kind == "一般尺寸" and row.get("允许取整") is True
            and "." not in label and shown and nearest(value) == shown):
        return None
    return "数值不符，检查取整或等式"


def audit(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("需要非空清单")
    issues = []
    for i, row in enumerate(rows, 1):
        try:
            if not isinstance(row, dict) or not str(row.get("位置") or "").strip():
                raise ValueError("缺少位置")
            error = check(row)
            if error:
                issues.append(f"{i} {row['位置']} {error}")
        except (TypeError, KeyError, ValueError, ZeroDivisionError) as exc:
            issues.append(f"{i} 输入有误 {exc}")
    return issues


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        issues = audit(json.loads(args.file.read_text("utf-8-sig")))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print("\n".join(issues) or "清单未见数值异常，仍须复查图面和依据。")
    raise SystemExit(int(bool(issues)))
