"""Compare independent drawing inventory with measured assembly instances."""
import json
import math
import sys
from pathlib import Path

FIELDS = {
    "电机": "型号 安装型式 中心高 轴伸直径 轴伸长度 键宽 脚孔横距 脚孔纵距 脚孔径 长 宽 高 接线盒位置",
    "带传动": "带型 根数 主轮基准径 从轮基准径 中心距 槽错位 张紧行程",
    "轴端": "倒角 角度",
    "轮毂孔口": "倒角 角度",
    "挡油环": "内径 外径 厚度 唇边方向 接触端 间隙",
    "窥视孔盖": "开口长 开口宽 长 宽 厚 孔径 孔数 横距 纵距 圆角 凸台 垫片 通气接口",
    "底座孔": "孔径 孔型 剩余壁厚 连通油腔",
    "标准件": "标准 规格 对边 高度 端面 螺距 配套孔型",
}

def match(want, got):
    if type(got) in (float, int) and math.isfinite(got):
        if isinstance(want, list) and len(want) == 2:
            return all(type(n) in (int, float) and math.isfinite(n) for n in want) and want[0] <= got <= want[1]
        return type(want) in (int, float) and got == want
    return type(want) is type(got) and (isinstance(got, bool) or
        (isinstance(got, str) and got.strip() and got == want))

def check(data):
    errs = []
    exp, act = data["expected"], data["actual"]
    skip = data.get("excluded", {})
    if not any(exp.values()):
        errs.append("空清单")
    for k in set(exp) | set(act) | set(skip):
        if k not in FIELDS or k in skip and (k in exp or k in act):
            errs.append(k + " 分类冲突")
    for k, fields in FIELDS.items():
        a, b = exp.get(k, {}), act.get(k, {})
        if not a and not str(skip.get(k) or "").strip():
            errs.append(k + " 未登记")
        for n in sorted(a.keys() | b.keys()):
            label = k + "/" + n
            if n not in a or n not in b:
                errs.append(label + (" 多件" if n in b else " 缺件"))
                continue
            w, g = a[n], b[n]
            for row, key in [(w,"来源"), (g,"证据")]:
                if not isinstance(row.get(key),str) or not row[key].strip():
                    errs.append(label + " 缺" + key)
            for f in sorted((set(fields.split()) | set(w)) - {"来源"}):
                if not match(w.get(f),g.get(f)):
                    errs.append(label + " " + f)
            if k == "底座孔" and (g.get("连通油腔") is not False or
                    type(g.get("剩余壁厚")) not in (int,float) or g["剩余壁厚"] <= 0):
                errs.append(label + " 穿腔风险")
    return errs

if __name__ == "__main__":
    errors = check(json.loads(Path(sys.argv[1]).read_text("utf-8-sig")))
    print(json.dumps(errors,ensure_ascii=False))
    sys.exit(bool(errors))
