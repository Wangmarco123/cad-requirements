"""Check a release archive before publication and after download."""
from pathlib import PurePosixPath
import sys
from zipfile import ZipFile


def verify(path):
    root = "cad-requirements/"
    with ZipFile(path) as z:
        names = set()
        for item in z.infolist():
            name = item.filename
            if (not name.startswith(root) or ".." in PurePosixPath(name).parts
                    or "\\" in name or ":" in name or "//" in name or "/./" in name
                    or name.casefold() in names or (item.external_attr >> 16) & 0o170000 == 0o120000):
                raise ValueError("安装路径异常 " + name)
            names.add(name.casefold())
        for member in ("VERSION","SKILL.md","references/manual.md","scripts/manual_cad.py"):
            if not z.read(root + member).strip():
                raise ValueError("缺少安装内容 " + member)
        if z.testzip() is not None:
            raise ValueError("压缩包校验失败")
        return z.read(root + "VERSION").decode().strip()


if __name__ == "__main__":
    print(verify(sys.argv[1]))
