"""Bibliography metadata only. Verification requires independent source reading."""
import re
import unicodedata
from production_capacity import count, label, check


def key(s):
    return re.sub(r'[\W_]+', '', unicodedata.normalize("NFKC", label(s)).casefold())


def audit(d):
    end = count(d["截止年"])
    earliest = end-count(d["年数"])+1 if "年数" in d else 1
    check(earliest > 0, "年份范围错误")
    required = d.get("必含", [])
    kinds, titles, ids, seen = set(), set(), set(), set()
    english = 0
    for row in d["条目"]:
        for k in ("作者", "出处", "核验入口", "引用位置", "相关性"):
            label(row[k])
        idx = label(row["编号"])
        check(idx not in seen, "引用编号重复")
        seen.add(idx)
        check(earliest <= count(row["年"]) <= end, "文献年份超界 "+idx)
        title = key(row["题名"])
        check(title and title not in titles, "题名重复，请核实版本 "+idx)
        titles.add(title)
        if "DOI" in row:
            doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", label(row["DOI"]).lower())
            check(re.fullmatch(r"10\.\d{4,9}/\S+", doi) and doi not in ids, "DOI异常或重复")
            ids.add(doi)
        kind = label(row["类型"])
        kinds.add(kind)
        lang = label(row["语种"])
        if "语种范围" in d:
            check(lang in d["语种范围"], "语种超界")
        english += lang == "英文"
    check(seen and set(d["正文编号"]) == seen, "正文与文献表不匹配")
    check(set(required) <= kinds and len(kinds) >= count(d.get("最少类别", 1)), "类型不足")
    check(len(seen) >= count(d.get("最少条数", 1)), "文献不足")
    for k, n in (("英文条数", english), ("总条数", len(seen))):
        if k in d:
            check(count(d[k], True) == n, k+"不符")
    return dict(总数=len(seen), 英文=english, 类别=sorted(kinds), 起年=earliest)
