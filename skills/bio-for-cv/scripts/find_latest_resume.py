#!/usr/bin/env python3
"""Pick the resume that bio-for-cv should read.

Rule (same as job-apply-draft's jobmail render):
  1. A resume path given explicitly (from the user's prompt) wins.
  2. Otherwise use the most recently modified .docx directly under the 简历 library
     (default ~/Desktop/简历). Subfolders such as 投递/ 黑历史/, Word lock files
     (~$...) and untouched job-apply-draft render copies (same name + mtime as a file
     in 投递/*/) are ignored. There is no fixed default version.

Usage:
  python3 find_latest_resume.py                 # print chosen path as JSON
  python3 find_latest_resume.py --text          # also print the resume plain text
  python3 find_latest_resume.py --source FILE   # explicit file, validated
  python3 find_latest_resume.py --list          # show candidates newest first
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from datetime import datetime
from html import unescape
from pathlib import Path

DEFAULT_LIBRARY = Path.home() / "Desktop" / "简历"


def _untouched_render_copy(path: Path, output_root: Path) -> bool:
    """job-apply-draft render 复制回简历库、用户未再改动的投递副本不算“新版本”。"""
    if not output_root.is_dir():
        return False
    mtime = path.stat().st_mtime
    pattern = "*/" + re.sub(r"([*?\[])", r"[\1]", path.name)
    return any(abs(t.stat().st_mtime - mtime) < 2 for t in output_root.glob(pattern))


def candidates(library: Path) -> list[Path]:
    lib = library.expanduser()
    if not lib.is_dir():
        return []
    output_root = lib / "投递"
    items = [
        p
        for p in lib.glob("*.docx")
        if p.is_file()
        and not p.name.startswith(("~$", "."))
        and not _untouched_render_copy(p, output_root)
    ]
    return sorted(items, key=lambda p: (p.stat().st_mtime, p.name), reverse=True)


def resolve(source: str | None, library: Path) -> tuple[Path, str]:
    if source:
        path = Path(source).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"resume not found: {path}")
        return path, "explicit"
    found = candidates(library)
    if not found:
        raise FileNotFoundError(f"no .docx resume in {library}; ask the user for one")
    return found[0], "latest"


def docx_text(path: Path) -> str:
    if path.suffix.lower() != ".docx":
        return path.read_text(encoding="utf-8")
    with zipfile.ZipFile(path) as zf:
        xml = zf.read("word/document.xml").decode("utf-8")
    lines = []
    for para in re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.S):
        para = re.sub(r"<w:tab/>", "\t", para)
        text = "".join(re.findall(r"<w:t(?: [^>]*)?>(.*?)</w:t>", para, flags=re.S))
        text = unescape(text).strip()
        if text:
            lines.append(text)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", help="explicit resume file from the user's prompt")
    parser.add_argument("--library", default=str(DEFAULT_LIBRARY))
    parser.add_argument("--text", action="store_true", help="print resume plain text after the JSON line")
    parser.add_argument("--list", action="store_true", help="list candidates newest first")
    args = parser.parse_args(argv)
    library = Path(args.library)

    if args.list:
        for p in candidates(library):
            stamp = datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            print(f"{stamp}  {p.name}")
        return 0

    try:
        path, how = resolve(args.source, library)
    except FileNotFoundError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    stamp = datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
    print(json.dumps(
        {"ok": True, "resume": str(path), "selected_by": how, "modified": stamp},
        ensure_ascii=False,
    ))
    if args.text:
        print(docx_text(path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
