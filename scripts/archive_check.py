"""Read-only comparison of a delivered ZIP with a previously checked directory."""
from collections import Counter
from pathlib import Path
import hashlib
import sys
import zipfile


def digest(stream):
    h = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(chunk)
    return h.hexdigest()


def compare(archive, expected):
    issues = []
    with zipfile.ZipFile(archive) as package:
        members = [item for item in package.infolist() if not item.is_dir()]
        counts = Counter(item.filename for item in members)
        for name in sorted(set(expected) - set(counts)):
            issues.append("缺文件 " + name)
        for name in sorted(set(counts) - set(expected)):
            issues.append("多余文件 " + name)
        for item in members:
            name = item.filename
            if counts[name] > 1:
                issues.append("重名条目 " + name)
            elif name in expected:
                with package.open(item) as stream:
                    if digest(stream) != expected[name]:
                        issues.append("内容变化 " + name)
    return sorted(set(issues))


def audit(folder, archive):
    folder = Path(folder).resolve()
    expected = {}
    for p in folder.rglob("*"):
        if p.is_symlink() or folder not in p.resolve().parents:
            raise ValueError("禁止外部链接")
        if p.is_file():
            with p.open("rb") as stream:
                expected[p.relative_to(folder).as_posix()] = digest(stream)
    if not expected:
        raise ValueError("参考目录为空")
    return compare(archive, expected)


if __name__ == "__main__":
    try:
        problems = audit(*sys.argv[1:])
    except Exception as error:
        sys.exit("无法核验 " + str(error))
    print("\n".join(problems) if problems else "压缩包文件集合及内容与目录一致")
    sys.exit(int(bool(problems)))
