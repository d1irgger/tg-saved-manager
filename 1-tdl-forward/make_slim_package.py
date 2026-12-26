#!/usr/bin/env python3
"""把 tdl 转发便携版打包成可经 GitHub 网页上传的精简 zip（<25MB）。

外壳 tdl_forward.py 只用 Python 标准库，runtime 里误带的第三方库
（Telethon 等）和用不上的扩展模块可以删掉，功能不变。
用法：python make_slim_package.py <便携版文件夹> [输出zip]
"""
import os
import shutil
import sys
import zipfile
from pathlib import Path

# 外壳用不上的 runtime 内容（相对便携版根目录）
TRIM = [
    "runtime/Lib/site-packages",  # Telethon 等第三方库，外壳只用标准库
    "runtime/python.cat",
    "runtime/_decimal.pyd",
    "runtime/_sqlite3.pyd",
    "runtime/sqlite3.dll",
    "runtime/pyexpat.pyd",
    "runtime/_lzma.pyd",
    "runtime/_bz2.pyd",
    "runtime/_elementtree.pyd",
    "runtime/_multiprocessing.pyd",
    "runtime/_queue.pyd",
    "runtime/_overlapped.pyd",
    "runtime/_asyncio.pyd",
    "runtime/_testcapi.pyd",
    "runtime/winsound.pyd",
    "runtime/_msi.pyd",
    "runtime/_uuid.pyd",
]
# 登录会话/配置/进度绝不进包
EXCLUDE_DIRS = {"data", "logs", "__pycache__"}


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    src = Path(sys.argv[1]).resolve()
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("tdl-forward-portable-slim.zip")
    work = out.parent / (src.name + "-slim-build")
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(src, work / src.name,
                    ignore=shutil.ignore_patterns(*EXCLUDE_DIRS))
    root = work / src.name
    for rel in TRIM:
        p = root / rel
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for dirpath, _dirs, files in os.walk(root):
            for f in files:
                p = Path(dirpath) / f
                z.write(p, p.relative_to(work))
    shutil.rmtree(work)
    size_mb = out.stat().st_size / 1e6
    print(f"{out}: {size_mb:.1f} MB" + ("" if size_mb < 25 else "  (仍超过网页上传 25MB 上限)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
