"""Report PDF font resources without a retrievable font program, by page."""
import json
import sys
import pymupdf


def inspect(path):
    issues = []
    checked = {}
    with pymupdf.open(path) as doc:
        if doc.needs_pass or not doc.page_count:
            raise ValueError("加密或空文件")
        for i, page in enumerate(doc, 1):
            for xref, _, kind, name, *_ in page.get_fonts(full=True):
                if xref not in checked:
                    if kind == "Type3":
                        checked[xref] = "Type3 字形需另核复制和检索"
                    elif not xref or not doc.extract_font(xref)[3]:
                        checked[xref] = "未提取到嵌入字库，核对是否实际使用"
                    else:
                        checked[xref] = ""
                if checked[xref]:
                    issues.append(f"第{i}页 {name} ({xref}) {checked[xref]}")
    return sorted(set(issues))


if __name__ == "__main__":
    result = inspect(sys.argv[1])
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(int(bool(result)))
