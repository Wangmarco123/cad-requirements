"""Extract DXF text candidates and reconcile the approved bilingual parts list."""
import json
import sys
import unicodedata
from pathlib import Path

import ezdxf


def norm(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("缺少名称或实例编号")
    return " ".join(unicodedata.normalize("NFKC", value).split())


def candidates(doc):
    rows = []

    def visit(entities, path=()):
        for e in entities:
            kind = e.dxftype()
            if kind == "INSERT":
                name = e.dxf.name
                if name in path or len(path) >= 32:
                    raise ValueError("块引用循环或过深")
                visit(e.attribs, path)
                if e.block() is not None:
                    visit(e.block(), path + (name,))
            elif kind in ("TEXT", "MTEXT", "ATTRIB", "MULTILEADER"):
                if kind == "MULTILEADER":
                    note = e.context.mtext
                    if not note:
                        continue
                    text = ezdxf.tools.text.plain_mtext(note.default_content)
                else:
                    text = e.plain_text()
                if text.strip():
                    rows.append(dict(handle=e.dxf.handle, blocks=path, text=norm(text)))
    visit(doc.modelspace())
    return rows


def audit(rows, plan):
    import re
    parts, terms = {}, {}
    source = {r["text"] for r in rows}
    used = set()
    for p in plan["parts"]:
        key, cn, en = map(norm, (p["id"], p["zh"], p["en"]))
        if key in parts or not re.search("[a-zA-Z]", en) or not re.search("[一-鿿]", cn):
            raise ValueError("重复编号或双语缺失 " + key)
        if terms.setdefault(cn, en) != en:
            raise ValueError("同名异译 " + cn)
        origin = norm(p.get("source", cn))
        if origin not in source:
            raise ValueError("原图无对应名称 " + origin)
        used.add(origin)
        parts[key] = (cn, en)
    if not parts:
        raise ValueError("空清单")
    excluded = {norm(k) for k, reason in plan.get("exclude", {}).items() if norm(reason)}
    if excluded & used or used | excluded != source:
        raise ValueError("原图文字未逐项归类或重复归类 " + str(source - used - excluded))
    seen = set()
    for label in plan["labels"]:
        key = norm(label["id"])
        if parts.get(key) != (norm(label["zh"]), norm(label["en"])):
            raise ValueError("多标、错名或译名不符 " + key)
        seen.add(key)
    if seen != set(parts):
        raise ValueError("漏标 " + str(sorted(set(parts) - seen)))
    return {"实例数": len(parts), "术语": terms, "人工复核": "确认候选文字、同名数量与翻译语义"}


if __name__ == "__main__":
    found = candidates(ezdxf.readfile(sys.argv[1]))
    result = found if len(sys.argv) == 2 else audit(
        found, json.loads(Path(sys.argv[2]).read_text(encoding="utf-8-sig")))
    print(json.dumps(result, ensure_ascii=False, indent=2))
